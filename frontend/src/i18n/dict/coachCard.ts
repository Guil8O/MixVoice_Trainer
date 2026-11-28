import { defineDict } from '../index';

export const coachCardDict = defineDict({
  ko: {
    title: '보컬 코칭 피드백',
    srcOllama: '로컬 AI 코치 ({model})',
    srcGemini: 'Gemini AI 코치',
    srcLocal: '로컬 정밀 코치 (API 없음)',
    safetyPrefix: '목 건강 상태 ({level}):',
    goodTitle: '① 잘한 점',
    problemTitle: '② 가장 먼저 고칠 점 · {tag}',
    listenRangeBtn: '{start}~{end}초 비교 듣기',
    tipTitle: '③ 바로 따라 할 교정법',
    nextTitle: '④ 다음 추천 연습',
    startExBtn: '{name} 시작 →',
  },
  en: {
    title: 'Vocal Coaching Feedback',
    srcOllama: 'Local AI Coach ({model})',
    srcGemini: 'Gemini AI Coach',
    srcLocal: 'Local Precision Coach (Offline)',
    safetyPrefix: 'Vocal Health ({level}):',
    goodTitle: '① What Went Well',
    problemTitle: '② Top Priority · {tag}',
    listenRangeBtn: 'Listen {start}–{end}s',
    tipTitle: '③ Actionable Tip',
    nextTitle: '④ Recommended Next Drill',
    startExBtn: 'Start {name} →',
  },
});
