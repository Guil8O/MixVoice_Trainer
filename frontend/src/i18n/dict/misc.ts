import { defineDict } from '../index';

export const miscDict = defineDict({
  ko: {
    specTitleExpert: '멜 스펙트로그램 (배음 밀도 및 이벤트 마커)',
    specTitleSimple: '소리 울림 지도 (선명한 가로줄이 많을수록 탄탄한 소리)',
    specHint: '밝은 영역일수록 목소리 울림이 강한 구간입니다',
    pianoRangeBlue: '파랑: 내 목소리 음역 ({low} ~ {high})',
    pianoRangeRed: '빨강: 고음 전환 구간·브릿지 ({pass})',
    eqName: '보정 게인(dB)',
    levelLabel: '입력 레벨 (적정 구간: −18 ~ −6 dBFS)',
  },
  en: {
    specTitleExpert: 'Mel Spectrogram (Harmonic Density & Event Markers)',
    specTitleSimple: 'Resonance Map (Clearer horizontal bands = firmer vocal tone)',
    specHint: 'Brighter bands show stronger acoustic vocal energy',
    pianoRangeBlue: 'Blue: Your Vocal Range ({low} – {high})',
    pianoRangeRed: 'Red: Vocal Bridge / Passaggio ({pass})',
    eqName: 'EQ Gain (dB)',
    levelLabel: 'Input Level (Target Zone: −18 to −6 dBFS)',
  },
});
