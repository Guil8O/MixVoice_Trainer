import React from 'react';
import { useExpertMode } from '../context/ExpertModeContext';
import { useI18n, useT } from '../i18n';
import { scoreCardDict } from '../i18n/dict/scoreCard';
import type { AnalysisComparison, AnalysisSummary } from '../types';
import {
  describeCents,
  describeHnr,
  describeSfr,
  describeStability,
  registerShort,
} from '../utils/labels';

interface Props {
  summary: AnalysisSummary;
  comparison: AnalysisComparison | null;
}

const BarRow: React.FC<{ label: string; score: number; hint: string; ptsText: string }> = ({
  label,
  score,
  hint,
  ptsText,
}) => {
  const color = score >= 80 ? 'var(--ok)' : score >= 60 ? 'var(--warn)' : 'var(--bad)';
  return (
    <div style={{ marginBottom: 8 }}>
      <div className="row-inline" style={{ justifyContent: 'space-between', fontSize: '0.84rem', marginBottom: 3 }}>
        <span>
          <b>{label}</b> <span style={{ color: 'var(--text-muted)' }}>· {hint}</span>
        </span>
        <b style={{ color }}>{ptsText}</b>
      </div>
      <div style={{ height: 8, background: '#080c12', borderRadius: 999, overflow: 'hidden', border: '1px solid var(--border)' }}>
        <div style={{ width: `${Math.max(4, Math.min(100, score))}%`, height: '100%', background: color, borderRadius: 999 }} />
      </div>
    </div>
  );
};

export const ScoreCard: React.FC<Props> = ({ summary, comparison }) => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(scoreCardDict);

  const scoreColor =
    summary.score >= 80 ? 'var(--ok)' : summary.score >= 60 ? 'var(--warn)' : 'var(--bad)';

  const sub = summary.subscores || {
    pitch: summary.pitch_accuracy_pct,
    stability: Math.max(0, 100 - summary.stability * 1.3),
    closure: Math.min(100, (summary.hnr_mean / 22) * 100),
    resonance: Math.min(100, 35 + (summary.sfr_mean / 0.25) * 65),
    mix_balance: summary.score,
  };

  return (
    <div className="card">
      <div className="grid-2" style={{ alignItems: 'center' }}>
        <div>
          <div className="metric-label">{t('overallLabel')}</div>
          <div className="metric-big" style={{ color: scoreColor, marginBottom: 6 }}>
            {summary.score.toFixed(1)} <span style={{ fontSize: '1rem', color: 'var(--text-muted)' }}>/ 100</span>
          </div>
          {comparison && (
            <div style={{ fontSize: '0.88rem', marginBottom: 8 }}>
              {t('vsPrev')}{' '}
              <b style={{ color: comparison.score_delta >= 0 ? 'var(--ok)' : 'var(--bad)' }}>
                {t('pts', {
                  score: comparison.score_delta >= 0 ? `+${comparison.score_delta}` : comparison.score_delta,
                })}
              </b>
            </div>
          )}

          <div style={{ fontSize: '0.86rem', color: 'var(--text-muted)', marginTop: 8 }}>
            <div>
              {t('pitchAcc')} <b style={{ color: 'var(--text)' }}>{summary.pitch_accuracy_pct.toFixed(0)}%</b> ({describeCents(summary.mean_abs_cents, lang)})
            </div>
            <div>
              {t('loudnessLabel')}{' '}
              <b style={{ color: 'var(--text)' }}>
                {summary.relative_lufs >= 2
                  ? t('loudStrong')
                  : summary.relative_lufs <= -3
                    ? t('loudSoft')
                    : t('loudNormal')}
              </b>
              {expertMode && ` (${summary.relative_lufs >= 0 ? '+' : ''}${summary.relative_lufs} LUFS)`}
            </div>
            <div>
              {t('regUsed')}{' '}
              {Object.entries(summary.register_distribution)
                .map(([k, v]) => `${registerShort(k, lang)} ${(v * 100).toFixed(0)}%`)
                .join(' · ') || '-'}
            </div>
          </div>

          {expertMode && (
            <div style={{ marginTop: 8, padding: '0.5rem 0.65rem', background: '#080c12', borderRadius: 8, fontSize: '0.78rem', color: 'var(--text-muted)' }}>
              {t('expertSummary', {
                cents: summary.mean_abs_cents,
                sigma: summary.stability,
                hnr: summary.hnr_mean,
                h12: summary.h1h2_mean,
                sfr: (summary.sfr_mean * 100).toFixed(1),
                sfrDb: summary.sfr_db_mean,
                jitter: (summary.jitter * 100).toFixed(2),
              })}
            </div>
          )}
        </div>

        <div>
          <BarRow
            label={t('ax1')}
            score={sub.pitch}
            hint={describeCents(summary.mean_abs_cents, lang)}
            ptsText={t('pts', { score: sub.pitch.toFixed(0) })}
          />
          <BarRow
            label={t('ax2')}
            score={sub.stability}
            hint={describeStability(summary.stability, lang)}
            ptsText={t('pts', { score: sub.stability.toFixed(0) })}
          />
          <BarRow
            label={t('ax3')}
            score={sub.closure}
            hint={describeHnr(summary.hnr_mean, lang)}
            ptsText={t('pts', { score: sub.closure.toFixed(0) })}
          />
          <BarRow
            label={t('ax4')}
            score={sub.resonance}
            hint={describeSfr(summary.sfr_mean, lang)}
            ptsText={t('pts', { score: sub.resonance.toFixed(0) })}
          />
          <BarRow
            label={t('ax5')}
            score={sub.mix_balance}
            hint={sub.mix_balance >= 80 ? t('ax5Good') : t('ax5Hint')}
            ptsText={t('pts', { score: sub.mix_balance.toFixed(0) })}
          />
        </div>
      </div>
    </div>
  );
};
