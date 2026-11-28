import React from 'react';
import { midiToNoteName } from '../audio/yin';
import { useT } from '../i18n';
import { miscDict } from '../i18n/dict/misc';

interface Props {
  lowestMidi: number;
  highestMidi: number;
  passaggioMidi: number;
}

const BLACK_PCS = new Set([1, 3, 6, 8, 10]);

export const PianoRange: React.FC<Props> = ({ lowestMidi, highestMidi, passaggioMidi }) => {
  const t = useT(miscDict);
  const low = Math.round(lowestMidi);
  const high = Math.round(highestMidi);
  const pass = Math.round(passaggioMidi);
  const keys: number[] = [];
  for (let m = 36; m <= 84; m++) keys.push(m);

  return (
    <div>
      <div style={{ overflowX: 'auto', paddingBottom: 6, WebkitOverflowScrolling: 'touch' }}>
        <div style={{ display: 'flex', gap: 1, minWidth: 680 }}>
          {keys.map((m) => {
            const isBlack = BLACK_PCS.has(m % 12);
            const inRange = m >= low && m <= high;
            const isPass = m === pass;
            const bg = isPass
              ? '#ef4444'
              : inRange
                ? isBlack
                  ? '#0284c7'
                  : '#38bdf8'
                : isBlack
                  ? '#1e293b'
                  : '#cbd5e1';
            const textColor = isPass || inRange ? '#ffffff' : isBlack ? '#94a3b8' : '#0f172a';
            return (
              <div
                key={m}
                title={`${midiToNoteName(m)} (MIDI ${m})`}
                style={{
                  flex: 1,
                  height: isBlack ? 52 : 70,
                  background: bg,
                  color: textColor,
                  borderRadius: '0 0 4px 4px',
                  fontSize: '0.62rem',
                  display: 'flex',
                  alignItems: 'flex-end',
                  justifyContent: 'center',
                  paddingBottom: 3,
                  fontWeight: isPass || m === low || m === high ? 700 : 400,
                }}
              >
                {m === low || m === high || isPass || m % 12 === 0 ? midiToNoteName(m) : ''}
              </div>
            );
          })}
        </div>
      </div>
      <div className="row-inline" style={{ marginTop: 6, fontSize: '0.8rem', color: 'var(--text-muted)' }}>
        <span className="badge" style={{ color: '#38bdf8' }}>
          {t('pianoRangeBlue', { low: midiToNoteName(low), high: midiToNoteName(high) })}
        </span>
        <span className="badge badge-bad">
          {t('pianoRangeRed', { pass: midiToNoteName(pass) })}
        </span>
      </div>
    </div>
  );
};
