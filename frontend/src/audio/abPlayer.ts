export type ABMode = 'ab' | 'ref' | 'user';

export interface ABStatus {
  playing: boolean;
  activeTrack: 'ref' | 'user' | 'gap' | null;
  loopIndex: number;
}

export class ABPlayer {
  private ctx: AudioContext | null = null;
  private refBuf: AudioBuffer | null = null;
  private userBuf: AudioBuffer | null = null;
  private activeSources: AudioBufferSourceNode[] = [];
  private timers: number[] = [];
  private playing = false;

  async load(refUrl: string, userUrl: string): Promise<void> {
    if (!this.ctx) {
      this.ctx = new AudioContext();
    }
    const [rResp, uResp] = await Promise.all([fetch(refUrl), fetch(userUrl)]);
    const [rArr, uArr] = await Promise.all([rResp.arrayBuffer(), uResp.arrayBuffer()]);
    this.refBuf = await this.ctx.decodeAudioData(rArr);
    this.userBuf = await this.ctx.decodeAudioData(uArr);
  }

  play(
    params: {
      mode: ABMode;
      refStart: number;
      refEnd: number;
      userStart: number;
      userEnd: number;
      loops: number;
    },
    onStatus?: (st: ABStatus) => void,
  ): void {
    this.stop();
    if (!this.ctx || !this.refBuf || !this.userBuf) return;
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume();
    }

    const pad = 0.5;
    const rStart = Math.max(0, params.refStart - pad);
    const rEnd = Math.min(this.refBuf.duration, params.refEnd + pad);
    const rDur = Math.max(0.25, rEnd - rStart);

    const uStart = Math.max(0, params.userStart - pad);
    const uEnd = Math.min(this.userBuf.duration, params.userEnd + pad);
    const uDur = Math.max(0.25, uEnd - uStart);

    const gap = 0.4;
    const baseTime = this.ctx.currentTime + 0.05;
    let cursor = baseTime;
    this.playing = true;

    const scheduleTimer = (atCtxTime: number, fn: () => void) => {
      const delayMs = Math.max(0, (atCtxTime - this.ctx!.currentTime) * 1000);
      const id = window.setTimeout(fn, delayMs);
      this.timers.push(id);
    };

    for (let loop = 0; loop < params.loops; loop++) {
      if (params.mode === 'ref' || params.mode === 'ab') {
        const src = this.ctx.createBufferSource();
        src.buffer = this.refBuf;
        src.connect(this.ctx.destination);
        src.start(cursor, rStart, rDur);
        this.activeSources.push(src);
        const loopCopy = loop + 1;
        scheduleTimer(cursor, () => onStatus?.({ playing: true, activeTrack: 'ref', loopIndex: loopCopy }));
        cursor += rDur + gap;
      }

      if (params.mode === 'user' || params.mode === 'ab') {
        const src = this.ctx.createBufferSource();
        src.buffer = this.userBuf;
        src.connect(this.ctx.destination);
        src.start(cursor, uStart, uDur);
        this.activeSources.push(src);
        const loopCopy = loop + 1;
        scheduleTimer(cursor, () => onStatus?.({ playing: true, activeTrack: 'user', loopIndex: loopCopy }));
        cursor += uDur + gap;
      }
    }

    scheduleTimer(cursor, () => {
      this.playing = false;
      onStatus?.({ playing: false, activeTrack: null, loopIndex: 0 });
    });
  }

  stop(): void {
    this.playing = false;
    for (const t of this.timers) window.clearTimeout(t);
    this.timers = [];
    for (const s of this.activeSources) {
      try {
        s.stop();
        s.disconnect();
      } catch {
        // ignore
      }
    }
    this.activeSources = [];
  }

  isPlaying(): boolean {
    return this.playing;
  }

  dispose(): void {
    this.stop();
    if (this.ctx) {
      void this.ctx.close();
      this.ctx = null;
    }
  }
}
