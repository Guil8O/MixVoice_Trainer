import React from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useT } from '../i18n';
import { miscDict } from '../i18n/dict/misc';
import type { EqCurveData } from '../types';

interface Props {
  eqCurve: EqCurveData;
}

export const EqCurve: React.FC<Props> = ({ eqCurve }) => {
  const t = useT(miscDict);
  const data = eqCurve.band_centers.map((f, i) => ({
    freq: f >= 1000 ? `${(f / 1000).toFixed(1)}k` : `${f}`,
    gain: eqCurve.gains_db[i] ?? 0,
  }));

  return (
    <div style={{ width: '100%', height: 220 }}>
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 10, right: 16, left: -10, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#263147" />
          <XAxis dataKey="freq" stroke="#93a3bd" fontSize={11} />
          <YAxis domain={[-7, 7]} stroke="#93a3bd" fontSize={11} unit="dB" />
          <Tooltip
            contentStyle={{ background: '#131a26', border: '1px solid #263147', borderRadius: 8 }}
          />
          <Line type="monotone" dataKey="gain" stroke="#38bdf8" strokeWidth={2.5} dot={{ r: 3 }} name={t('eqName')} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
};
