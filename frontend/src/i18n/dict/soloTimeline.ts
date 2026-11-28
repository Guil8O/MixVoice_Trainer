import { defineDict } from '../index';

export const soloTimelineDict = defineDict({
  ko: {
    title: '노래 발성 변화 지도 (음정 · 성구 · 모음/자음)',
    registerRibbon: '성구 스타일',
    vowelRibbon: '모음 · 자음 어택 변화',
    secTick: '{t}초',
    unvoicedNote: '무음/자음',
    vowelFallback: '자음/무음',
    tipLine1: '{t}초 | 음높이: {note}',
    tipLine2: '성구: {reg} | 모음: {vowel} (입열림: {open})',
    consLegend: '자음 어택: 💥 파열(ㅂ/ㄷ/ㄱ) · 💨 마찰·숨(ㅅ/ㅎ/ㅊ) · 〰 부드러운 연결(ㅁ/ㄴ/ㅇ) · ⚡ 목 찍기',
  },
  en: {
    title: 'Vocal Map (Pitch · Register · Vowels & Consonants)',
    registerRibbon: 'Vocal Register',
    vowelRibbon: 'Vowel & Consonant Onset Shifts',
    secTick: '{t}s',
    unvoicedNote: 'Unvoiced / Cons.',
    vowelFallback: 'Consonant / Silent',
    tipLine1: '{t}s | Pitch: {note}',
    tipLine2: 'Register: {reg} | Vowel: {vowel} (Opening: {open})',
    consLegend: 'Onsets: 💥 Plosive (p/t/k) · 💨 Fricative / Airy (s/h/ch) · 〰 Smooth Glide (m/n/ng) · ⚡ Glottal Hard',
  },
});
