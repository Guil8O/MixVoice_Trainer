import { defineDict } from '../index';

export const rangeTestDict = defineDict({
  ko: {
    title: '내 음역 & 고음 전환 구간 찾기',
    sub: '편안한 저음에서 무리되지 않는 최고음까지 "우~" 하고 사이렌처럼 부드럽게 올려 부르면 내 음역대와 고음이 갈라지기 시작하는 전환 구간을 찾아줍니다.',
    cardTitle: '사이렌 음역 녹음',
    analyzing: '음역 분석 중...',
    startBtn: '● 사이렌 녹음 시작',
    stopBtn: '■ 녹음 종료 및 분석',
    recordingHint: '저음 → 고음으로 끊기지 않게 이어서 올려주세요',
    resultTitle: '내 음역 결과 · {voiceType}',
    practiceBtn: '이 음역에 맞춰 연습하기 →',
  },
  en: {
    title: 'Vocal Range & Bridge (Passaggio) Test',
    sub: 'Glide smoothly on an "oo~" siren from your comfortable low note up to your easy high note to detect your vocal range and register bridge.',
    cardTitle: 'Siren Glide Recording',
    analyzing: 'Analyzing range...',
    startBtn: '● Start Siren Recording',
    stopBtn: '■ Stop & Analyze',
    recordingHint: 'Glide smoothly from low to high without breaking',
    resultTitle: 'Your Vocal Range · {voiceType}',
    practiceBtn: 'Practice in This Key →',
  },
});
