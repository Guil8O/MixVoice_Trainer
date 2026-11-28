import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { VocalRecorder } from '../audio/recorder';
import { LevelMeter } from '../components/LevelMeter';
import { PianoRange } from '../components/PianoRange';
import { useI18n, useT } from '../i18n';
import { rangeTestDict } from '../i18n/dict/rangeTest';
import type { UserProfile } from '../types';
import { voiceTypeLabel } from '../utils/labels';

export const RangeTest: React.FC = () => {
  const { lang } = useI18n();
  const t = useT(rangeTestDict);
  const recRef = useRef<VocalRecorder | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [micReady, setMicReady] = useState(false);
  const [recording, setRecording] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [rmsDb, setRmsDb] = useState(-60);
  const [peakDb, setPeakDb] = useState(-60);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  useEffect(() => {
    api.getProfile().then(setProfile).catch(() => {});
    return () => {
      void recRef.current?.close();
    };
  }, []);

  const start = async () => {
    setErr('');
    setMsg('');
    try {
      const rec = new VocalRecorder();
      recRef.current = rec;
      await rec.open(undefined, {
        onLevel: (r, p) => {
          setRmsDb(r);
          setPeakDb(p);
        },
      });
      setMicReady(true);
      rec.startRecording();
      setRecording(true);
    } catch (e) {
      setErr(String(e));
    }
  };

  const stopAndAnalyze = async () => {
    if (!recRef.current) return;
    setRecording(false);
    setAnalyzing(true);
    const { blob } = recRef.current.stopRecording();
    await recRef.current.close();
    setMicReady(false);
    try {
      const res = await api.rangeTest(blob);
      setProfile(res.profile);
      setMsg(res.message);
    } catch (e) {
      setErr(String(e));
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div>
      <h1 className="page-title">{t('title')}</h1>
      <p className="page-sub">{t('sub')}</p>

      {err && <div className="banner banner-bad">{err}</div>}
      {msg && <div className="banner banner-ok">{msg}</div>}

      <div className="card">
        <div className="card-title">{t('cardTitle')}</div>
        <div style={{ marginBottom: 12 }}>
          <LevelMeter rmsDb={rmsDb} peakDb={peakDb} />
        </div>
        <div className="row-inline">
          {!recording ? (
            <button className="btn btn-primary" disabled={analyzing} onClick={start}>
              {analyzing ? t('analyzing') : t('startBtn')}
            </button>
          ) : (
            <button className="btn btn-danger" onClick={stopAndAnalyze}>
              {t('stopBtn')}
            </button>
          )}
          {micReady && recording && <span className="badge badge-warn">{t('recordingHint')}</span>}
        </div>
      </div>

      {profile && (
        <div className="card">
          <div className="card-title">
            <span>{t('resultTitle', { voiceType: voiceTypeLabel(profile.voice_type, lang) })}</span>
            <Link to="/practice" className="btn btn-primary btn-sm">{t('practiceBtn')}</Link>
          </div>
          <PianoRange
            lowestMidi={profile.lowest_midi}
            highestMidi={profile.highest_midi}
            passaggioMidi={profile.passaggio_midi}
          />
        </div>
      )}
    </div>
  );
};
