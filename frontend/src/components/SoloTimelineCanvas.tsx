import React, { useEffect, useMemo, useRef, useState } from 'react';
import { hzToMidi, midiToNoteName } from '../audio/yin';
import { useExpertMode } from '../context/ExpertModeContext';
import { useCanvasSize } from '../hooks/useCanvasSize';
import { useI18n, useT } from '../i18n';
import { soloTimelineDict } from '../i18n/dict/soloTimeline';
import type { SoloAnalysis } from '../types';
import {
  opennessLabel,
  REGISTER_COLOR,
  registerShort,
  VOWEL_COLOR,
  vowelLabel,
} from '../utils/labels';

interface Props {
  analysis: SoloAnalysis;
  selectedWindow?: { start: number; end: number } | null;
  onSelectWindow?: (start: number, end: number) => void;
}

const CONS_ICON: Record<string, string> = {
  plosive: '💥',
  fricative: '💨',
  glottal_hard: '⚡',
  nasal_glide: '〰',
  smooth: '○',
};

export const SoloTimelineCanvas: React.FC<Props> = ({
  analysis,
  selectedWindow,
  onSelectWindow,
}) => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(soloTimelineDict);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { width, height, dpr } = useCanvasSize(wrapRef, 1080, 365);

  const [hover, setHover] = useState<{
    x: number;
    y: number;
    t: number;
    note: string;
    reg: string;
    vowel: string;
    openness: string;
    extra: string;
  } | null>(null);
  const pointerDownX = useRef(0);

  const totalDur = Math.max(0.5, analysis.duration);

  const midiBounds = useMemo(() => {
    const vals: number[] = [];
    for (const f of analysis.frames.f0) if (f && f > 40) vals.push(hzToMidi(f));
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

    const ribbonH = h < 320 ? 28 : 34;
    const vH = h < 320 ? 36 : 44;
    const pitchH = Math.max(120, h - ribbonH - vH - 58);
    const ribbonTop = pitchH + 14;
    const vTop = ribbonTop + ribbonH + 18;

    const toX = (tm: number) => (tm / totalDur) * w;
    const toY = (m: number) =>
      pitchH - ((m - midiBounds.min) / Math.max(1, midiBounds.max - midiBounds.min)) * (pitchH - 24) - 10;

    if (selectedWindow) {
      const x1 = toX(selectedWindow.start);
      const x2 = toX(selectedWindow.end);
      ctx.fillStyle = 'rgba(56, 189, 248, 0.14)';
      ctx.fillRect(x1, 0, Math.max(3, x2 - x1), h);
    }

    ctx.font = '11px sans-serif';
    for (let m = midiBounds.min; m <= midiBounds.max; m++) {
      const y = toY(m);
      ctx.strokeStyle = m % 12 === 0 ? 'rgba(255,255,255,0.12)' : 'rgba(255,255,255,0.04)';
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

    const { t: tmArr, f0, register, vowel, hnr, h1h2 } = analysis.frames;

    ctx.lineWidth = 3.2;
    for (let i = 1; i < tmArr.length; i++) {
      const f1 = f0[i - 1];
      const f2 = f0[i];
      if (!f1 || !f2 || f1 <= 40 || f2 <= 40) continue;
      if (tmArr[i] - tmArr[i - 1] > 0.04) continue;
      const m1 = hzToMidi(f1);
      const m2 = hzToMidi(f2);
      if (Math.abs(m2 - m1) > 4.0) continue;
      ctx.strokeStyle = REGISTER_COLOR[register[i]] || '#22c55e';
      ctx.beginPath();
      ctx.moveTo(toX(tmArr[i - 1]), toY(m1));
      ctx.lineTo(toX(tmArr[i]), toY(m2));
      ctx.stroke();
    }

    for (const trItem of analysis.transitions) {
      const tx = toX(trItem.t);
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.4)';
      ctx.setLineDash([4, 3]);
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(tx, 10);
      ctx.lineTo(tx, ribbonTop + ribbonH + 4);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#e2e8f0';
      ctx.font = '10px sans-serif';
      ctx.fillText(
        `${registerShort(trItem.from_register, lang)}→${registerShort(trItem.to_register, lang)}`,
        Math.min(w - 75, tx + 3),
        14,
      );
    }

    ctx.fillStyle = '#94a3b8';
    ctx.font = '11px sans-serif';
    ctx.fillText(t('registerRibbon'), 6, ribbonTop - 4);
    let runStart = 0;
    while (runStart < tmArr.length) {
      const r = register[runStart];
      let runEnd = runStart + 1;
      while (runEnd < tmArr.length && register[runEnd] === r) runEnd++;
      if (r !== 'unvoiced') {
        const x1 = toX(tmArr[runStart]);
        const x2 = toX(tmArr[Math.min(tmArr.length - 1, runEnd - 1)] + 0.01);
        const bw = Math.max(2, x2 - x1);
        ctx.fillStyle = REGISTER_COLOR[r] || '#64748b';
        ctx.fillRect(x1, ribbonTop, bw, ribbonH);
        if (bw > 34) {
          ctx.fillStyle = '#080c12';
          ctx.font = 'bold 11px sans-serif';
          ctx.fillText(registerShort(r, lang), x1 + 4, ribbonTop + ribbonH * 0.62);
        }
      }
      runStart = runEnd;
    }

    ctx.fillStyle = '#94a3b8';
    ctx.font = '11px sans-serif';
    ctx.fillText(t('vowelRibbon'), 6, vTop - 4);
    let vs = 0;
    while (vs < tmArr.length) {
      const vw = vowel[vs];
      let ve = vs + 1;
      while (ve < tmArr.length && vowel[ve] === vw) ve++;
      if (vw) {
        const x1 = toX(tmArr[vs]);
        const x2 = toX(tmArr[Math.min(tmArr.length - 1, ve - 1)] + 0.01);
        const bw = Math.max(2, x2 - x1);
        ctx.fillStyle = VOWEL_COLOR[vw] || '#64748b';
        ctx.fillRect(x1, vTop, bw, vH);
        ctx.strokeStyle = 'rgba(8,12,18,0.6)';
        ctx.strokeRect(x1, vTop, bw, vH);
        if (bw > 18) {
          ctx.fillStyle = '#ffffff';
          ctx.font = 'bold 12px sans-serif';
          ctx.fillText(vowelLabel(vw, lang, true), x1 + Math.min(8, bw * 0.2), vTop + vH * 0.62);
        }
      }
      vs = ve;
    }

    ctx.font = '12px sans-serif';
    for (const ce of analysis.consonant_events) {
      const cx = toX(ce.t);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(CONS_ICON[ce.type] || '•', Math.max(2, cx - 4), vTop + 13);
    }

    ctx.fillStyle = '#94a3b8';
    ctx.font = '10px sans-serif';
    const step = totalDur > 12 ? 2.0 : 1.0;
    for (let tt = 0; tt <= totalDur; tt += step) {
      ctx.fillText(t('secTick', { t: tt.toFixed(0) }), toX(tt) + 2, h - 4);
    }

    void hnr;
    void h1h2;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis, totalDur, midiBounds, selectedWindow, width, height, dpr, lang]);

  const updateHover = (clientX: number, clientY: number) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const relX = Math.max(0, Math.min(1, (clientX - rect.left) / Math.max(1, rect.width)));
    const tHover = Math.max(0, Math.min(totalDur, relX * totalDur));

    const { t: tmArr, f0, register, vowel, openness, hnr, h1h2 } = analysis.frames;
    let best = 0;
    let bestD = Infinity;
    for (let i = 0; i < tmArr.length; i++) {
      const d = Math.abs(tmArr[i] - tHover);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    const fv = f0[best];
    setHover({
      x: clientX - rect.left,
      y: clientY - rect.top,
      t: tmArr[best] ?? 0,
      note: fv && fv > 40 ? `${midiToNoteName(hzToMidi(fv))}${expertMode ? ` (${fv.toFixed(0)}Hz)` : ''}` : t('unvoicedNote'),
      reg: registerShort(register[best], lang) || '-',
      vowel: vowel[best] ? vowelLabel(vowel[best]!, lang) : t('vowelFallback'),
      openness: openness[best] ? opennessLabel(openness[best], lang) : '-',
      extra: expertMode
        ? `HNR ${hnr[best]?.toFixed(1) ?? '-'}dB · H1-H2 ${h1h2[best]?.toFixed(1) ?? '-'}dB`
        : '',
    });
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    pointerDownX.current = e.clientX;
    updateHover(e.clientX, e.clientY);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (Math.abs(e.clientX - pointerDownX.current) >= 8) return;
    if (!onSelectWindow || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const tClick = ((e.clientX - rect.left) / Math.max(1, rect.width)) * totalDur;
    const ph = analysis.phrases.find((p) => tClick >= p.start && tClick <= p.end);
    if (ph) {
      onSelectWindow(ph.start, ph.end);
    } else {
      onSelectWindow(Math.max(0, tClick - 0.8), Math.min(totalDur, tClick + 0.8));
    }
  };

  return (
    <div className="card">
      <div className="card-title">
        <span>{t('title')}</span>
        <div className="row-inline" style={{ fontSize: '0.76rem' }}>
          <span className="badge" style={{ color: REGISTER_COLOR.chest }}>● {registerShort('chest', lang)}</span>
          <span className="badge" style={{ color: REGISTER_COLOR.mix }}>● {registerShort('mix', lang)}</span>
          <span className="badge" style={{ color: REGISTER_COLOR.belt }}>● {registerShort('belt', lang)}</span>
          <span className="badge" style={{ color: REGISTER_COLOR.head }}>● {registerShort('head', lang)}</span>
          <span className="badge" style={{ color: REGISTER_COLOR.breathy }}>● {registerShort('breathy', lang)}</span>
          <span className="badge" style={{ color: REGISTER_COLOR.pressed }}>● {registerShort('pressed', lang)}</span>
        </div>
      </div>

      <div className="canvas-wrap" ref={wrapRef}>
        <canvas
          ref={canvasRef}
          style={{ width: '100%', height, display: 'block', cursor: 'pointer', touchAction: 'pan-y' }}
          onPointerDown={handlePointerDown}
          onPointerMove={(e) => updateHover(e.clientX, e.clientY)}
          onPointerUp={handlePointerUp}
          onPointerLeave={() => setHover(null)}
        />
        {hover && (
          <div
            style={{
              position: 'absolute',
              left: Math.max(8, Math.min(hover.x + 12, width - 240)),
              top: Math.max(8, hover.y - 68),
              maxWidth: Math.max(180, width - 16),
              background: 'rgba(11, 15, 23, 0.92)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              padding: '6px 10px',
              fontSize: '0.78rem',
              pointerEvents: 'none',
              zIndex: 10,
            }}
          >
            <div><b>{t('tipLine1', { t: hover.t.toFixed(2), note: hover.note })}</b></div>
            <div>{t('tipLine2', { reg: hover.reg, vowel: hover.vowel, open: hover.openness })}</div>
            {hover.extra && <div style={{ color: 'var(--text-muted)' }}>{hover.extra}</div>}
          </div>
        )}
      </div>

      <div className="row-inline" style={{ marginTop: 8, fontSize: '0.76rem', color: 'var(--text-muted)' }}>
        <span>{t('consLegend')}</span>
      </div>
    </div>
  );
};
