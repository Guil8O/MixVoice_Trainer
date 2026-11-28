import { getLang, tStatic } from './i18n';
import { commonDict } from './i18n/dict/common';
import type {
  AttemptAnalysis,
  AttemptListItem,
  CoachConfigResponse,
  ExerciseInfo,
  HealthResponse,
  MicProfile,
  ProgressResponse,
  ReferenceDetail,
  ReferenceSummary,
  SoloAnalysis,
  SoloListItem,
  UserProfile,
} from './types';

async function reqJson<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has('X-Lang')) {
    headers.set('X-Lang', getLang());
  }
  const res = await fetch(url, { ...init, headers });
  if (!res.ok) {
    let msg = tStatic(commonDict, 'requestError', { status: res.status });
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => reqJson<HealthResponse>('/api/health'),
  getCoachConfig: () => reqJson<CoachConfigResponse>('/api/coach/config'),
  updateCoachConfig: (body: { coach_mode: string; ollama_model: string }) =>
    reqJson<CoachConfigResponse>('/api/coach/config', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  getProfile: () => reqJson<UserProfile>('/api/profile'),
  updateProfile: (data: Partial<Pick<UserProfile, 'voice_type' | 'root_midi' | 'passaggio_midi'>>) =>
    reqJson<UserProfile>('/api/profile', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),

  measureNoise: (wavBlob: Blob) => {
    const fd = new FormData();
    fd.append('file', wavBlob, 'noise.wav');
    return reqJson<{ noise_floor_db: number; noise_profile: { freqs: number[]; mag: number[] } }>(
      '/api/calibration/noise',
      { method: 'POST', body: fd },
    );
  },

  calibrateSpeech: (
    wavBlob: Blob,
    name: string,
    deviceLabel: string,
    noiseJson?: unknown,
  ) => {
    const fd = new FormData();
    fd.append('file', wavBlob, 'speech.wav');
    fd.append('name', name);
    fd.append('device_label', deviceLabel);
    if (noiseJson) {
      fd.append('noise_json', JSON.stringify(noiseJson));
    }
    return reqJson<MicProfile>('/api/calibration/speech', { method: 'POST', body: fd });
  },

  listMicProfiles: () => reqJson<MicProfile[]>('/api/calibration/profiles'),
  activateMicProfile: (id: number) =>
    reqJson<MicProfile>(`/api/calibration/profiles/${id}/activate`, { method: 'POST' }),

  rangeTest: (wavBlob: Blob) => {
    const fd = new FormData();
    fd.append('file', wavBlob, 'range.wav');
    return reqJson<{
      ok: boolean;
      message: string;
      lowest_midi: number;
      highest_midi: number;
      lowest_note: string;
      highest_note: string;
      passaggio_midi: number;
      passaggio_note: string;
      voice_type: string;
      root_midi: number;
      profile: UserProfile;
    }>('/api/range-test', { method: 'POST', body: fd });
  },

  getExercises: () => reqJson<ExerciseInfo[]>('/api/exercises'),
  getReferences: () => reqJson<ReferenceSummary[]>('/api/references'),
  generateReference: (body: {
    exercise: string;
    root_midi: number;
    vowel?: string;
    style?: string;
    tempo?: number;
  }) =>
    reqJson<ReferenceDetail>('/api/references/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  uploadReference: (file: File, name: string) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('name', name);
    return reqJson<ReferenceDetail>('/api/references/upload', { method: 'POST', body: fd });
  },
  getReference: (id: string) => reqJson<ReferenceDetail>(`/api/references/${id}`),

  submitAttempt: (
    wavBlob: Blob,
    referenceId: string,
    guidePlayed: boolean,
    refStartInRecording: number,
  ) => {
    const fd = new FormData();
    fd.append('file', wavBlob, 'attempt.wav');
    fd.append('reference_id', referenceId);
    fd.append('guide_played', String(guidePlayed));
    fd.append('ref_start_in_recording', String(refStartInRecording));
    return reqJson<AttemptAnalysis>('/api/attempts', { method: 'POST', body: fd });
  },
  listAttempts: (referenceId?: string) =>
    reqJson<AttemptListItem[]>(
      referenceId ? `/api/attempts?reference_id=${encodeURIComponent(referenceId)}` : '/api/attempts',
    ),
  getAttempt: (id: string) => reqJson<AttemptAnalysis>(`/api/attempts/${id}`),
  promoteAttempt: (id: string, name?: string) =>
    reqJson<ReferenceDetail>(`/api/attempts/${id}/promote`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),
  getProgress: () => reqJson<ProgressResponse>('/api/progress'),

  analyzeSolo: (params: {
    file: Blob | File;
    filename: string;
    name: string;
    separateVocals: boolean;
    startSec?: number;
    endSec?: number;
    source: 'song' | 'free_mic';
  }) => {
    const fd = new FormData();
    fd.append('file', params.file, params.filename);
    fd.append('name', params.name);
    fd.append('separate_vocals', String(params.separateVocals));
    fd.append('source', params.source);
    if (params.startSec !== undefined) fd.append('start_sec', String(params.startSec));
    if (params.endSec !== undefined) fd.append('end_sec', String(params.endSec));
    return reqJson<SoloAnalysis>('/api/analyze/solo', { method: 'POST', body: fd });
  },
  listSoloAnalyses: () => reqJson<SoloListItem[]>('/api/analyze/solo'),
  getSoloAnalysis: (id: string) => reqJson<SoloAnalysis>(`/api/analyze/solo/${id}`),
  soloToReference: (id: string, name?: string) =>
    reqJson<ReferenceDetail>(`/api/analyze/solo/${id}/to-reference`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),
};
