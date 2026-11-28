import React from 'react';
import { useT } from '../i18n';
import { miscDict } from '../i18n/dict/misc';

interface Props {
  rmsDb: number;
  peakDb: number;
}

export const LevelMeter: React.FC<Props> = ({ rmsDb, peakDb }) => {
  const t = useT(miscDict);
  const minDb = -60;
  const maxDb = 0;
  const clampPct = (db: number) => Math.max(0, Math.min(100, ((db - minDb) / (maxDb - minDb)) * 100));
  const rmsPct = clampPct(rmsDb);
  const peakPct = clampPct(peakDb);
  const targetStart = clampPct(-18);
  const targetEnd = clampPct(-6);

  const inZone = rmsDb >= -22 && peakDb < -1.5;
  const clipping = peakDb >= -1.0;

  return (
    <div>
      <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
        <span className="metric-label">{t('levelLabel')}</span>
        <span className={`badge ${clipping ? 'badge-bad' : inZone ? 'badge-ok' : 'badge-warn'}`}>
          RMS {rmsDb.toFixed(1)} dBFS / Peak {peakDb.toFixed(1)} dBFS
        </span>
      </div>
      <div
        style={{
          position: 'relative',
          height: 22,
          background: '#080c12',
          borderRadius: 6,
          border: '1px solid var(--border)',
          overflow: 'hidden',
        }}
      >
        {/* Target green zone */}
        <div
          style={{
            position: 'absolute',
            left: `${targetStart}%`,
            width: `${targetEnd - targetStart}%`,
            top: 0,
            bottom: 0,
            background: 'rgba(34, 197, 94, 0.16)',
            borderLeft: '1px dashed rgba(34, 197, 94, 0.5)',
            borderRight: '1px dashed rgba(34, 197, 94, 0.5)',
          }}
        />
        {/* RMS bar */}
        <div
          style={{
            position: 'absolute',
            left: 0,
            top: 3,
            bottom: 3,
            width: `${rmsPct}%`,
            background: clipping ? 'var(--bad)' : inZone ? 'var(--ok)' : 'var(--primary)',
            transition: 'width 60ms linear',
            borderRadius: 4,
          }}
        />
        {/* Peak marker */}
        <div
          style={{
            position: 'absolute',
            left: `${peakPct}%`,
            top: 0,
            bottom: 0,
            width: 3,
            background: clipping ? '#ff4444' : '#ffffff',
          }}
        />
      </div>
    </div>
  );
};
