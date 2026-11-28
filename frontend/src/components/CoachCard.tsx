import React from 'react';
import { useExpertMode } from '../context/ExpertModeContext';
import { useI18n, useT } from '../i18n';
import { coachCardDict } from '../i18n/dict/coachCard';
import type { CoachResponse } from '../types';
import { safetyLabel, tagLabel } from '../utils/labels';

interface Props {
  coach: CoachResponse;
  onJumpToProblem: (tStart: number, tEnd: number) => void;
  onStartExercise: (exerciseId: string) => void;
}

export const CoachCard: React.FC<Props> = ({ coach, onJumpToProblem, onStartExercise }) => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(coachCardDict);

  const safetyClass =
    coach.safety.level === 'stop'
      ? 'banner-bad'
      : coach.safety.level === 'caution'
        ? 'banner-warn'
        : 'banner-ok';

  const sourceLabel = coach.source.startsWith('ollama:')
    ? t('srcOllama', { model: coach.source.replace('ollama:', '') })
    : coach.source === 'gemini'
      ? t('srcGemini')
      : t('srcLocal');

  const tagText = tagLabel(coach.problem.tag, lang);

  return (
    <div className="card">
      <div className="card-title">
        <span>{t('title')}</span>
        <span className="badge">{sourceLabel}</span>
      </div>

      <div className={`banner ${safetyClass}`}>
        <div>
          <b>{t('safetyPrefix', { level: safetyLabel(coach.safety.level, lang) })}</b> {coach.safety.message}
        </div>
      </div>

      <div className="grid-2">
        <div style={{ padding: '0.75rem', borderRadius: 8, background: 'rgba(34, 197, 94, 0.08)', border: '1px solid rgba(34, 197, 94, 0.3)' }}>
          <div style={{ fontWeight: 700, color: '#86efac', marginBottom: 4 }}>{t('goodTitle')}</div>
          <div style={{ fontSize: '0.92rem' }}>{coach.good.text}</div>
        </div>

        <div style={{ padding: '0.75rem', borderRadius: 8, background: 'rgba(239, 68, 68, 0.08)', border: '1px solid rgba(239, 68, 68, 0.35)' }}>
          <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
            <span style={{ fontWeight: 700, color: '#fca5a5' }}>
              {t('problemTitle', { tag: tagText })}
              {expertMode ? ` (${coach.problem.tag})` : ''}
            </span>
            <button
              className="btn btn-sm"
              onClick={() => onJumpToProblem(coach.problem.t_start, coach.problem.t_end)}
            >
              {t('listenRangeBtn', {
                start: coach.problem.t_start.toFixed(1),
                end: coach.problem.t_end.toFixed(1),
              })}
            </button>
          </div>
          <div style={{ fontSize: '0.92rem' }}>{coach.problem.text}</div>
        </div>

        <div style={{ padding: '0.75rem', borderRadius: 8, background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.3)' }}>
          <div style={{ fontWeight: 700, color: 'var(--primary)', marginBottom: 4 }}>{t('tipTitle')}</div>
          <div style={{ fontSize: '0.92rem' }}>{coach.tip.text}</div>
        </div>

        <div style={{ padding: '0.75rem', borderRadius: 8, background: 'rgba(167, 139, 250, 0.08)', border: '1px solid rgba(167, 139, 250, 0.3)' }}>
          <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
            <span style={{ fontWeight: 700, color: 'var(--accent)' }}>{t('nextTitle')}</span>
            <button className="btn btn-sm btn-primary" onClick={() => onStartExercise(coach.next_exercise.id)}>
              {t('startExBtn', { name: coach.next_exercise.name })}
            </button>
          </div>
          <div style={{ fontSize: '0.92rem' }}>{coach.next_exercise.why}</div>
        </div>
      </div>
    </div>
  );
};
