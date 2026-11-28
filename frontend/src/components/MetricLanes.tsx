import React, { useEffect, useRef, useState } from 'react';
import { useExpertMode } from '../context/ExpertModeContext';
import { useCanvasSize } from '../hooks/useCanvasSize';
import { useI18n, useT } from '../i18n';
import { metricLanesDict } from '../i18n/dict/metricLanes';
import type { AttemptAnalysis } from '../types';

interface Props {
  analysis: AttemptAnalysis;
}

type LaneKey = 'loudness_db' | 'hnr' | 'h1h2' | 'sfr';

export const MetricLanes: React.FC<Props> = ({ analysis }) => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(metricLanesDict);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { width, height, dpr } = useCanvasSize(wrapRef, 1080, 220);

  const [active, setActive] = useState<Record<LaneKey, boolean>>({
    loudness_db: true,
    hnr: true,
    h1h2: true,
    sfr: false,
  });

  const laneMeta: Record<LaneKey, { easy: string; expert: string; color: string; min: number; max: number }> = {
    loudness_db: { easy: t('loudEasy'), expert: t('loudExpert'), color: '#38bdf8', min: -55, max: 0 },
    hnr: { easy: t('hnrEasy'), expert: t('hnrExpert'), color: '#22c55e', min: 0, max: 35 },
    h1h2: { easy: t('h12Easy'), expert: t('h12Expert'), color: '#eab308', min: -12, max: 18 },
    sfr: { easy: t('sfrEasy'), expert: t('sfrExpert'), color: '#a78bfa', min: 0, max: 0.35 },
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const enabled = (Object.keys(active) as LaneKey[]).filter((k) => active[k]);
    const w = width;
    const h = height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#080c12';
    ctx.fillRect(0, 0, w, h);

    if (!enabled.length) return;
    const laneH = h / enabled.length;
    const tm = analysis.frames.t;
    const dur = Math.max(0.5, analysis.duration);

    enabled.forEach((key, idx) => {
      const top = idx * laneH;
      const meta = laneMeta[key];
      const vals = analysis.frames[key];

      ctx.strokeStyle = 'rgba(255,255,255,0.08)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, top + laneH);
      ctx.lineTo(w, top + laneH);
      ctx.stroke();

      ctx.fillStyle = meta.color;
      ctx.font = '11px sans-serif';
      ctx.fillText(expertMode ? meta.expert : meta.easy, 8, top + 14);

      ctx.strokeStyle = meta.color;
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < tm.length; i++) {
        const v = vals[i];
        if (v === null || v === undefined) {
          started = false;
          continue;
        }
        const x = (tm[i] / dur) * w;
        const norm = Math.max(0, Math.min(1, (v - meta.min) / (meta.max - meta.min)));
        const y = top + laneH - 6 - norm * (laneH - 22);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis, active, expertMode, width, height, dpr, lang]);

  return (
    <div className="card">
      <div className="card-title">
        <span>{expertMode ? t('titleExpert') : t('titleSimple')}</span>
        <div className="row-inline">
          {(Object.keys(laneMeta) as LaneKey[]).map((k) => (
            <label key={k} style={{ fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: 4, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={active[k]}
                onChange={() => setActive((prev) => ({ ...prev, [k]: !prev[k] }))}
              />
              <span style={{ color: laneMeta[k].color }}>
                {expertMode ? laneMeta[k].expert.split(' ')[0] : laneMeta[k].easy.split(' ')[0]}
              </span>
            </label>
          ))}
        </div>
      </div>
      <div className="canvas-wrap" ref={wrapRef}>
        <canvas ref={canvasRef} style={{ width: '100%', height, display: 'block' }} />
      </div>
    </div>
  );
};
