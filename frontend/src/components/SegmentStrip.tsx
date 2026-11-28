import React from 'react';
import { useExpertMode } from '../context/ExpertModeContext';
import { useI18n, useT } from '../i18n';
import { segmentStripDict } from '../i18n/dict/segmentStrip';
import type { AnalysisSegment } from '../types';
import { registerShort, verdictLabel } from '../utils/labels';

interface Props {
  segments: AnalysisSegment[];
  selectedIdx: number | null;
  onSelect: (seg: AnalysisSegment, idx: number) => void;
}

export const SegmentStrip: React.FC<Props> = ({ segments, selectedIdx, onSelect }) => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(segmentStripDict);
  const selected = selectedIdx !== null ? segments[selectedIdx] : null;

  return (
    <div className="card">
      <div className="card-title">
        <span>{t('title')}</span>
        <span className="metric-label">{t('hint')}</span>
      </div>
      <div className="segment-strip">
        {segments.map((seg, i) => {
          const cls =
            seg.verdict === 'accurate'
              ? 'seg-ok'
              : seg.verdict === 'cracked' || seg.verdict === 'strained' || seg.verdict === 'missing'
                ? 'seg-bad'
                : 'seg-warn';
          return (
            <button
              key={`${seg.start}-${i}`}
              className={`segment-chip ${cls} ${selectedIdx === i ? 'selected' : ''}`}
              onClick={() => onSelect(seg, i)}
              style={{ color: 'var(--text)' }}
            >
              <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>{seg.note_name}</div>
              <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                {t('scoreShort', { verdict: verdictLabel(seg.verdict, lang), score: seg.score.toFixed(0) })}
              </div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                {registerShort(seg.dominant_register, lang)}
              </div>
            </button>
          );
        })}
      </div>
      {selected && (
        <div
          style={{
            marginTop: 8,
            padding: '0.65rem 0.85rem',
            borderRadius: 8,
            background: 'var(--bg-elevated)',
            border: '1px solid var(--border)',
            fontSize: '0.9rem',
          }}
        >
          <b>
            {t('rangeLabel', {
              note: selected.note_name,
              start: selected.start.toFixed(2),
              end: selected.end.toFixed(2),
            })}
          </b>{' '}
          {selected.detail}{' '}
          {expertMode && selected.mean_cents !== null && (
            <span style={{ color: 'var(--text-muted)' }}>
              {t('expertDetail', {
                cents: `${selected.mean_cents >= 0 ? '+' : ''}${selected.mean_cents}`,
                sigma: selected.stability ?? '-',
              })}
            </span>
          )}
        </div>
      )}
    </div>
  );
};
