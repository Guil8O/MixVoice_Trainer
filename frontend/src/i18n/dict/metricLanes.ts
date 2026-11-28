import { defineDict } from '../index';

export const metricLanesDict = defineDict({
  ko: {
    titleExpert: '음향 지표 타임라인 (성량 / HNR / H1-H2 / SFR)',
    titleSimple: '시간별 발성 흐름 (목소리 크기 · 성대 맑기 · 무게감 · 울림)',
    loudEasy: '목소리 크기',
    loudExpert: '성량 (dBFS)',
    hnrEasy: '성대 맑기 (밀착도)',
    hnrExpert: '성대 접촉 선명도 HNR (dB)',
    h12Easy: '소리 무게감 (두성↔진성)',
    h12Expert: '성구 밀도 H1-H2 (dB)',
    sfrEasy: '앞으로 뻗는 울림',
    sfrExpert: '3kHz 가수 포먼트 비율',
  },
  en: {
    titleExpert: 'Acoustic Metrics Timeline (Loudness / HNR / H1-H2 / SFR)',
    titleSimple: 'Vocal Flow Over Time (Volume · Clarity · Weight · Forward Ring)',
    loudEasy: 'Voice Volume',
    loudExpert: 'Loudness (dBFS)',
    hnrEasy: 'Fold Closure (Clarity)',
    hnrExpert: 'Harmonic Clarity HNR (dB)',
    h12Easy: 'Vocal Weight (Head ↔ Chest)',
    h12Expert: 'Register Density H1-H2 (dB)',
    sfrEasy: 'Forward Resonance',
    sfrExpert: '3 kHz Singer Formant Ratio',
  },
});
