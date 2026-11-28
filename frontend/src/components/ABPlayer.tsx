import React, { useEffect, useRef, useState } from 'react';
import { ABPlayer, type ABMode, type ABStatus } from '../audio/abPlayer';
import { useT } from '../i18n';
import { abPlayerDict } from '../i18n/dict/abPlayer';

interface Props {
  referenceId: string;
  attemptId: string;
  windowRange: {
    refStart: number;
    refEnd: number;
    userStart: number;
    userEnd: number;
  };
}

export const ABPlayerPanel: React.FC<Props> = ({ referenceId, attemptId, windowRange }) => {
  const t = useT(abPlayerDict);
  const playerRef = useRef<ABPlayer | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [mode, setMode] = useState<ABMode>('ab');
  const [loops, setLoops] = useState(2);
  const [status, setStatus] = useState<ABStatus>({ playing: false, activeTrack: null, loopIndex: 0 });
  const [err, setErr] = useState('');

  useEffect(() => {
    const p = new ABPlayer();
    playerRef.current = p;
    setLoaded(false);
    p.load(`/api/references/${referenceId}/audio`, `/api/attempts/${attemptId}/audio`)
      .then(() => setLoaded(true))
      .catch(() => setErr(t('loadErr')));
    return () => {
      p.dispose();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [referenceId, attemptId]);

  const handlePlay = () => {
    if (!playerRef.current || !loaded) return;
    playerRef.current.play(
      {
        mode,
        refStart: windowRange.refStart,
        refEnd: windowRange.refEnd,
        userStart: windowRange.userStart,
        userEnd: windowRange.userEnd,
        loops,
      },
      setStatus,
    );
  };

  return (
    <div className="card">
      <div className="card-title">
        <span>{t('title')}</span>
        <span className="badge">
          {t('windowBadge', {
            start: windowRange.userStart.toFixed(2),
            end: windowRange.userEnd.toFixed(2),
          })}
        </span>
      </div>
      {err && <div className="banner banner-bad">{err}</div>}
      <div className="row-inline">
        <select
          className="select"
          style={{ width: 'auto', minWidth: 140, flex: '1 1 160px' }}
          value={mode}
          onChange={(e) => setMode(e.target.value as ABMode)}
        >
          <option value="ab">{t('modeAB')}</option>
          <option value="ref">{t('modeRef')}</option>
          <option value="user">{t('modeUser')}</option>
        </select>

        <select
          className="select"
          style={{ width: 'auto', minWidth: 96, flex: '0 1 110px' }}
          value={loops}
          onChange={(e) => setLoops(Number(e.target.value))}
        >
          <option value={1}>{t('loopN', { n: 1 })}</option>
          <option value={2}>{t('loopN', { n: 2 })}</option>
          <option value={3}>{t('loopN', { n: 3 })}</option>
          <option value={5}>{t('loopN', { n: 5 })}</option>
        </select>

        {!status.playing ? (
          <button className="btn btn-primary" disabled={!loaded} onClick={handlePlay}>
            {loaded ? t('playBtn') : t('loadingBtn')}
          </button>
        ) : (
          <button
            className="btn btn-danger"
            onClick={() => {
              playerRef.current?.stop();
              setStatus({ playing: false, activeTrack: null, loopIndex: 0 });
            }}
          >
            {t('stopBtn')}
          </button>
        )}

        {status.playing && (
          <span className={`badge ${status.activeTrack === 'ref' ? 'badge-ok' : 'badge-warn'}`}>
            {t('playingStatus', {
              idx: status.loopIndex,
              track: status.activeTrack === 'ref' ? t('trackRef') : t('trackUser'),
            })}
          </span>
        )}
      </div>
    </div>
  );
};
