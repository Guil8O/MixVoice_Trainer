import { defineDict } from '../index';

export const abPlayerDict = defineDict({
  ko: {
    loadErr: '오디오를 불러오지 못했습니다.',
    title: 'A/B 교차 비교 플레이어 (레퍼런스 ↔ 내 목소리)',
    windowBadge: '선택 구간 {start}~{end}초 (±0.5초)',
    modeAB: '교차 재생 (레퍼런스 → 나)',
    modeRef: '레퍼런스만 듣기',
    modeUser: '내 목소리만 듣기',
    loopN: '{n}회 반복',
    playBtn: '▶ A/B 비교 재생',
    loadingBtn: '오디오 로딩 중...',
    stopBtn: '■ 정지',
    playingStatus: '{idx}회차 · {track}',
    trackRef: '학습된 레퍼런스 재생 중',
    trackUser: '내 목소리 재생 중',
  },
  en: {
    loadErr: 'Failed to load audio tracks.',
    title: 'A/B Loop Comparison Player (Reference ↔ Your Take)',
    windowBadge: 'Window {start}–{end}s (±0.5s)',
    modeAB: 'Alternating (Reference → You)',
    modeRef: 'Reference Only',
    modeUser: 'Your Voice Only',
    loopN: '{n}x Loop',
    playBtn: '▶ Play A/B Comparison',
    loadingBtn: 'Loading audio...',
    stopBtn: '■ Stop',
    playingStatus: 'Loop {idx} · {track}',
    trackRef: 'Playing Reference Guide',
    trackUser: 'Playing Your Voice',
  },
});
