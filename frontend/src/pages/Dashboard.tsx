import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api';
import { midiToNoteName } from '../audio/yin';
import { useExpertMode } from '../context/ExpertModeContext';
import { useI18n, useT } from '../i18n';
import { dashboardDict } from '../i18n/dict/dashboard';
import type { AttemptListItem, HealthResponse, ProgressResponse } from '../types';
import { describeRt60, describeSnr, tagLabel, voiceTypeLabel } from '../utils/labels';

export const Dashboard: React.FC = () => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(dashboardDict);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [attempts, setAttempts] = useState<AttemptListItem[]>([]);
  const [progress, setProgress] = useState<ProgressResponse | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    Promise.all([api.health(), api.listAttempts(), api.getProgress()])
      .then(([h, a, p]) => {
        setHealth(h);
        setAttempts(a);
        setProgress(p);
      })
      .catch((e) => setErr(String(e)));
  }, []);

  const chartData = [...attempts]
    .slice(0, 12)
    .reverse()
    .map((a, i) => ({
      idx: t('attemptIdx', { n: i + 1 }),
      score: a.score,
      acc: a.summary.pitch_accuracy_pct,
    }));

  const coachLabel =
    health?.coach_mode === 'ollama'
      ? t('coachOllama')
      : health?.coach_mode === 'gemini'
        ? t('coachGemini')
        : t('coachLocal');

  return (
    <div>
      <h1 className="page-title">{t('title')}</h1>
      <p className="page-sub">{t('sub')}</p>

      {err && <div className="banner banner-bad">{err}</div>}

      {health && !health.active_mic_profile && (
        <div className="banner banner-warn">
          <span>{t('micBanner')}</span>
          <Link to="/calibration" className="btn btn-primary btn-sm">
            {t('micBannerBtn')}
          </Link>
        </div>
      )}

      <div className="grid-3">
        <div className="card">
          <div className="metric-label">{t('micStatusTitle')}</div>
          {health?.active_mic_profile ? (
            <>
              <div style={{ fontWeight: 700, fontSize: '1.08rem', margin: '4px 0' }}>
                {health.active_mic_profile.name}
              </div>
              <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                {t('noiseLbl')}: {describeSnr(health.active_mic_profile.snr_db, lang)} · {t('reverbLbl')}: {describeRt60(health.active_mic_profile.rt60_sec, lang)}
                {expertMode && ` (SNR ${health.active_mic_profile.snr_db}dB, RT60 ${health.active_mic_profile.rt60_sec}s)`}
              </div>
            </>
          ) : (
            <div style={{ color: 'var(--warn)', marginTop: 6 }}>{t('micUnset')}</div>
          )}
          <div style={{ marginTop: 10 }}>
            <Link to="/calibration" className="btn btn-sm">{t('micBtn')}</Link>
          </div>
        </div>

        <div className="card">
          <div className="metric-label">{t('rangeTitle')}</div>
          {health ? (
            <>
              <div style={{ fontWeight: 700, fontSize: '1.08rem', margin: '4px 0' }}>
                {voiceTypeLabel(health.profile.voice_type, lang)}
              </div>
              <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                {t('rangeSummary', {
                  low: midiToNoteName(health.profile.lowest_midi),
                  high: midiToNoteName(health.profile.highest_midi),
                  pass: midiToNoteName(health.profile.passaggio_midi),
                  root: midiToNoteName(health.profile.root_midi),
                })}
              </div>
            </>
          ) : (
            <div>{t('loading')}</div>
          )}
          <div style={{ marginTop: 10 }}>
            <Link to="/range" className="btn btn-sm">{t('rangeBtn')}</Link>
          </div>
        </div>

        <div className="card">
          <div className="metric-label">{t('coachTitle')}</div>
          <div style={{ fontWeight: 700, fontSize: '1.08rem', margin: '4px 0' }}>
            {coachLabel}
          </div>
          <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
            {t('coachDesc')}
          </div>
          <div className="row-inline" style={{ marginTop: 10 }}>
            <Link to="/practice" className="btn btn-primary btn-sm">{t('practiceBtn')}</Link>
            <Link to="/analyze" className="btn btn-sm">{t('analyzeBtn')}</Link>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">{t('chartTitle')}</div>
          {chartData.length > 0 ? (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer>
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#263147" />
                  <XAxis dataKey="idx" stroke="#93a3bd" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="#93a3bd" fontSize={11} />
                  <Tooltip contentStyle={{ background: '#131a26', border: '1px solid #263147' }} />
                  <Line type="monotone" dataKey="score" stroke="#38bdf8" strokeWidth={2.5} name={t('scoreSeries')} />
                  <Line type="monotone" dataKey="acc" stroke="#22c55e" strokeWidth={2} name={t('accSeries')} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div style={{ color: 'var(--text-muted)', padding: '2rem 0', textAlign: 'center' }}>
              {t('noAttempts')}
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-title">{t('habitsTitle')}</div>
          {progress && progress.frequent_tags.length > 0 ? (
            <div className="row-inline">
              {progress.frequent_tags.map((ft) => (
                <span key={ft.tag} className="badge badge-warn">
                  {t('habitCount', { label: tagLabel(ft.tag, lang), count: ft.count })}
                </span>
              ))}
            </div>
          ) : (
            <div style={{ color: 'var(--text-muted)' }}>{t('noHabits')}</div>
          )}

          <div className="card-title" style={{ marginTop: '1.1rem' }}>{t('recentTitle')}</div>
          {attempts.slice(0, 5).map((a) => (
            <div
              key={a.id}
              className="row-inline"
              style={{ justifyContent: 'space-between', padding: '0.45rem 0', borderBottom: '1px solid var(--border)' }}
            >
              <div>
                <Link to={`/result/${a.id}`} style={{ fontWeight: 600 }}>{a.reference_name}</Link>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  {new Date(a.created_at).toLocaleString(lang === 'ko' ? 'ko-KR' : 'en-US')}
                </div>
              </div>
              <span className={`badge ${a.score >= 80 ? 'badge-ok' : a.score >= 60 ? 'badge-warn' : 'badge-bad'}`}>
                {t('pts', { score: a.score.toFixed(1) })}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
