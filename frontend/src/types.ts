export interface UserProfile {
  id: number;
  voice_type: string;
  lowest_midi: number;
  highest_midi: number;
  passaggio_midi: number;
  root_midi: number;
  updated_at?: string;
}

export interface EqCurveData {
  band_centers: number[];
  gains_db: number[];
}

export interface MicProfile {
  id: number;
  name: string;
  device_label: string;
  noise_floor_db: number;
  baseline_lufs: number;
  snr_db: number;
  rt60_sec: number;
  eq_curve: EqCurveData;
  noise_profile: { freqs: number[]; mag: number[] };
  warnings: string[];
  advice: string[];
  created_at: string;
  active: boolean;
  clipping_ratio?: number;
  proximity_low_ratio?: number;
}

export interface HealthResponse {
  ok: boolean;
  llm_enabled: boolean;
  coach_mode?: 'local_engine' | 'ollama' | 'gemini';
  ollama_available?: boolean;
  demucs_available?: boolean;
  active_mic_profile: MicProfile | null;
  profile: UserProfile;
}

export interface CoachConfigResponse {
  coach_mode: 'local_engine' | 'ollama' | 'gemini';
  ollama_model: string;
  ollama: {
    available: boolean;
    base_url: string;
    models: string[];
  };
  gemini_available: boolean;
}

export interface ExerciseInfo {
  id: string;
  name: string;
  description: string;
  intervals: number[];
  durations: number[];
  default_vowel: string;
  default_style: string;
  default_tempo: number;
}

export interface RefNote {
  start: number;
  end: number;
  midi: number;
  note_name: string;
}

export interface ReferenceDetail {
  id: string;
  name: string;
  source: 'synth' | 'upload' | 'attempt';
  audio_path: string;
  data: {
    duration: number;
    t: number[];
    f0: (number | null)[];
    notes: RefNote[];
  };
  meta: Record<string, unknown>;
  created_at: string;
}

export interface ReferenceSummary {
  id: string;
  name: string;
  source: string;
  meta: Record<string, unknown>;
  created_at: string;
  duration: number;
  note_count: number;
}

export interface AnalysisSegment {
  start: number;
  end: number;
  ref_start: number;
  ref_end: number;
  note_name: string;
  target_midi: number;
  mean_cents: number | null;
  stability: number | null;
  dominant_register: string;
  register_dist: Record<string, number>;
  verdict: string;
  score: number;
  detail: string;
}

export interface AnalysisEvent {
  type: string;
  t_start: number;
  t_end: number;
  ref_t_start: number;
  ref_t_end: number;
  severity: number;
  description: string;
}

export interface CoachResponse {
  source: string;
  good: { text: string };
  problem: { text: string; t_start: number; t_end: number; tag: string };
  tip: { text: string };
  next_exercise: { id: string; name: string; why: string };
  safety: { level: 'ok' | 'caution' | 'stop'; message: string };
}

export interface Subscores {
  pitch: number;
  stability: number;
  closure: number;
  resonance: number;
  mix_balance: number;
}

export interface AnalysisSummary {
  score: number;
  pitch_accuracy_pct: number;
  mean_abs_cents: number;
  stability: number;
  relative_lufs: number;
  sfr_mean: number;
  sfr_db_mean: number;
  hnr_mean: number;
  h1h2_mean: number;
  jitter: number;
  shimmer: number;
  register_distribution: Record<string, number>;
  timing_offset_ms: number;
  octave_offset: number;
  subscores?: Subscores;
}

export interface AnalysisComparison {
  prev_attempt_id: string;
  score_delta: number;
  deltas: Record<string, number>;
  improved: string[];
  regressed: string[];
}

export interface AttemptAnalysis {
  attempt_id: string;
  reference_id: string;
  reference_name?: string;
  duration: number;
  quality: {
    snr_db: number;
    clipping_ratio: number;
    bleed_score: number;
    warnings: string[];
  };
  frames: {
    t: number[];
    f0: (number | null)[];
    ref_f0: (number | null)[];
    ref_t: number[];
    cents_err: (number | null)[];
    loudness_db: (number | null)[];
    hnr: (number | null)[];
    h1h2: (number | null)[];
    sfr: (number | null)[];
    register: string[];
    state: string[];
  };
  waveform: {
    min: number[];
    max: number[];
  };
  spectrogram: {
    data: string;
    n_mels: number;
    n_frames: number;
    duration: number;
  };
  segments: AnalysisSegment[];
  events: AnalysisEvent[];
  summary: AnalysisSummary;
  coach: CoachResponse;
  comparison: AnalysisComparison | null;
}

export interface AttemptListItem {
  id: string;
  reference_id: string;
  reference_name: string;
  score: number;
  summary: AnalysisSummary;
  problem_tags: string[];
  created_at: string;
}

export interface ProgressResponse {
  per_reference: Record<
    string,
    {
      name: string;
      points: { attempt_id: string; created_at: string; score: number }[];
    }
  >;
  frequent_tags: { tag: string; count: number }[];
}

export interface SoloTransition {
  t: number;
  from_register: string;
  to_register: string;
  note_name: string;
  vowel_before: string;
  vowel_after: string;
  description: string;
}

export interface SoloConsonantEvent {
  t: number;
  type: string;
  label: string;
  description: string;
  vowel_after: string;
}

export interface SoloPhrase {
  start: number;
  end: number;
  note_name: string;
  midi: number;
  dominant_register: string;
  register_flow: string[];
  dominant_vowel: string;
  vowel_flow: string[];
  openness: string;
  onset_type: string;
  onset_label: string;
  vibrato: boolean;
  sfr_pct: number;
  detail: string;
}

export interface SoloAnalysis {
  solo_id: string;
  name: string;
  source: string;
  duration: number;
  frames: {
    t: number[];
    f0: (number | null)[];
    loudness_db: (number | null)[];
    hnr: (number | null)[];
    h1h2: (number | null)[];
    sfr: (number | null)[];
    register: string[];
    vowel: (string | null)[];
    openness: string[];
    consonant: string[];
  };
  spectrogram: {
    data: string;
    n_mels: number;
    n_frames: number;
    duration: number;
  };
  transitions: SoloTransition[];
  consonant_events: SoloConsonantEvent[];
  phrases: SoloPhrase[];
  summary: {
    duration: number;
    lowest_note: string;
    highest_note: string;
    estimated_bridge_note: string;
    dominant_register: string;
    dominant_vowel: string;
    mix_ratio_pct: number;
    register_distribution: Record<string, number>;
    vowel_distribution: Record<string, number>;
    onset_distribution: Record<string, number>;
    separation_method: string;
    transition_count: number;
    phrase_count: number;
  };
  insights: string[];
}

export interface SoloListItem {
  id: string;
  name: string;
  source: string;
  summary: SoloAnalysis['summary'];
  created_at: string;
}
