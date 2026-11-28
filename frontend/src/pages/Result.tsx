import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from '../api';
import { ABPlayerPanel } from '../components/ABPlayer';
import { AnalysisCanvas } from '../components/AnalysisCanvas';
import { CoachCard } from '../components/CoachCard';
import { MetricLanes } from '../components/MetricLanes';
import { ScoreCard } from '../components/ScoreCard';
import { SegmentStrip } from '../components/SegmentStrip';
import { Spectrogram } from '../components/Spectrogram';
import { useExpertMode } from '../context/ExpertModeContext';
import { useT } from '../i18n';
import { resultDict } from '../i18n/dict/result';
import type { AnalysisSegment, AttemptAnalysis } from '../types';

export const Result: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { expertMode } = useExpertMode();
  const t = useT(resultDict);

  const [analysis, setAnalysis] = useState<AttemptAnalysis | null>(null);
  const [prevAnalysis, setPrevAnalysis] = useState<AttemptAnalysis | null>(null);
  const [selectedSegIdx, setSelectedSegIdx] = useState<number | null>(null);
  const [abWindow, setAbWindow] = useState({
    refStart: 0,
    refEnd: 2,
    userStart: 0,
    userEnd: 2,
  });
  const [promoteMsg, setPromoteMsg] = useState('');
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!id) return;
    setErr('');
    setPrevAnalysis(null);
    api
      .getAttempt(id)
      .then((data) => {
        setAnalysis(data);
        const pStart = data.coach.problem.t_start ?? 0;
        const pEnd = data.coach.problem.t_end ?? Math.min(2, data.duration);
        setAbWindow({
          refStart: pStart,
          refEnd: Math.max(pStart + 0.5, pEnd),
          userStart: pStart,
          userEnd: Math.max(pStart + 0.5, pEnd),
        });

        if (data.comparison?.prev_attempt_id) {
          void api
            .getAttempt(data.comparison.prev_attempt_id)
            .then(setPrevAnalysis)
            .catch(() => {});
        }
      })
      .catch((e) => setErr(String(e)));
  }, [id]);

  if (err) {
    return <div className="banner banner-bad">{err}</div>;
  }
  if (!analysis) {
    return <div className="card">{t('loading')}</div>;
  }

  const handleSelectSegment = (seg: AnalysisSegment, idx: number) => {
    setSelectedSegIdx(idx);
    setAbWindow({
      refStart: seg.ref_start,
      refEnd: seg.ref_end,
      userStart: seg.start,
      userEnd: seg.end,
    });
  };

  const handleJumpToTime = (tStart: number, tEnd: number) => {
    setSelectedSegIdx(null);
    setAbWindow({
      refStart: tStart,
      refEnd: Math.max(tStart + 0.5, tEnd),
      userStart: tStart,
      userEnd: Math.max(tStart + 0.5, tEnd),
    });
  };

  const handlePromote = async () => {
    try {
      const ref = await api.promoteAttempt(analysis.attempt_id);
      setPromoteMsg(t('promotedMsg', { name: ref.name }));
    } catch (e) {
      setErr(String(e));
    }
  };

  return (
    <div>
      <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: '0.75rem' }}>
        <div>
          <h1 className="page-title">{t('title')}</h1>
          <p className="page-sub" style={{ marginBottom: 0 }}>
            {analysis.reference_name || analysis.reference_id} · {t('duration', { dur: analysis.duration.toFixed(1) })}
          </p>
        </div>
        <div className="row-inline">
          <button
            className="btn btn-primary"
            onClick={() => navigate(`/practice?referenceId=${encodeURIComponent(analysis.reference_id)}`)}
          >
            {t('retryBtn')}
          </button>
          <button className="btn" onClick={handlePromote}>
            {t('promoteBtn')}
          </button>
        </div>
      </div>

      {promoteMsg && <div className="banner banner-ok">{promoteMsg}</div>}

      {analysis.quality.warnings.length > 0 && (
        <div className="banner banner-warn">
          <div>
            <b>{t('qualityTitle')}</b> {analysis.quality.warnings.join(' · ')}
            {expertMode ? ` (SNR ${analysis.quality.snr_db} dB)` : ''}
          </div>
        </div>
      )}

      <ScoreCard summary={analysis.summary} comparison={analysis.comparison} />

      <CoachCard
        coach={analysis.coach}
        onJumpToProblem={handleJumpToTime}
        onStartExercise={(exId) => navigate(`/practice?exercise=${encodeURIComponent(exId)}`)}
      />

      <ABPlayerPanel
        referenceId={analysis.reference_id}
        attemptId={analysis.attempt_id}
        windowRange={abWindow}
      />

      <AnalysisCanvas
        analysis={analysis}
        prevAnalysis={prevAnalysis}
        selectedWindow={{ start: abWindow.userStart, end: abWindow.userEnd }}
        onSelectWindow={handleJumpToTime}
      />

      <SegmentStrip
        segments={analysis.segments}
        selectedIdx={selectedSegIdx}
        onSelect={handleSelectSegment}
      />

      {analysis.events.length > 0 && (
        <div className="card">
          <div className="card-title">{t('eventsTitle', { count: analysis.events.length })}</div>
          <div className="row-inline">
            {analysis.events.map((ev, i) => (
              <button
                key={`${ev.type}-${i}`}
                className="btn btn-sm"
                style={{
                  borderColor: ev.type === 'crack' || ev.type === 'strain' ? 'var(--bad)' : 'var(--warn)',
                }}
                onClick={() =>
                  setAbWindow({
                    refStart: ev.ref_t_start,
                    refEnd: Math.max(ev.ref_t_start + 0.4, ev.ref_t_end),
                    userStart: ev.t_start,
                    userEnd: Math.max(ev.t_start + 0.4, ev.t_end),
                  })
                }
              >
                {t('secTag', { t: ev.t_start.toFixed(1) })} {ev.description}
              </button>
            ))}
          </div>
        </div>
      )}

      <MetricLanes analysis={analysis} />

      <Spectrogram spectrogram={analysis.spectrogram} events={analysis.events} />

      {analysis.comparison && (
        <div className="card">
          <div className="card-title">{t('diffTitle')}</div>
          <div className="grid-2">
            <div>
              <div className="form-label">{t('improvedLabel')}</div>
              {analysis.comparison.improved.length ? (
                analysis.comparison.improved.map((item, i) => (
                  <div key={i} className="badge badge-ok" style={{ marginRight: 6, marginTop: 4 }}>{item}</div>
                ))
              ) : (
                <div style={{ color: 'var(--text-muted)', fontSize: '0.88rem' }}>{t('noImproved')}</div>
              )}
            </div>
            <div>
              <div className="form-label">{t('regressedLabel')}</div>
              {analysis.comparison.regressed.length ? (
                analysis.comparison.regressed.map((item, i) => (
                  <div key={i} className="badge badge-bad" style={{ marginRight: 6, marginTop: 4 }}>{item}</div>
                ))
              ) : (
                <div style={{ color: 'var(--text-muted)', fontSize: '0.88rem' }}>{t('noRegressed')}</div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
