import React, { useEffect, useRef } from 'react';
import { hzToMidi, midiToNoteName } from '../audio/yin';
import { useCanvasSize } from '../hooks/useCanvasSize';
import type { RefNote } from '../types';

interface PitchPoint {
  t: number;
  hz: number | null;
}

interface Props {
  refNotes: RefNote[];
  duration: number;
  points: PitchPoint[];
  currentTime: number;
}

export const LivePitchCanvas: React.FC<Props> = ({ refNotes, duration, points, currentTime }) => {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { width, height, dpr } = useCanvasSize(wrapRef, 960, 260);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = width;
    const h = height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#080c12';
    ctx.fillRect(0, 0, w, h);

    const midis = refNotes.map((n) => n.midi);
    const minMidi = midis.length ? Math.min(...midis) - 5 : 45;
    const maxMidi = midis.length ? Math.max(...midis) + 7 : 75;
    const totalDur = Math.max(2, duration);

    const toX = (t: number) => (t / totalDur) * w;
    const toY = (m: number) => h - ((m - minMidi) / Math.max(1, maxMidi - minMidi)) * (h - 24) - 12;

    // Grid lines
    ctx.strokeStyle = 'rgba(255,255,255,0.06)';
    ctx.lineWidth = 1;
    ctx.font = '11px sans-serif';
    ctx.fillStyle = '#64748b';
    for (let m = Math.ceil(minMidi); m <= Math.floor(maxMidi); m += 2) {
      const y = toY(m);
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
      if (m % 4 === 0) {
        ctx.fillText(midiToNoteName(m), 4, y - 2);
      }
    }

    // Reference note bars
    for (const n of refNotes) {
      const x1 = toX(n.start);
      const x2 = toX(n.end);
      const y = toY(n.midi);
      ctx.fillStyle = 'rgba(56, 189, 248, 0.22)';
      ctx.fillRect(x1, y - 6, Math.max(2, x2 - x1), 12);
      ctx.strokeStyle = 'rgba(56, 189, 248, 0.8)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x1, y);
      ctx.lineTo(x2, y);
      ctx.stroke();
    }

    // Playhead
    const px = toX(Math.min(totalDur, currentTime));
    ctx.strokeStyle = 'rgba(234, 179, 8, 0.7)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(px, 0);
    ctx.lineTo(px, h);
    ctx.stroke();

    // User pitch trace
    ctx.lineWidth = 2.5;
    for (let i = 0; i < points.length; i++) {
      const pt = points[i];
      if (pt.hz === null) continue;
      const m = hzToMidi(pt.hz);
      const x = toX(pt.t);
      const y = toY(m);
      ctx.fillStyle = '#22c55e';
      ctx.beginPath();
      ctx.arc(x, y, 2.8, 0, Math.PI * 2);
      ctx.fill();
    }
  }, [refNotes, duration, points, currentTime, width, height, dpr]);

  return (
    <div className="canvas-wrap" ref={wrapRef}>
      <canvas ref={canvasRef} style={{ width: '100%', height, display: 'block' }} />
    </div>
  );
};
