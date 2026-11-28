import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api';
import { VocalRecorder, type MicDevice } from '../audio/recorder';
import { midiToNoteName } from '../audio/yin';
import { LevelMeter } from '../components/LevelMeter';
import { LivePitchCanvas } from '../components/LivePitchCanvas';
import { useI18n, useT } from '../i18n';
import { practiceDict } from '../i18n/dict/practice';
import type { ExerciseInfo, ReferenceDetail, ReferenceSummary, UserProfile } from '../types';

export const Practice: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { lang } = useI18n();
  const t = useT(practiceDict);

  const [exercises, setExercises] = useState<ExerciseInfo[]>([]);
  const [references, setReferences] = useState<ReferenceSummary[]>([]);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [devices, setDevices] = useState<MicDevice[]>([]);
  const [selectedDevice, setSelectedDevice] = useState('');

  const [mode, setMode] = useState<'synth' | 'custom'>('synth');
  const [exerciseId, setExerciseId] = useState('five_tone');
  const [rootMidi, setRootMidi] = useState(55);
  const [vowel, setVowel] = useState('ng');
  const [style, setStyle] = useState('mix');
  const [tempo, setTempo] = useState(1.0);
  const [customRefId, setCustomRefId] = useState('');

  const [activeRef, setActiveRef] = useState<ReferenceDetail | null>(null);
  const [guideToggle, setGuideToggle] = useState(true);
  const [uploadName, setUploadName] = useState('');
  const [earphoneOk, setEarphoneOk] = useState(true);

  const recRef = useRef<VocalRecorder | null>(null);
  const guideSrcRef = useRef<AudioBufferSourceNode | null>(null);
  const [recState, setRecState] = useState<'idle' | 'countin' | 'recording' | 'uploading'>('idle');
  const [countBeat, setCountBeat] = useState(0);
  const [rmsDb, setRmsDb] = useState(-60);
  const [peakDb, setPeakDb] = useState(-60);
  const [livePoints, setLivePoints] = useState<{ t: number; hz: number | null }[]>([]);
  const [elapsed, setElapsed] = useState(0);
  const refStartInRecRef = useRef(0);
  const [err, setErr] = useState('');

  useEffect(() => {
    Promise.all([api.getExercises(), api.getReferences(), api.getProfile(), VocalRecorder.listDevices()])
      .then(([exs, refs, prof, devs]) => {
        setExercises(exs);
        setReferences(refs);
        setProfile(prof);
        setRootMidi(prof.root_midi);
        setDevices(devs);
        if (devs.length) setSelectedDevice(devs[0].deviceId);

        const qEx = searchParams.get('exercise');
        const qRef = searchParams.get('referenceId');
        if (qRef) {
          setMode('custom');
          setCustomRefId(qRef);
          void api.getReference(qRef).then(setActiveRef);
        } else if (qEx && exs.some((e) => e.id === qEx)) {
          setExerciseId(qEx);
          const found = exs.find((e) => e.id === qEx)!;
          setVowel(found.default_vowel);
          setStyle(found.default_style);
        }
      })
      .catch((e) => setErr(String(e)));

    return () => {
      try {
        guideSrcRef.current?.stop();
      } catch {
        // ignore
      }
      void recRef.current?.close();
    };
  }, [searchParams]);

  useEffect(() => {
    api.getExercises().then(setExercises).catch(() => {});
  }, [lang]);

  const handleGenerateOrLoadRef = async (): Promise<ReferenceDetail | null> => {
    setErr('');
    try {
      if (mode === 'custom') {
        if (!customRefId) {
          setErr(t('selectCustomErr'));
          return null;
        }
        const detail = await api.getReference(customRefId);
        setActiveRef(detail);
        return detail;
      }
      const detail = await api.generateReference({
        exercise: exerciseId,
        root_midi: rootMidi,
        vowel,
        style,
        tempo,
      });
      setActiveRef(detail);
      setReferences(await api.getReferences());
      return detail;
    } catch (e) {
      setErr(String(e));
      return null;
    }
  };

  useEffect(() => {
    if (exercises.length && mode === 'synth') {
      void handleGenerateOrLoadRef();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [exerciseId, rootMidi, vowel, style, tempo, mode]);

  const previewRefAudio = async () => {
    const ref = activeRef || (await handleGenerateOrLoadRef());
    if (!ref) return;
    const audio = new Audio(`/api/references/${ref.id}/audio`);
    void audio.play();
  };

  const handleUploadFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErr('');
    try {
      const ref = await api.uploadReference(file, uploadName || file.name);
      setReferences(await api.getReferences());
      setMode('custom');
      setCustomRefId(ref.id);
      setActiveRef(ref);
    } catch (ex) {
      setErr(String(ex));
    }
  };

  const startPracticeRecording = async () => {
    setErr('');
    const ref = activeRef || (await handleGenerateOrLoadRef());
    if (!ref) return;

    try {
      const rec = new VocalRecorder();
      recRef.current = rec;
      setLivePoints([]);
      setElapsed(0);
      const ctx = await rec.open(selectedDevice || undefined, {
        onLevel: (r, p) => {
          setRmsDb(r);
          setPeakDb(p);
        },
        onPitch: (hz, tSec) => {
          setElapsed(tSec);
          setLivePoints((prev) => [...prev.slice(-300), { t: tSec, hz }]);
        },
      });

      let guideBuf: AudioBuffer | null = null;
      if (guideToggle) {
        const resp = await fetch(`/api/references/${ref.id}/audio`);
        const arr = await resp.arrayBuffer();
        guideBuf = await ctx.decodeAudioData(arr);
      }

      setRecState('countin');
      const beatSec = 0.5;
      const t0 = ctx.currentTime + 0.08;
      for (let b = 0; b < 4; b++) {
        rec.scheduleClick(t0 + b * beatSec, b === 0);
      }

      for (let b = 1; b <= 4; b++) {
        setCountBeat(b);
        await new Promise((r) => setTimeout(r, beatSec * 1000));
      }
      setCountBeat(0);

      const recStartCtx = rec.startRecording();
      if (guideBuf) {
        const src = ctx.createBufferSource();
        src.buffer = guideBuf;
        src.connect(ctx.destination);
        const guideStartCtx = ctx.currentTime + 0.05;
        src.start(guideStartCtx);
        guideSrcRef.current = src;
        refStartInRecRef.current = Math.max(0, guideStartCtx - recStartCtx);
      } else {
        refStartInRecRef.current = 0;
      }
      setRecState('recording');
    } catch (ex) {
      setRecState('idle');
      setErr(t('recStartErr', { err: String(ex) }));
    }
  };

  const stopAndAnalyze = async () => {
    if (!recRef.current || !activeRef) return;
    try {
      guideSrcRef.current?.stop();
    } catch {
      // ignore
    }
    const { blob } = recRef.current.stopRecording();
    await recRef.current.close();
    setRecState('uploading');
    try {
      const analysis = await api.submitAttempt(
        blob,
        activeRef.id,
        guideToggle,
        refStartInRecRef.current,
      );
      navigate(`/result/${analysis.attempt_id}`);
    } catch (ex) {
      setErr(String(ex));
      setRecState('idle');
    }
  };

  return (
    <div>
      <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
        <h1 className="page-title" style={{ margin: 0 }}>{t('title')}</h1>
        <Link to="/analyze" className="btn btn-sm">
          {t('goAnalyzeBtn')}
        </Link>
      </div>
      <p className="page-sub">{t('sub')}</p>

      {err && <div className="banner banner-bad">{err}</div>}

      {!earphoneOk && (
        <div className="banner banner-warn">
          {t('earphoneWarn')}
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <div className="card-title">
            <span>{t('step1Title')}</span>
            <div className="row-inline">
              <button
                className={`btn btn-sm ${mode === 'synth' ? 'btn-primary' : ''}`}
                onClick={() => setMode('synth')}
              >
                {t('modeSynth')}
              </button>
              <button
                className={`btn btn-sm ${mode === 'custom' ? 'btn-primary' : ''}`}
                onClick={() => setMode('custom')}
              >
                {t('modeCustom')}
              </button>
            </div>
          </div>

          {mode === 'synth' ? (
            <>
              <div className="form-row">
                <label className="form-label">{t('exerciseLabel')}</label>
                <select
                  className="select"
                  value={exerciseId}
                  onChange={(e) => {
                    const id = e.target.value;
                    setExerciseId(id);
                    const ex = exercises.find((x) => x.id === id);
                    if (ex) {
                      setVowel(ex.default_vowel);
                      setStyle(ex.default_style);
                    }
                  }}
                >
                  {exercises.map((ex) => (
                    <option key={ex.id} value={ex.id}>{ex.name}</option>
                  ))}
                </select>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  {exercises.find((e) => e.id === exerciseId)?.description}
                </div>
              </div>

              <div className="grid-3">
                <div className="form-row">
                  <label className="form-label">
                    {t('keyLabel')} ({midiToNoteName(rootMidi)}{profile ? ` / ${t('myBase')} ${midiToNoteName(profile.root_midi)}` : ''})
                  </label>
                  <input
                    type="range"
                    min={40}
                    max={72}
                    value={rootMidi}
                    onChange={(e) => setRootMidi(Number(e.target.value))}
                  />
                </div>
                <div className="form-row">
                  <label className="form-label">{t('vowelLabel')}</label>
                  <select className="select" value={vowel} onChange={(e) => setVowel(e.target.value)}>
                    <option value="ng">{t('vNg')}</option>
                    <option value="nay">{t('vNay')}</option>
                    <option value="mum">{t('vMum')}</option>
                    <option value="u">{t('vU')}</option>
                    <option value="a">{t('vA')}</option>
                    <option value="e">{t('vE')}</option>
                    <option value="i">{t('vI')}</option>
                  </select>
                </div>
                <div className="form-row">
                  <label className="form-label">{t('styleLabel')}</label>
                  <select className="select" value={style} onChange={(e) => setStyle(e.target.value)}>
                    <option value="mix">{t('stMix')}</option>
                    <option value="chest">{t('stChest')}</option>
                    <option value="head">{t('stHead')}</option>
                    <option value="belt">{t('stBelt')}</option>
                  </select>
                </div>
              </div>
              <div className="form-row">
                <label className="form-label">{t('tempoLabel', { val: tempo.toFixed(2) })}</label>
                <input
                  type="range"
                  min={0.7}
                  max={1.3}
                  step={0.05}
                  value={tempo}
                  onChange={(e) => setTempo(Number(e.target.value))}
                />
              </div>
            </>
          ) : (
            <>
              <div className="form-row">
                <label className="form-label">{t('customSelectLabel')}</label>
                <select
                  className="select"
                  value={customRefId}
                  onChange={async (e) => {
                    const id = e.target.value;
                    setCustomRefId(id);
                    if (id) setActiveRef(await api.getReference(id));
                  }}
                >
                  <option value="">{t('customPlaceholder')}</option>
                  {references.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} ({r.duration.toFixed(1)}s)
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-row">
                <label className="form-label">{t('uploadLabel')}</label>
                <input
                  className="input"
                  placeholder={t('uploadNamePlaceholder')}
                  value={uploadName}
                  onChange={(e) => setUploadName(e.target.value)}
                  style={{ marginBottom: 6 }}
                />
                <input type="file" accept="audio/*" onChange={handleUploadFile} />
              </div>
            </>
          )}

          <div className="row-inline" style={{ marginTop: 8 }}>
            <button className="btn" onClick={previewRefAudio} disabled={!activeRef}>
              {t('previewBtn')}
            </button>
            {activeRef && (
              <span className="badge">
                {t('refMeta', { dur: activeRef.data.duration.toFixed(1), count: activeRef.data.notes.length })}
              </span>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-title">{t('step2Title')}</div>
          <div className="form-row">
            <label className="form-label">{t('micSelectLabel')}</label>
            <select className="select" value={selectedDevice} onChange={(e) => setSelectedDevice(e.target.value)}>
              {devices.length === 0 && <option value="">{t('defaultMic')}</option>}
              {devices.map((d) => (
                <option key={d.deviceId} value={d.deviceId}>{d.label}</option>
              ))}
            </select>
          </div>

          <label className="row-inline" style={{ marginBottom: 8, cursor: 'pointer' }}>
            <input type="checkbox" checked={guideToggle} onChange={(e) => setGuideToggle(e.target.checked)} />
            <span>{t('playGuideToggle')}</span>
          </label>

          <label className="row-inline" style={{ marginBottom: 12, cursor: 'pointer' }}>
            <input type="checkbox" checked={earphoneOk} onChange={(e) => setEarphoneOk(e.target.checked)} />
            <span>{t('earphoneCheck')}</span>
          </label>

          <div style={{ marginBottom: 12 }}>
            <LevelMeter rmsDb={rmsDb} peakDb={peakDb} />
          </div>

          <div className="row-inline">
            {recState === 'idle' && (
              <button className="btn btn-primary" disabled={!activeRef || !earphoneOk} onClick={startPracticeRecording}>
                {t('startRecBtn')}
              </button>
            )}
            {recState === 'countin' && (
              <span className="badge badge-warn" style={{ fontSize: '1rem', padding: '0.5rem 1rem' }}>
                {t('countinLabel', { beat: countBeat })}
              </span>
            )}
            {recState === 'recording' && (
              <button className="btn btn-danger" onClick={stopAndAnalyze}>
                {t('stopRecBtn', { sec: elapsed.toFixed(1) })}
              </button>
            )}
            {recState === 'uploading' && (
              <span className="badge badge-ok" style={{ fontSize: '0.95rem', padding: '0.5rem 1rem' }}>
                {t('uploadingLabel')}
              </span>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-title">
          <span>{t('liveTitle')}</span>
        </div>
        <LivePitchCanvas
          refNotes={activeRef?.data.notes || []}
          duration={activeRef?.data.duration || 5}
          points={livePoints}
          currentTime={elapsed}
        />
      </div>
    </div>
  );
};
