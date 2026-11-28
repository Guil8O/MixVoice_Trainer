import { defineDict } from '../index';

export const scoreCardDict = defineDict({
  ko: {
    pts: '{score}점',
    overallLabel: '종합 보컬 점수 (로컬 정밀 평가)',
    vsPrev: '직전 시도 대비',
    pitchAcc: '음정 일치율:',
    loudnessLabel: '목소리 크기 (대화음 대비):',
    loudStrong: '말소리보다 힘 있음',
    loudSoft: '말소리보다 작음',
    loudNormal: '대화음과 비슷한 크기',
    regUsed: '주로 쓴 발성:',
    expertSummary:
      '전문가 수치 · 평균오차 {cents} cents · σ {sigma}c · HNR {hnr}dB · H1-H2 {h12}dB · SFR {sfr}% ({sfrDb}dB) · Jitter {jitter}%',
    ax1: '1. 음정 정확도',
    ax2: '2. 음정 흔들림 안정성',
    ax3: '3. 성대 밀착도 (맑기)',
    ax4: '4. 소리 앞으로 뻗는 울림',
    ax5: '5. 고음 전환·믹스 균형',
    ax5Good: '매끄럽게 연결됨',
    ax5Hint: '전환 구간 힘 빼기 필요',
  },
  en: {
    pts: '{score} pts',
    overallLabel: 'Overall Vocal Score (Local Precision Evaluation)',
    vsPrev: 'vs. previous take',
    pitchAcc: 'Pitch accuracy:',
    loudnessLabel: 'Voice level (vs. speaking baseline):',
    loudStrong: 'Stronger than speech',
    loudSoft: 'Softer than speech',
    loudNormal: 'Similar to speaking level',
    regUsed: 'Registers used:',
    expertSummary:
      'Expert Metrics · Mean Error {cents} cents · σ {sigma}c · HNR {hnr} dB · H1-H2 {h12} dB · SFR {sfr}% ({sfrDb} dB) · Jitter {jitter}%',
    ax1: '1. Pitch Accuracy',
    ax2: '2. Pitch Stability',
    ax3: '3. Fold Closure (Clarity)',
    ax4: '4. Forward Resonance',
    ax5: '5. Bridge & Mix Balance',
    ax5Good: 'Smoothly connected',
    ax5Hint: 'Lighten weight across bridge',
  },
});
