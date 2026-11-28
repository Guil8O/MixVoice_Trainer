import React, { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { VocalRecorder, type MicDevice } from '../audio/recorder';
import { EqCurve } from '../components/EqCurve';
import { LevelMeter } from '../components/LevelMeter';
import { useExpertMode } from '../context/ExpertModeContext';
import { useI18n, useT } from '../i18n';
import { calibrationDict } from '../i18n/dict/calibration';
import type { MicProfile } from '../types';
import { describeRt60, describeSnr } from '../utils/labels';

export const Calibration: React.FC = () => {
  const { expertMode } = useExpertMode();
  const { lang } = useI18n();
  const t = useT(calibrationDict);
  const recRef = useRef<VocalRecorder | null>(null);
  const [devices, setDevices] = useState<MicDevice[]>([]);
  const [selectedDevice, setSelectedDevice] = useState('');
  const [earphoneChecked, setEarphoneChecked] = useState(false);
  const [micOpen, setMicOpen] = useState(false);
  const [rmsDb, setRmsDb] = useState(-60);
  const [peakDb, setPeakDb] = useState(-60);
  const [step, setStep] = useState(1);
  const [busy, setBusy] = useState('');
  const [countdown, setCountdown] = useState(0);
  const [noiseResult, setNoiseResult] = useState<{ noise_floor_db: number; noise_profile: { freqs: number[]; mag: number[] } } | null>(null);
  const [resultProfile, setResultProfile] = useState<MicProfile | null>(null);
  const [savedProfiles, setSavedProfiles] = useState<MicProfile[]>([]);
  const [profileName, setProfileName] = useState(() => t('defaultProfileName'));
  const [err, setErr] = useState('');

  useEffect(() => {
    VocalRecorder.listDevices().then((list) => {
      setDevices(list);
      if (list.length) setSelectedDevice(list[0].deviceId);
    });
    api.listMicProfiles().then(setSavedProfiles).catch(() => {});
    return () => {
      void recRef.current?.close();
    };
  }, []);

  const openMic = async () => {
    setErr('');
    try {
      const rec = new VocalRecorder();
      recRef.current = rec;
      await rec.open(selectedDevice || undefined, {
        onLevel: (r, p) => {
          setRmsDb(r);
          setPeakDb(p);
        },
      });
      setMicOpen(true);
      setStep(2);
    } catch (e) {
      setErr(t('openMicErr', { err: String(e) }));
    }
  };

  const measureNoise = async () => {
    if (!recRef.current) return;
    setErr('');
    setBusy('noise');
    recRef.current.startRecording();
    for (let s = 3; s >= 1; s--) {
      setCountdown(s);
      await new Promise((r) => setTimeout(r, 1000));
    }
    setCountdown(0);
    const { blob } = recRef.current.stopRecording();
    try {
      const res = await api.measureNoise(blob);
      setNoiseResult(res);
      setStep(4);
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy('');
    }
  };

  const startSpeech = () => {
    if (!recRef.current) return;
    setErr('');
    setBusy('speech');
    recRef.current.startRecording();
  };

  const stopSpeech = async () => {
    if (!recRef.current) return;
    setBusy('analyzing');
    const { blob } = recRef.current.stopRecording();
    const devLabel = devices.find((d) => d.deviceId === selectedDevice)?.label || '';
    try {
      const prof = await api.calibrateSpeech(blob, profileName, devLabel, noiseResult);
      setResultProfile(prof);
      setStep(5);
      const all = await api.listMicProfiles();
      setSavedProfiles(all);
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy('');
    }
  };

  const resetWizard = () => {
    setStep(micOpen ? 2 : 1);
    setResultProfile(null);
    setNoiseResult(null);
    setErr('');
  };

  const wizardSteps = [
    t('step1Short'),
    t('step2Short'),
    t('step3Short'),
    t('step4Short'),
    t('step5Short'),
  ];

  return (
    <div>
      <h1 className="page-title">{t('title')}</h1>
      <p className="page-sub">{t('sub')}</p>

      <div className="wizard-steps">
        {wizardSteps.map((label, idx) => (
          <span key={idx} className={`wizard-step ${step === idx + 1 ? 'active' : step > idx + 1 ? 'done' : ''}`}>
            {label}
          </span>
        ))}
      </div>

      {err && <div className="banner banner-bad">{err}</div>}

      <div className="card">
        <div className="card-title">{t('s1Title')}</div>
        <div className="grid-2">
          <div className="form-row">
            <label className="form-label">{t('s1MicLabel')}</label>
            <select
              className="select"
              value={selectedDevice}
              onChange={(e) => setSelectedDevice(e.target.value)}
            >
              {devices.length === 0 && <option value="">{t('defaultMic')}</option>}
              {devices.map((d) => (
                <option key={d.deviceId} value={d.deviceId}>{d.label}</option>
              ))}
            </select>
          </div>
          <div className="form-row">
            <label className="form-label">{t('s1NameLabel')}</label>
            <input
              className="input"
              value={profileName}
              onChange={(e) => setProfileName(e.target.value)}
              placeholder={t('s1NamePlaceholder')}
            />
          </div>
        </div>

        <label className="row-inline" style={{ marginBottom: 12, cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={earphoneChecked}
            onChange={(e) => setEarphoneChecked(e.target.checked)}
          />
          <span>{t('s1Earphone')}</span>
        </label>

        <button className="btn btn-primary" disabled={!earphoneChecked} onClick={openMic}>
          {micOpen ? t('s1Reconnect') : t('s1Connect')}
        </button>
      </div>

      {micOpen && (
        <div className="card">
          <div className="card-title">{t('s2Title')}</div>
          <p style={{ fontSize: '0.88rem', color: 'var(--text-muted)', marginTop: 0 }}>
            {t('s2Desc')}
          </p>
          <LevelMeter rmsDb={rmsDb} peakDb={peakDb} />
          {step === 2 && (
            <div style={{ marginTop: 12 }}>
              <button className="btn btn-primary" onClick={() => setStep(3)}>
                {t('s2Next')}
              </button>
            </div>
          )}
        </div>
      )}

      {micOpen && step >= 3 && (
        <div className="card">
          <div className="card-title">{t('s3Title')}</div>
          <p style={{ fontSize: '0.88rem', color: 'var(--text-muted)', marginTop: 0 }}>
            {t('s3Desc')}
          </p>
          <div className="row-inline">
            <button className="btn btn-primary" disabled={busy !== ''} onClick={measureNoise}>
              {busy === 'noise' ? t('s3Measuring', { sec: countdown }) : t('s3Start')}
            </button>
            {noiseResult && (
              <span className="badge badge-ok">
                {t('s3Done')} {expertMode ? `(${noiseResult.noise_floor_db} dBFS)` : ''}
              </span>
            )}
          </div>
        </div>
      )}

      {micOpen && step >= 4 && (
        <div className="card">
          <div className="card-title">{t('s4Title')}</div>
          <p style={{ fontSize: '0.88rem', color: 'var(--text-muted)', marginTop: 0 }}>
            {t('s4DescBefore')}<b>{t('s4Phrase')}</b>{t('s4DescAfter')}
          </p>
          <div className="row-inline">
            {busy !== 'speech' ? (
              <button className="btn btn-primary" disabled={busy !== ''} onClick={startSpeech}>
                {busy === 'analyzing' ? t('s4Analyzing') : t('s4Start')}
              </button>
            ) : (
              <button className="btn btn-danger" onClick={stopSpeech}>
                {t('s4Stop')}
              </button>
            )}
          </div>
        </div>
      )}

      {resultProfile && (
        <div className="card">
          <div className="card-title">
            <span>{t('s5Title', { name: resultProfile.name })}</span>
            <button className="btn btn-sm" onClick={resetWizard}>{t('recalibrate')}</button>
          </div>

          <div className="grid-3" style={{ marginBottom: 12 }}>
            <div>
              <div className="metric-label">{t('clarityLabel')}</div>
              <div style={{ fontSize: '1.15rem', fontWeight: 700, marginTop: 4, color: resultProfile.snr_db >= 20 ? 'var(--ok)' : 'var(--bad)' }}>
                {describeSnr(resultProfile.snr_db, lang)}
              </div>
              {expertMode && <div className="metric-label">SNR {resultProfile.snr_db} dB</div>}
            </div>
            <div>
              <div className="metric-label">{t('reverbLabel')}</div>
              <div style={{ fontSize: '1.15rem', fontWeight: 700, marginTop: 4, color: resultProfile.rt60_sec <= 0.6 ? 'var(--ok)' : 'var(--warn)' }}>
                {describeRt60(resultProfile.rt60_sec, lang)}
              </div>
              {expertMode && <div className="metric-label">RT60 {resultProfile.rt60_sec} s</div>}
            </div>
            <div>
              <div className="metric-label">{t('baselineLabel')}</div>
              <div style={{ fontSize: '1.15rem', fontWeight: 700, marginTop: 4 }}>{t('savedDone')}</div>
              {expertMode && <div className="metric-label">Baseline {resultProfile.baseline_lufs} LUFS</div>}
            </div>
          </div>

          {resultProfile.warnings.length > 0 && (
            <div className="banner banner-warn">
              <div>
                <b>{t('warningsPrefix')}</b> {resultProfile.warnings.join(' · ')}
              </div>
            </div>
          )}

          <div style={{ marginBottom: 12 }}>
            <div className="form-label" style={{ marginBottom: 4 }}>{t('adviceLabel')}</div>
            {resultProfile.advice.map((adv, i) => (
              <div key={i} className="banner banner-ok" style={{ marginBottom: 6 }}>
                {adv}
              </div>
            ))}
          </div>

          <div className="form-label">{t('eqLabel')}</div>
          <EqCurve eqCurve={resultProfile.eq_curve} />
        </div>
      )}

      {savedProfiles.length > 0 && (
        <div className="card">
          <div className="card-title">{t('savedListTitle')}</div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t('colName')}</th>
                  <th>{t('colNoise')}</th>
                  <th>{t('colReverb')}</th>
                  <th>{t('colStatus')}</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {savedProfiles.map((p) => (
                  <tr key={p.id}>
                    <td>{p.name}</td>
                    <td>{describeSnr(p.snr_db, lang)}{expertMode ? ` (${p.snr_db}dB)` : ''}</td>
                    <td>{describeRt60(p.rt60_sec, lang)}{expertMode ? ` (${p.rt60_sec}s)` : ''}</td>
                    <td>
                      {p.active ? <span className="badge badge-ok">{t('statusActive')}</span> : <span className="badge">{t('statusIdle')}</span>}
                    </td>
                    <td>
                      {!p.active && (
                        <button
                          className="btn btn-sm"
                          onClick={async () => {
                            await api.activateMicProfile(p.id);
                            setSavedProfiles(await api.listMicProfiles());
                          }}
                        >
                          {t('useProfileBtn')}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
