import { tStatic } from '../i18n';
import { commonDict } from '../i18n/dict/common';
import { concatFloat32, encodeWav } from './wav';
import { detectPitchYin } from './yin';

export interface MicDevice {
  deviceId: string;
  label: string;
}

export interface RecorderCallbacks {
  onLevel?: (rmsDb: number, peakDb: number) => void;
  onPitch?: (hz: number | null, elapsedSec: number) => void;
}

export class VocalRecorder {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private workletNode: AudioWorkletNode | null = null;
  private chunks: Float32Array[] = [];
  private isRecording = false;
  private startCtxTime = 0;
  private pitchBuf = new Float32Array(2048);
  private pitchFill = 0;
  private lastPitchEmit = 0;

  static async listDevices(): Promise<MicDevice[]> {
    // Request brief permission first if labels are empty
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const inputs = devices.filter((d) => d.kind === 'audioinput');
      if (inputs.length > 0 && inputs.every((d) => !d.label)) {
        const tmp = await navigator.mediaDevices.getUserMedia({ audio: true });
        tmp.getTracks().forEach((t) => t.stop());
      }
      const fresh = await navigator.mediaDevices.enumerateDevices();
      return fresh
        .filter((d) => d.kind === 'audioinput')
        .map((d, i) => ({
          deviceId: d.deviceId,
          label: d.label || tStatic(commonDict, 'defaultMicPrefix', { num: i + 1 }),
        }));
    } catch {
      return [];
    }
  }

  async open(deviceId?: string, callbacks?: RecorderCallbacks): Promise<AudioContext> {
    await this.close();
    const constraints: MediaStreamConstraints = {
      audio: {
        deviceId: deviceId ? { exact: deviceId } : undefined,
        echoCancellation: false,
        noiseSuppression: false,
        autoGainControl: false,
        channelCount: 1,
      },
    };
    this.stream = await navigator.mediaDevices.getUserMedia(constraints);
    this.ctx = new AudioContext();
    await this.ctx.audioWorklet.addModule('/recorder-worklet.js');

    this.source = this.ctx.createMediaStreamSource(this.stream);
    this.workletNode = new AudioWorkletNode(this.ctx, 'recorder-worklet');
    // Connect to silent gain node so worklet keeps running without monitoring echo
    const muteGain = this.ctx.createGain();
    muteGain.gain.value = 0;
    this.source.connect(this.workletNode);
    this.workletNode.connect(muteGain);
    muteGain.connect(this.ctx.destination);

    this.workletNode.port.onmessage = (ev: MessageEvent<Float32Array>) => {
      const chunk = ev.data;
      if (this.isRecording) {
        this.chunks.push(chunk);
      }

      if (callbacks?.onLevel) {
        let sumSq = 0;
        let peak = 0;
        for (let i = 0; i < chunk.length; i++) {
          const v = chunk[i];
          sumSq += v * v;
          const av = Math.abs(v);
          if (av > peak) peak = av;
        }
        const rms = Math.sqrt(sumSq / Math.max(1, chunk.length));
        const rmsDb = 20 * Math.log10(rms + 1e-7);
        const peakDb = 20 * Math.log10(peak + 1e-7);
        callbacks.onLevel(rmsDb, peakDb);
      }

      if (callbacks?.onPitch && this.ctx) {
        for (let i = 0; i < chunk.length; i++) {
          if (this.pitchFill < this.pitchBuf.length) {
            this.pitchBuf[this.pitchFill++] = chunk[i];
          } else {
            this.pitchBuf.copyWithin(0, 1);
            this.pitchBuf[this.pitchBuf.length - 1] = chunk[i];
          }
        }
        const now = performance.now();
        if (this.pitchFill >= this.pitchBuf.length && now - this.lastPitchEmit >= 33) {
          this.lastPitchEmit = now;
          const hz = detectPitchYin(this.pitchBuf, this.ctx.sampleRate);
          const elapsed = this.isRecording ? this.ctx.currentTime - this.startCtxTime : 0;
          callbacks.onPitch(hz, Math.max(0, elapsed));
        }
      }
    };

    return this.ctx;
  }

  getContext(): AudioContext | null {
    return this.ctx;
  }

  startRecording(): number {
    this.chunks = [];
    this.isRecording = true;
    this.startCtxTime = this.ctx ? this.ctx.currentTime : 0;
    return this.startCtxTime;
  }

  stopRecording(): { blob: Blob; sampleRate: number; durationSec: number } {
    this.isRecording = false;
    const sr = this.ctx ? this.ctx.sampleRate : 48000;
    const samples = concatFloat32(this.chunks);
    this.chunks = [];
    const blob = encodeWav(samples, sr);
    return { blob, sampleRate: sr, durationSec: samples.length / sr };
  }

  /** Play a short metronome click at a given AudioContext time. */
  scheduleClick(when: number, high = false): void {
    if (!this.ctx) return;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.frequency.value = high ? 1050 : 750;
    gain.gain.setValueAtTime(0.25, when);
    gain.gain.exponentialRampToValueAtTime(0.001, when + 0.06);
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start(when);
    osc.stop(when + 0.07);
  }

  async close(): Promise<void> {
    this.isRecording = false;
    if (this.workletNode) {
      this.workletNode.disconnect();
      this.workletNode = null;
    }
    if (this.source) {
      this.source.disconnect();
      this.source = null;
    }
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.ctx) {
      try {
        await this.ctx.close();
      } catch {
        // ignore
      }
      this.ctx = null;
    }
  }
}
