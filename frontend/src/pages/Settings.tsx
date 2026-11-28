import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { midiToNoteName } from '../audio/yin';
import { type Lang, useI18n, useT } from '../i18n';
import { settingsDict } from '../i18n/dict/settings';
import type { CoachConfigResponse, HealthResponse, MicProfile } from '../types';
import { voiceTypeLabel } from '../utils/labels';

export const Settings: React.FC = () => {
  const { lang, setLang } = useI18n();
  const t = useT(settingsDict);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [coachCfg, setCoachCfg] = useState<CoachConfigResponse | null>(null);
  const [coachMode, setCoachMode] = useState<'local_engine' | 'ollama' | 'gemini'>('local_engine');
  const [ollamaModel, setOllamaModel] = useState('');
  const [micProfiles, setMicProfiles] = useState<MicProfile[]>([]);
  const [voiceType, setVoiceType] = useState('tenor');
  const [rootMidi, setRootMidi] = useState(55);
  const [passaggioMidi, setPassaggioMidi] = useState(64);
  const [savedMsg, setSavedMsg] = useState('');
  const [err, setErr] = useState('');

  const load = () => {
    api.health().then((h) => {
      setHealth(h);
      setVoiceType(h.profile.voice_type);
      setRootMidi(h.profile.root_midi);
      setPassaggioMidi(h.profile.passaggio_midi);
    });
    api.getCoachConfig().then((c) => {
      setCoachCfg(c);
      setCoachMode(c.coach_mode);
      setOllamaModel(c.ollama_model || c.ollama.models[0] || '');
    });
    api.listMicProfiles().then(setMicProfiles);
  };

  useEffect(() => {
    load();
  }, []);

  const saveCoachMode = async () => {
    setErr('');
    try {
      const updated = await api.updateCoachConfig({
        coach_mode: coachMode,
        ollama_model: ollamaModel,
      });
      setCoachCfg(updated);
      setSavedMsg(t('coachSaved'));
      load();
    } catch (e) {
      setErr(String(e));
    }
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.updateProfile({
      voice_type: voiceType,
      root_midi: rootMidi,
      passaggio_midi: passaggioMidi,
    });
    setSavedMsg(t('profileSaved'));
    load();
  };

  const activeCoachLabel =
    coachCfg?.coach_mode === 'ollama'
      ? t('modeOllamaShort')
      : coachCfg?.coach_mode === 'gemini'
        ? t('modeGeminiShort')
        : t('modeLocalShort');

  return (
    <div>
      <h1 className="page-title">{t('title')}</h1>
      <p className="page-sub">{t('sub')}</p>

      {err && <div className="banner banner-bad">{err}</div>}
      {savedMsg && <div className="banner banner-ok">{savedMsg}</div>}

      <div className="card">
        <div className="card-title">{t('langCardTitle')}</div>
        <div className="form-row" style={{ maxWidth: 320, marginBottom: 0 }}>
          <label className="form-label">{t('langLabel')}</label>
          <select
            className="select"
            value={lang}
            onChange={(e) => setLang(e.target.value as Lang)}
          >
            <option value="ko">{t('langKo')}</option>
            <option value="en">{t('langEn')}</option>
          </select>
        </div>
      </div>

      <div className="card">
        <div className="card-title">
          <span>{t('coachCardTitle')}</span>
          <span className="badge badge-ok">
            {t('coachCurrent')}: {activeCoachLabel}
          </span>
        </div>

        <div className="grid-3" style={{ marginBottom: 12 }}>
          <label className="card" style={{ marginBottom: 0, cursor: 'pointer', borderColor: coachMode === 'local_engine' ? 'var(--primary)' : 'var(--border)' }}>
            <div className="row-inline" style={{ marginBottom: 6 }}>
              <input type="radio" name="cm" checked={coachMode === 'local_engine'} onChange={() => setCoachMode('local_engine')} />
              <b>{t('opt1Title')}</b>
            </div>
            <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
              {t('opt1Desc')}
            </div>
          </label>

          <label className="card" style={{ marginBottom: 0, cursor: 'pointer', borderColor: coachMode === 'ollama' ? 'var(--primary)' : 'var(--border)' }}>
            <div className="row-inline" style={{ marginBottom: 6 }}>
              <input type="radio" name="cm" checked={coachMode === 'ollama'} onChange={() => setCoachMode('ollama')} />
              <b>{t('opt2Title')}</b>
            </div>
            <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
              {t('opt2DescBase')}{' '}
              {coachCfg?.ollama.available
                ? t('opt2Avail', { count: coachCfg.ollama.models.length })
                : t('opt2Unavail')}
            </div>
          </label>

          <label className="card" style={{ marginBottom: 0, cursor: 'pointer', borderColor: coachMode === 'gemini' ? 'var(--primary)' : 'var(--border)' }}>
            <div className="row-inline" style={{ marginBottom: 6 }}>
              <input type="radio" name="cm" checked={coachMode === 'gemini'} onChange={() => setCoachMode('gemini')} />
              <b>{t('opt3Title')}</b>
            </div>
            <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
              {t('opt3DescBase')}{' '}
              {health?.llm_enabled ? t('opt3Avail') : t('opt3Unavail')}
            </div>
          </label>
        </div>

        {coachMode === 'ollama' && (
          <div style={{ padding: '0.75rem', background: '#080c12', borderRadius: 8, marginBottom: 12 }}>
            <div className="form-row">
              <label className="form-label">{t('ollamaModelLabel')}</label>
              {coachCfg?.ollama.models.length ? (
                <select className="select" value={ollamaModel} onChange={(e) => setOllamaModel(e.target.value)}>
                  {coachCfg.ollama.models.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              ) : (
                <input
                  className="input"
                  value={ollamaModel}
                  onChange={(e) => setOllamaModel(e.target.value)}
                  placeholder={t('ollamaModelPlaceholder')}
                />
              )}
            </div>
            <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              {t('ollamaTip1')}<code>ollama serve</code>{t('ollamaTip2')}<code>ollama pull qwen2.5:7b</code>{t('ollamaTip3')}<code>gemma3:4b</code>{t('ollamaTip4')}
            </div>
          </div>
        )}

        <button className="btn btn-primary" onClick={saveCoachMode}>
          {t('saveCoachBtn')}
        </button>
      </div>

      <div className="card">
        <div className="card-title">{t('rangeCardTitle')}</div>
        <form onSubmit={saveProfile} className="grid-3">
          <div className="form-row">
            <label className="form-label">{t('voiceTypeLabel')}</label>
            <select className="select" value={voiceType} onChange={(e) => setVoiceType(e.target.value)}>
              {(['bass', 'baritone', 'tenor', 'alto', 'mezzo_soprano', 'soprano'] as const).map((vt) => (
                <option key={vt} value={vt}>{voiceTypeLabel(vt, lang)}</option>
              ))}
            </select>
          </div>
          <div className="form-row">
            <label className="form-label">{t('rootKeyLabel', { note: midiToNoteName(rootMidi) })}</label>
            <input
              type="number"
              className="input"
              min={36}
              max={76}
              value={rootMidi}
              onChange={(e) => setRootMidi(Number(e.target.value))}
            />
          </div>
          <div className="form-row">
            <label className="form-label">{t('passaggioLabel', { note: midiToNoteName(passaggioMidi) })}</label>
            <input
              type="number"
              className="input"
              min={48}
              max={78}
              value={passaggioMidi}
              onChange={(e) => setPassaggioMidi(Number(e.target.value))}
            />
          </div>
          <div>
            <button type="submit" className="btn btn-primary">{t('saveRangeBtn')}</button>
          </div>
        </form>
      </div>

      <div className="card">
        <div className="card-title">{t('micCardTitle')}</div>
        {micProfiles.length === 0 ? (
          <div style={{ color: 'var(--text-muted)' }}>{t('noMics')}</div>
        ) : (
          <div className="row-inline">
            {micProfiles.map((mp) => (
              <button
                key={mp.id}
                className={`btn ${mp.active ? 'btn-ok' : ''}`}
                onClick={async () => {
                  await api.activateMicProfile(mp.id);
                  load();
                }}
              >
                {mp.name} {mp.active ? t('micActiveTag') : ''}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
