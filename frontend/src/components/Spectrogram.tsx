import React, { useEffect, useRef } from 'react';
import { useExpertMode } from '../context/ExpertModeContext';
import { useCanvasSize } from '../hooks/useCanvasSize';
import { useI18n, useT } from '../i18n';
import { miscDict } from '../i18n/dict/misc';
import type { AnalysisEvent } from '../types';
import { tagLabel } from '../utils/labels';

interface Props {
  spectrogram: {
    data: string;
    n_mels: number;
    n_frames: number;
    duration: number;
  };
  events: AnalysisEvent[];
}

export const Spectrogram: React.FC<Props> = ({ spectrogram, events }) => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(miscDict);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { width, height, dpr } = useCanvasSize(wrapRef, 1080, 180);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !spectrogram.data || spectrogram.n_frames === 0) return;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const rawStr = atob(spectrogram.data);
    const bytes = new Uint8Array(rawStr.length);
    for (let i = 0; i < rawStr.length; i++) bytes[i] = rawStr.charCodeAt(i);

    const { n_mels, n_frames, duration } = spectrogram;
    const off = document.createElement('canvas');
    off.width = n_frames;
    off.height = n_mels;
    const offCtx = off.getContext('2d')!;
    const img = offCtx.createImageData(n_frames, n_mels);

    for (let m = 0; m < n_mels; m++) {
      const yDest = n_mels - 1 - m;
      for (let f = 0; f < n_frames; f++) {
        const val = bytes[m * n_frames + f];
        const pIdx = (yDest * n_frames + f) * 4;
        img.data[pIdx] = Math.min(255, Math.floor(val * 1.15));
        img.data[pIdx + 1] = Math.floor(Math.pow(val / 255, 1.5) * 210);
        img.data[pIdx + 2] = val < 128 ? val + 30 : 255 - Math.floor((val - 128) * 1.2);
        img.data[pIdx + 3] = 255;
      }
    }
    offCtx.putImageData(img, 0, 0);

    const w = width;
    const h = height;
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(off, 0, 0, w, h);

    const dur = Math.max(0.5, duration);
    for (const ev of events) {
      const x1 = (ev.t_start / dur) * w;
      const x2 = Math.max(x1 + 3, (ev.t_end / dur) * w);
      ctx.fillStyle = ev.type === 'crack' || ev.type === 'strain' ? 'rgba(239,68,68,0.35)' : 'rgba(234,179,8,0.28)';
      ctx.fillRect(x1, 0, x2 - x1, h);
      ctx.fillStyle = '#ffffff';
      ctx.font = '11px sans-serif';
      const label = expertMode ? ev.type : tagLabel(ev.type, lang).split(' ')[0];
      ctx.fillText(label, x1 + 2, 14);
    }
  }, [spectrogram, events, expertMode, width, height, dpr, lang]);

  return (
    <div className="card">
      <div className="card-title">
        <span>{expertMode ? t('specTitleExpert') : t('specTitleSimple')}</span>
        <span className="metric-label">{t('specHint')}</span>
      </div>
      <div className="canvas-wrap" ref={wrapRef}>
        <canvas ref={canvasRef} style={{ width: '100%', height, display: 'block' }} />
      </div>
    </div>
  );
};
