import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api';
import { useI18n, useT } from '../i18n';
import { historyDict } from '../i18n/dict/history';
import type { AttemptListItem, ProgressResponse } from '../types';
import { tagLabel } from '../utils/labels';

export const History: React.FC = () => {
  const { lang } = useI18n();
  const t = useT(historyDict);
  const [attempts, setAttempts] = useState<AttemptListItem[]>([]);
  const [progress, setProgress] = useState<ProgressResponse | null>(null);
  const [selectedRef, setSelectedRef] = useState('');

  useEffect(() => {
    Promise.all([api.listAttempts(), api.getProgress()]).then(([a, p]) => {
      setAttempts(a);
      setProgress(p);
      const keys = Object.keys(p.per_reference);
      if (keys.length) setSelectedRef(keys[0]);
    });
  }, []);

  const refEntries = progress ? Object.entries(progress.per_reference) : [];
  const activePoints =
    progress && selectedRef && progress.per_reference[selectedRef]
      ? progress.per_reference[selectedRef].points.map((pt, i) => ({
          tryNum: t('tryIdx', { n: i + 1 }),
          score: pt.score,
        }))
      : [];

  return (
    <div>
      <h1 className="page-title">{t('title')}</h1>
      <p className="page-sub">{t('sub')}</p>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">
            <span>{t('trendTitle')}</span>
            {refEntries.length > 0 && (
              <select
                className="select"
                style={{ width: '100%', maxWidth: 220 }}
                value={selectedRef}
                onChange={(e) => setSelectedRef(e.target.value)}
              >
                {refEntries.map(([rid, info]) => (
                  <option key={rid} value={rid}>{info.name}</option>
                ))}
              </select>
            )}
          </div>
          {activePoints.length > 0 ? (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer>
                <LineChart data={activePoints}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#263147" />
                  <XAxis dataKey="tryNum" stroke="#93a3bd" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="#93a3bd" fontSize={11} />
                  <Tooltip contentStyle={{ background: '#131a26', border: '1px solid #263147' }} />
                  <Line type="monotone" dataKey="score" stroke="#22c55e" strokeWidth={2.5} name={t('scoreName')} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div style={{ color: 'var(--text-muted)' }}>{t('emptyTrend')}</div>
          )}
        </div>

        <div className="card">
          <div className="card-title">{t('habitsTitle')}</div>
          {progress && progress.frequent_tags.length > 0 ? (
            <div className="row-inline">
              {progress.frequent_tags.map((ft) => (
                <span key={ft.tag} className="badge badge-warn">
                  {t('habitBadge', { label: tagLabel(ft.tag, lang), count: ft.count })}
                </span>
              ))}
            </div>
          ) : (
            <div style={{ color: 'var(--text-muted)' }}>{t('emptyHabits')}</div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-title">{t('allTitle')}</div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{t('colDate')}</th>
                <th>{t('colRef')}</th>
                <th>{t('colScore')}</th>
                <th>{t('colAcc')}</th>
                <th>{t('colTags')}</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {attempts.map((a) => (
                <tr key={a.id}>
                  <td>{new Date(a.created_at).toLocaleString(lang === 'ko' ? 'ko-KR' : 'en-US')}</td>
                  <td>{a.reference_name}</td>
                  <td><b>{t('pts', { score: a.score.toFixed(1) })}</b></td>
                  <td>{a.summary.pitch_accuracy_pct.toFixed(1)}%</td>
                  <td>
                    {a.problem_tags.map((tag) => (
                      <span key={tag} className="badge" style={{ marginRight: 4 }}>{tagLabel(tag, lang)}</span>
                    ))}
                  </td>
                  <td>
                    <Link to={`/result/${a.id}`} className="btn btn-sm btn-primary">{t('viewBtn')}</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
