import React, { useEffect, useMemo, useRef, useState } from 'react';
import { hzToMidi, midiToNoteName } from '../audio/yin';
import { useExpertMode } from '../context/ExpertModeContext';
import { useCanvasSize } from '../hooks/useCanvasSize';
import { useI18n, useT } from '../i18n';
import { analysisCanvasDict } from '../i18n/dict/analysisCanvas';
import type { AttemptAnalysis } from '../types';
import { registerShort } from '../utils/labels';

interface Props {
  analysis: AttemptAnalysis;
  prevAnalysis?: AttemptAnalysis | null;
  selectedWindow?: { start: number; end: number } | null;
  onSelectWindow?: (start: number, end: number) => void;
}

const EVENT_ICON: Record<string, string> = {
  crack: '⚡',
  register_flip: '↯',
  dropout: '✂',
  strain: '▲',
  rasp: '◆',
  flat: '↓',
  sharp: '↑',
  wobble: '〰',
};

export const AnalysisCanvas: React.FC<Props> = ({
  analysis,
  prevAnalysis,
  selectedWindow,
  onSelectWindow,
}) => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(analysisCanvasDict);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { width, height, dpr } = useCanvasSize(wrapRef, 1080, 320);

  const [zoom, setZoom] = useState(1);
  const [panStart, setPanStart] = useState(0);
  const [dragging, setDragging] = useState(false);
  const dragOrigin = useRef<{ x: number; pan: number }>({ x: 0, pan: 0 });
  const [hoverInfo, setHoverInfo] = useState<{
    x: number;
    y: number;
    t: number;
    note: string;
    pitchHint: string;
    reg: string;
    extra: string;
  } | null>(null);

  const totalDur = Math.max(0.5, analysis.duration);
  const viewDur = totalDur / zoom;
  const clampedStart = Math.max(0, Math.min(totalDur - viewDur, panStart));
  const viewEnd = clampedStart + viewDur;

  const midiBounds = useMemo(() => {
    const vals: number[] = [];
    for (const f of analysis.frames.f0) if (f && f > 40) vals.push(hzToMidi(f));
    for (const f of analysis.frames.ref_f0) if (f && f > 40) vals.push(hzToMidi(f));
    if (!vals.length) return { min: 45, max: 75 };
    return {
      min: Math.floor(Math.min(...vals)) - 3,
      max: Math.ceil(Math.max(...vals)) + 4,
    };
  }, [analysis]);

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

    const toX = (tm: number) => ((tm - clampedStart) / viewDur) * w;
    const toY = (m: number) =>
      h - ((m - midiBounds.min) / Math.max(1, midiBounds.max - midiBounds.min)) * (h - 32) - 16;

    if (selectedWindow) {
      const sx1 = toX(selectedWindow.start);
      const sx2 = toX(selectedWindow.end);
      ctx.fillStyle = 'rgba(56, 189, 248, 0.12)';
      ctx.fillRect(sx1, 0, Math.max(2, sx2 - sx1), h);
    }

    ctx.font = '11px sans-serif';
    for (let m = midiBounds.min; m <= midiBounds.max; m++) {
      const y = toY(m);
      ctx.strokeStyle = m % 12 === 0 ? 'rgba(255,255,255,0.14)' : 'rgba(255,255,255,0.04)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
      if (m % 2 === 0) {
        ctx.fillStyle = '#64748b';
        ctx.fillText(midiToNoteName(m), 6, y - 3);
      }
    }

    const bandHalfPx = Math.abs(toY(60 + 0.25) - toY(60));
    for (const seg of analysis.segments) {
      const x1 = toX(seg.start);
      const x2 = toX(seg.end);
      if (x2 < 0 || x1 > w) continue;
      const y = toY(seg.target_midi);
      ctx.fillStyle = 'rgba(148, 163, 184, 0.15)';
      ctx.fillRect(x1, y - bandHalfPx, Math.max(2, x2 - x1), bandHalfPx * 2);
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.45)';
      ctx.lineWidth = 1;
      ctx.strokeRect(x1, y - bandHalfPx, Math.max(2, x2 - x1), bandHalfPx * 2);
    }

    ctx.strokeStyle = 'rgba(56, 189, 248, 0.72)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    let started = false;
    const { t: tmArr, f0, ref_f0, state } = analysis.frames;
    for (let i = 0; i < tmArr.length; i++) {
      const rf = ref_f0[i];
      if (!rf || rf <= 40) {
        started = false;
        continue;
      }
      const x = toX(tmArr[i]);
      const y = toY(hzToMidi(rf));
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.stroke();

    if (prevAnalysis) {
      ctx.save();
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = 'rgba(167, 139, 250, 0.42)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      let pStarted = false;
      const pf0 = prevAnalysis.frames.f0;
      const pt = prevAnalysis.frames.t;
      for (let i = 0; i < pt.length; i++) {
        const f = pf0[i];
        if (!f || f <= 40) {
          pStarted = false;
          continue;
        }
        const x = toX(pt[i]);
        const y = toY(hzToMidi(f));
        if (!pStarted) {
          ctx.moveTo(x, y);
          pStarted = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
      ctx.restore();
    }

    const stateColor = (st: string) =>
      st === 'ok' ? '#22c55e' : st === 'warn' ? '#eab308' : st === 'bad' ? '#ef4444' : '#64748b';

    ctx.lineWidth = 3;
    for (let i = 1; i < tmArr.length; i++) {
      const fPrev = f0[i - 1];
      const fCurr = f0[i];
      if (!fPrev || !fCurr || fPrev <= 40 || fCurr <= 40) continue;
      if (tmArr[i] - tmArr[i - 1] > 0.04) continue;
      const m1 = hzToMidi(fPrev);
      const m2 = hzToMidi(fCurr);
      if (Math.abs(m2 - m1) > 3.0) continue;
      ctx.strokeStyle = stateColor(state[i]);
      ctx.beginPath();
      ctx.moveTo(toX(tmArr[i - 1]), toY(m1));
      ctx.lineTo(toX(tmArr[i]), toY(m2));
      ctx.stroke();
    }

    ctx.font = '13px sans-serif';
    for (const ev of analysis.events) {
      const ex = toX((ev.t_start + ev.t_end) * 0.5);
      if (ex < -10 || ex > w + 10) continue;
      const isCrit = ev.type === 'crack' || ev.type === 'strain' || ev.type === 'register_flip';
      ctx.strokeStyle = isCrit ? 'rgba(239, 68, 68, 0.7)' : 'rgba(234, 179, 8, 0.55)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(ex, 16);
      ctx.lineTo(ex, h - 8);
      ctx.stroke();

      ctx.fillStyle = isCrit ? '#ef4444' : '#eab308';
      ctx.fillText(EVENT_ICON[ev.type] || '!', ex - 6, 14);
    }

    ctx.fillStyle = '#94a3b8';
    ctx.font = '10px sans-serif';
    const step = viewDur > 8 ? 1.0 : 0.5;
    for (let tt = Math.ceil(clampedStart / step) * step; tt <= viewEnd; tt += step) {
      const tx = toX(tt);
      ctx.fillText(t('secTick', { t: tt.toFixed(1) }), tx + 2, h - 4);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis, prevAnalysis, clampedStart, viewDur, viewEnd, midiBounds, selectedWindow, width, height, dpr, lang]);

  const updateHoverFromPoint = (clientX: number, clientY: number) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const cssW = Math.max(1, rect.width);

    const relX = Math.max(0, Math.min(1, (clientX - rect.left) / cssW));
    const tHover = clampedStart + relX * viewDur;
    const { t: tmArr, f0, cents_err, register, hnr, h1h2, sfr } = analysis.frames;
    let bestI = 0;
    let bestD = Infinity;
    for (let i = 0; i < tmArr.length; i++) {
      const d = Math.abs(tmArr[i] - tHover);
      if (d < bestD) {
        bestD = d;
        bestI = i;
      }
    }
    const fv = f0[bestI];
    const ce = cents_err[bestI];
    const pitchHint =
      ce === null || ce === undefined
        ? '-'
        : Math.abs(ce) < 25
          ? t('pitchAccurate')
          : ce < 0
            ? t('pitchLow', { c: ce.toFixed(0) })
            : t('pitchHigh', { c: ce.toFixed(0) });

    const regStr = registerShort(register[bestI], lang) || '-';
    const hnrStr = hnr[bestI] != null ? `${hnr[bestI]!.toFixed(1)}dB` : '-';
    const h12Str = h1h2[bestI] != null ? `${h1h2[bestI]!.toFixed(1)}dB` : '-';
    const sfrStr = sfr[bestI] != null ? `${(sfr[bestI]! * 100).toFixed(1)}%` : '-';

    setHoverInfo({
      x: clientX - rect.left,
      y: clientY - rect.top,
      t: tmArr[bestI] ?? 0,
      note: fv && fv > 40 ? `${midiToNoteName(hzToMidi(fv))}${expertMode ? ` (${fv.toFixed(1)}Hz)` : ''}` : t('unvoiced'),
      pitchHint,
      reg: regStr,
      extra: expertMode
        ? t('extraExpert', { hnr: hnrStr, h12: h12Str, sfr: sfrStr })
        : t('extraSimple', {
            clarity: hnr[bestI] != null ? (hnr[bestI]! >= 15 ? t('clarityFirm') : t('clarityLoose')) : '-',
            ring: sfr[bestI] != null ? (sfr[bestI]! >= 0.08 ? t('ringForward') : t('ringSoft')) : '-',
          }),
    });
  };

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.25 : 0.8;
    setZoom(Math.max(1, Math.min(8, zoom * factor)));
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(true);
    dragOrigin.current = { x: e.clientX, pan: clampedStart };
    updateHoverFromPoint(e.clientX, e.clientY);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (dragging && zoom > 1) {
      const dx = e.clientX - dragOrigin.current.x;
      const dt = -(dx / Math.max(1, rect.width)) * viewDur;
      setPanStart(Math.max(0, Math.min(totalDur - viewDur, dragOrigin.current.pan + dt)));
    }
    updateHoverFromPoint(e.clientX, e.clientY);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const moved = Math.abs(e.clientX - dragOrigin.current.x);
    setDragging(false);
    if (moved < 6 && onSelectWindow && canvasRef.current) {
      const rect = canvasRef.current.getBoundingClientRect();
      const tClick = clampedStart + ((e.clientX - rect.left) / Math.max(1, rect.width)) * viewDur;
      const seg = analysis.segments.find((s) => tClick >= s.start && tClick <= s.end);
      if (seg) {
        onSelectWindow(seg.start, seg.end);
      } else {
        onSelectWindow(Math.max(0, tClick - 0.8), Math.min(totalDur, tClick + 0.8));
      }
    }
  };

  return (
    <div className="card">
      <div className="card-title">
        <span>{t('title')}</span>
        <div className="row-inline" style={{ fontSize: '0.78rem' }}>
          <span className="badge" style={{ color: '#38bdf8' }}>{t('legendGuide')}</span>
          <span className="badge badge-ok">{t('legendOk')}</span>
          <span className="badge badge-warn">{t('legendWarn')}</span>
          <span className="badge badge-bad">{t('legendBad')}</span>
          {prevAnalysis && <span className="badge" style={{ color: '#a78bfa' }}>{t('legendPrev')}</span>}
          <button
            className="btn btn-sm"
            onClick={() => setZoom((z) => Math.min(8, z * 1.4))}
            disabled={zoom >= 8}
          >
            {t('zoomIn')}
          </button>
          <button
            className="btn btn-sm"
            onClick={() => setZoom((z) => Math.max(1, z / 1.4))}
            disabled={zoom <= 1}
          >
            {t('zoomOut')}
          </button>
          {zoom > 1 && (
            <button className="btn btn-sm" onClick={() => { setZoom(1); setPanStart(0); }}>
              {t('zoomReset')}
            </button>
          )}
        </div>
      </div>

      <div className="canvas-wrap" ref={wrapRef}>
        <canvas
          ref={canvasRef}
          style={{
            width: '100%',
            height,
            display: 'block',
            touchAction: 'pan-y',
            cursor: zoom > 1 ? 'grab' : 'crosshair',
          }}
          onWheel={handleWheel}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={() => setDragging(false)}
          onPointerLeave={() => { setDragging(false); setHoverInfo(null); }}
        />
        {hoverInfo && (
          <div
            style={{
              position: 'absolute',
              left: Math.max(8, Math.min(hoverInfo.x + 12, width - 250)),
              top: Math.max(8, hoverInfo.y - 70),
              maxWidth: Math.max(180, width - 16),
              background: 'rgba(11, 15, 23, 0.92)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              padding: '6px 10px',
              fontSize: '0.76rem',
              pointerEvents: 'none',
              zIndex: 10,
            }}
          >
            <div><b>{t('tipLine1', { t: hoverInfo.t.toFixed(2), note: hoverInfo.note, hint: hoverInfo.pitchHint })}</b></div>
            <div>{t('tipLine2', { reg: hoverInfo.reg, extra: hoverInfo.extra })}</div>
          </div>
        )}
      </div>
    </div>
  );
};
