import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { VocalRecorder } from '../audio/recorder';
import { LevelMeter } from '../components/LevelMeter';
import { SoloTimelineCanvas } from '../components/SoloTimelineCanvas';
import { Spectrogram } from '../components/Spectrogram';
import { useI18n, useT } from '../i18n';
import { songAnalyzerDict } from '../i18n/dict/songAnalyzer';
import type { SoloAnalysis, SoloListItem } from '../types';
import { REGISTER_COLOR, registerLabel, registerShort, VOWEL_COLOR, vowelLabel } from '../utils/labels';

export const SongAnalyzer: React.FC = () => {
  const navigate = useNavigate();
  const { lang } = useI18n();
  const t = useT(songAnalyzerDict);
  const [tab, setTab] = useState<'file' | 'mic'>('file');

  // File upload state
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [songName, setSongName] = useState('');
  const [startSec, setStartSec] = useState(0);
  const [endSec, setEndSec] = useState(20);
  const [separateVocals, setSeparateVocals] = useState(true);

  // Mic free singing state
  const recRef = useRef<VocalRecorder | null>(null);
  const [recording, setRecording] = useState(false);
  const [rmsDb, setRmsDb] = useState(-60);
  const [peakDb, setPeakDb] = useState(-60);
  const [freeName, setFreeName] = useState(() => t('defaultFreeName'));

  // Analysis & history
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<SoloAnalysis | null>(null);
  const [history, setHistory] = useState<SoloListItem[]>([]);
  const [selectedWindow, setSelectedWindow] = useState<{ start: number; end: number } | null>(null);
  const [err, setErr] = useState('');

  // Segment playback via WebAudio/HTMLAudio
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const stopTimerRef = useRef<number | null>(null);

  const loadList = () => {
    api.listSoloAnalyses().then((items) => {
      setHistory(items);
      if (!analysis && items.length > 0) {
        void api.getSoloAnalysis(items[0].id).then(setAnalysis).catch(() => {});
      }
    }).catch(() => {});
  };

  useEffect(() => {
    loadList();
    return () => {
      if (stopTimerRef.current) window.clearTimeout(stopTimerRef.current);
      void recRef.current?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setFile(f);
    if (!songName) setSongName(f.name.replace(/\.[^.]+$/, ''));
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(f));
  };

  const runFileAnalysis = async () => {
    if (!file) {
      setErr(t('selectFileErr'));
      return;
    }
    setErr('');
    setAnalyzing(true);
    try {
      const res = await api.analyzeSolo({
        file,
        filename: file.name,
        name: songName.trim() || file.name,
        separateVocals,
        startSec,
        endSec,
        source: 'song',
      });
      setAnalysis(res);
      setSelectedWindow(null);
      loadList();
    } catch (ex) {
      setErr(String(ex));
    } finally {
      setAnalyzing(false);
    }
  };

  const startFreeMic = async () => {
    setErr('');
    try {
      const rec = new VocalRecorder();
      recRef.current = rec;
      await rec.open(undefined, {
        onLevel: (r, p) => {
          setRmsDb(r);
          setPeakDb(p);
        },
      });
      rec.startRecording();
      setRecording(true);
    } catch (ex) {
      setErr(t('micOpenErr', { err: String(ex) }));
    }
  };

  const stopFreeMicAndAnalyze = async () => {
    if (!recRef.current) return;
    setRecording(false);
    setAnalyzing(true);
    const { blob } = recRef.current.stopRecording();
    await recRef.current.close();
    try {
      const res = await api.analyzeSolo({
        file: blob,
        filename: 'free_sing.wav',
        name: freeName.trim() || t('defaultFreeFallback'),
        separateVocals: false,
        source: 'free_mic',
      });
      setAnalysis(res);
      setSelectedWindow(null);
      loadList();
    } catch (ex) {
      setErr(String(ex));
    } finally {
      setAnalyzing(false);
    }
  };

  const playSnippet = (start: number, end: number) => {
    if (!analysis) return;
    setSelectedWindow({ start, end });
    if (stopTimerRef.current) window.clearTimeout(stopTimerRef.current);
    const el = audioRef.current;
    if (!el) return;
    el.currentTime = Math.max(0, start);
    void el.play();
    const durMs = Math.max(300, (end - start) * 1000);
    stopTimerRef.current = window.setTimeout(() => {
      el.pause();
    }, durMs);
  };

  const handlePracticeFromSolo = async () => {
    if (!analysis) return;
    try {
      const ref = await api.soloToReference(
        analysis.solo_id,
        t('practiceNamePrefix', { name: analysis.name }),
      );
      navigate(`/practice?referenceId=${encodeURIComponent(ref.id)}`);
    } catch (ex) {
      setErr(String(ex));
    }
  };

  return (
    <div>
      <h1 className="page-title">{t('title')}</h1>
      <p className="page-sub">
        {t('subPrefix')}<b>{t('subBold1')}</b>{t('subMid')}<b>{t('subBold2')}</b>{t('subSuffix')}
      </p>

      {err && <div className="banner banner-bad">{err}</div>}

      <div className="card">
        <div className="row-inline" style={{ marginBottom: '0.85rem' }}>
          <button
            className={`btn ${tab === 'file' ? 'btn-primary' : ''}`}
            onClick={() => setTab('file')}
          >
            {t('tabFile')}
          </button>
          <button
            className={`btn ${tab === 'mic' ? 'btn-primary' : ''}`}
            onClick={() => setTab('mic')}
          >
            {t('tabMic')}
          </button>
        </div>

        {tab === 'file' ? (
          <div>
            <div className="grid-2">
              <div className="form-row">
                <label className="form-label">{t('fileLabel')}</label>
                <input type="file" accept="audio/*" onChange={handleFileChange} />
                {previewUrl && (
                  <audio controls src={previewUrl} style={{ width: '100%', marginTop: 8 }} />
                )}
              </div>
              <div>
                <div className="form-row">
                  <label className="form-label">{t('nameLabel')}</label>
                  <input
                    className="input"
                    value={songName}
                    onChange={(e) => setSongName(e.target.value)}
                    placeholder={t('namePlaceholder')}
                  />
                </div>
                <div className="grid-2">
                  <div className="form-row">
                    <label className="form-label">{t('startSecLabel')}</label>
                    <input
                      type="number"
                      className="input"
                      min={0}
                      step={1}
                      value={startSec}
                      onChange={(e) => setStartSec(Number(e.target.value))}
                    />
                  </div>
                  <div className="form-row">
                    <label className="form-label">{t('endSecLabel')}</label>
                    <input
                      type="number"
                      className="input"
                      min={1}
                      step={1}
                      value={endSec}
                      onChange={(e) => setEndSec(Number(e.target.value))}
                    />
                  </div>
                </div>
              </div>
            </div>

            <label className="row-inline" style={{ marginBottom: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={separateVocals}
                onChange={(e) => setSeparateVocals(e.target.checked)}
              />
              <span>{t('sepCheckbox')}</span>
            </label>

            <button className="btn btn-primary" disabled={analyzing || !file} onClick={runFileAnalysis}>
              {analyzing ? t('analyzingFile') : t('runFileBtn')}
            </button>
          </div>
        ) : (
          <div>
            <div className="form-row" style={{ width: '100%', maxWidth: 360 }}>
              <label className="form-label">{t('freeNameLabel')}</label>
              <input
                className="input"
                value={freeName}
                onChange={(e) => setFreeName(e.target.value)}
              />
            </div>
            <div style={{ marginBottom: 12 }}>
              <LevelMeter rmsDb={rmsDb} peakDb={peakDb} />
            </div>
            <div className="row-inline">
              {!recording ? (
                <button className="btn btn-primary" disabled={analyzing} onClick={startFreeMic}>
                  {analyzing ? t('analyzingMic') : t('startFreeBtn')}
                </button>
              ) : (
                <button className="btn btn-danger" onClick={stopFreeMicAndAnalyze}>
                  {t('stopFreeBtn')}
                </button>
              )}
              {recording && (
                <span className="badge badge-warn">{t('freeHint')}</span>
              )}
            </div>
          </div>
        )}
      </div>

      {analysis && (
        <>
          <div className="card">
            <div className="card-title">
              <span>{t('summaryTitle', { name: analysis.name })}</span>
              <div className="row-inline">
                <span className="badge">
                  {t('sepLabel')}:{' '}
                  {analysis.summary.separation_method === 'demucs_ai'
                    ? t('sepDemucs')
                    : analysis.summary.separation_method === 'direct_vocal'
                      ? t('sepDirect')
                      : t('sepDsp')}
                </span>
                <button className="btn btn-primary btn-sm" onClick={handlePracticeFromSolo}>
                  {t('toPracticeBtn')}
                </button>
              </div>
            </div>

            <div className="grid-3" style={{ marginBottom: 12 }}>
              <div>
                <div className="metric-label">{t('rangeCardLabel')}</div>
                <div style={{ fontSize: '1.15rem', fontWeight: 700, marginTop: 4 }}>
                  {analysis.summary.lowest_note} ~ {analysis.summary.highest_note}
                </div>
                <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                  {t('bridgeEst', { note: analysis.summary.estimated_bridge_note })}
                </div>
              </div>
              <div>
                <div className="metric-label">{t('styleCardLabel')}</div>
                <div style={{ fontSize: '1.1rem', fontWeight: 700, marginTop: 4, color: REGISTER_COLOR[analysis.summary.dominant_register] || 'var(--primary)' }}>
                  {registerLabel(analysis.summary.dominant_register, lang)}
                </div>
                <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                  {t('mixShare', { pct: analysis.summary.mix_ratio_pct })}
                </div>
              </div>
              <div>
                <div className="metric-label">{t('vowelDistLabel')}</div>
                <div className="row-inline" style={{ marginTop: 6 }}>
                  {Object.entries(analysis.summary.vowel_distribution).slice(0, 5).map(([vw, ratio]) => (
                    <span
                      key={vw}
                      className="badge"
                      style={{ borderColor: VOWEL_COLOR[vw] || 'var(--border)', color: '#fff' }}
                    >
                      '{vowelLabel(vw, lang, true)}' {(ratio * 100).toFixed(0)}%
                    </span>
                  ))}
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {analysis.insights.map((ins, idx) => (
                <div key={idx} className="banner banner-ok" style={{ marginBottom: 0, padding: '0.55rem 0.85rem', fontSize: '0.9rem' }}>
                  {ins}
                </div>
              ))}
            </div>

            <div style={{ marginTop: 12 }}>
              <div className="form-label" style={{ marginBottom: 4 }}>{t('extractedAudioLabel')}</div>
              <audio
                ref={audioRef}
                controls
                src={`/api/analyze/solo/${analysis.solo_id}/audio`}
                style={{ width: '100%' }}
              />
            </div>
          </div>

          <SoloTimelineCanvas
            analysis={analysis}
            selectedWindow={selectedWindow}
            onSelectWindow={playSnippet}
          />

          {analysis.transitions.length > 0 && (
            <div className="card">
              <div className="card-title">{t('transitionsTitle', { count: analysis.transitions.length })}</div>
              <div className="row-inline">
                {analysis.transitions.map((trItem, i) => (
                  <button
                    key={i}
                    className="btn btn-sm"
                    onClick={() => playSnippet(Math.max(0, trItem.t - 0.6), Math.min(analysis.duration, trItem.t + 0.9))}
                  >
                    ▶ {trItem.description}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="card">
            <div className="card-title">
              <span>{t('phrasesTitle')}</span>
              <span className="metric-label">{t('phrasesHint')}</span>
            </div>
            <div className="grid-2">
              {analysis.phrases.map((ph, idx) => (
                <button
                  key={`${ph.start}-${idx}`}
                  className="card"
                  style={{
                    textAlign: 'left',
                    marginBottom: 0,
                    cursor: 'pointer',
                    borderColor:
                      selectedWindow && Math.abs(selectedWindow.start - ph.start) < 0.05
                        ? 'var(--primary)'
                        : 'var(--border)',
                    color: 'var(--text)',
                  }}
                  onClick={() => playSnippet(ph.start, ph.end)}
                >
                  <div className="row-inline" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
                    <b>
                      ▶ {t('secRange', { start: ph.start.toFixed(1), end: ph.end.toFixed(1) })} · {ph.note_name}
                    </b>
                    <div className="row-inline">
                      <span
                        className="badge"
                        style={{ borderColor: REGISTER_COLOR[ph.dominant_register], color: REGISTER_COLOR[ph.dominant_register] }}
                      >
                        {ph.register_flow.map((r) => registerShort(r, lang)).join('→')}
                      </span>
                      <span className="badge" style={{ borderColor: VOWEL_COLOR[ph.dominant_vowel] }}>
                        {t('vowelTag', {
                          flow:
                            ph.vowel_flow.map((v) => vowelLabel(v, lang, true)).join('→') ||
                            vowelLabel(ph.dominant_vowel, lang, true),
                        })}
                      </span>
                    </div>
                  </div>
                  <div style={{ fontSize: '0.86rem', color: 'var(--text-muted)' }}>{ph.detail}</div>
                </button>
              ))}
            </div>
          </div>

          <Spectrogram spectrogram={analysis.spectrogram} events={[]} />
        </>
      )}

      {history.length > 0 && (
        <div className="card">
          <div className="card-title">{t('historyTitle')}</div>
          <div className="row-inline">
            {history.map((item) => (
              <button
                key={item.id}
                className={`btn btn-sm ${analysis?.solo_id === item.id ? 'btn-primary' : ''}`}
                onClick={async () => {
                  setAnalysis(await api.getSoloAnalysis(item.id));
                  setSelectedWindow(null);
                }}
              >
                {item.source === 'song' ? '🎵' : '🎙️'} {item.name} ({item.summary.lowest_note}~{item.summary.highest_note})
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
