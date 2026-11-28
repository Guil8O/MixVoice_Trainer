import { defineDict } from '../index';

export const segmentStripDict = defineDict({
  ko: {
    title: '음표별 정확도 및 뭉개짐 분석',
    hint: '카드를 누르면 상세 원인과 A/B 비교 구간이 바로 선택됩니다',
    scoreShort: '{verdict} · {score}점',
    rangeLabel: '[{note} · {start}~{end}초]',
    expertDetail: '(평균 오차 {cents} cents, 안정성 σ={sigma})',
  },
  en: {
    title: 'Note-by-Note Accuracy & Breakdown',
    hint: 'Tap a note card to see details and select its A/B comparison window',
    scoreShort: '{verdict} · {score} pts',
    rangeLabel: '[{note} · {start}–{end}s]',
    expertDetail: '(Mean error {cents} cents, Stability σ={sigma})',
  },
});
