import type { Lang } from '../i18n';

const REGISTER_LABELS: Record<Lang, Record<string, string>> = {
  ko: {
    chest: '진성 (단단한 기본 톤)',
    mix: '믹스보이스 (균형 잡힌 연결)',
    belt: '파워 믹스 (힘 있는 고음)',
    head: '두성/가성 (가볍고 맑음)',
    breathy: '바람 섞인 소리',
    pressed: '목 조임 (과긴장)',
    unvoiced: '무음/자음',
  },
  en: {
    chest: 'Chest Voice (solid core tone)',
    mix: 'Mixed Voice (balanced connection)',
    belt: 'Belt / Power Mix (strong high note)',
    head: 'Head Voice / Falsetto (light & clear)',
    breathy: 'Breathy Tone',
    pressed: 'Pressed (over-tension)',
    unvoiced: 'Unvoiced / Consonant',
  },
};

const REGISTER_SHORT_LABELS: Record<Lang, Record<string, string>> = {
  ko: {
    chest: '진성',
    mix: '믹스',
    belt: '파워믹스',
    head: '두성',
    breathy: '바람샘',
    pressed: '목조임',
    unvoiced: '무음',
  },
  en: {
    chest: 'Chest',
    mix: 'Mix',
    belt: 'Belt',
    head: 'Head',
    breathy: 'Breathy',
    pressed: 'Pressed',
    unvoiced: 'Silent',
  },
};

export const REGISTER_COLOR: Record<string, string> = {
  chest: '#3b82f6',
  mix: '#22c55e',
  belt: '#a855f7',
  head: '#38bdf8',
  breathy: '#eab308',
  pressed: '#ef4444',
  unvoiced: '#64748b',
};

export const VOWEL_COLOR: Record<string, string> = {
  아: '#f97316',
  어: '#eab308',
  오: '#14b8a6',
  우: '#3b82f6',
  이: '#a855f7',
  에: '#ec4899',
  응: '#22c55e',
};

const VOWEL_EN: Record<string, string> = {
  아: 'a (ah)',
  어: 'eo (uh)',
  오: 'o (oh)',
  우: 'u (oo)',
  이: 'i (ee)',
  에: 'e (eh)',
  응: 'ng (hum)',
};

const VOWEL_SHORT_EN: Record<string, string> = {
  아: 'a',
  어: 'eo',
  오: 'o',
  우: 'u',
  이: 'i',
  에: 'e',
  응: 'ng',
};

const OPENNESS_EN: Record<string, string> = {
  열림: 'open',
  중간: 'mid',
  좁음: 'narrow',
  닫힘: 'closed',
  무음: 'silent',
  자음: 'consonant',
};

const TAG_LABELS: Record<Lang, Record<string, string>> = {
  ko: {
    crack: '삑사리 (음정 튐)',
    register_flip: '성구 뒤집힘',
    flat: '음정 처짐 (낮음)',
    sharp: '음정 들뜸 (높음)',
    wobble: '음정 흔들림',
    breathy: '바람 새는 소리',
    strain: '목 조임 (과긴장)',
    dropout: '소리 끊김',
    rasp: '거친 갈라짐',
    late: '박자 늦음',
    early: '박자 빠름',
    scooped: '끌어올림 (초반 처짐)',
    low_sfr: '소리가 앞으로 안 뻗음',
    heavy_chest_above_passaggio: '고음에서 무거운 진성 고집',
    octave_error: '옥타브 차이',
    good_general: '안정적인 발성 균형',
  },
  en: {
    crack: 'Crack (pitch break)',
    register_flip: 'Register flip',
    flat: 'Flat (under-pitch)',
    sharp: 'Sharp (over-pitch)',
    wobble: 'Wobble (unstable pitch)',
    breathy: 'Breathy tone',
    strain: 'Pressed / Strain (over-tension)',
    dropout: 'Dropout (unvoiced gap)',
    rasp: 'Rasp (rough tone)',
    late: 'Late timing',
    early: 'Early timing',
    scooped: 'Scoop (low onset slide)',
    low_sfr: 'Low forward resonance',
    heavy_chest_above_passaggio: 'Heavy chest above bridge',
    octave_error: 'Octave mismatch',
    good_general: 'Balanced vocal mix',
  },
};

const VOICE_TYPE_LABELS: Record<Lang, Record<string, string>> = {
  ko: {
    bass: '베이스 (남성 초저음)',
    baritone: '바리톤 (남성 저·중음)',
    tenor: '테너 (남성 중·고음)',
    alto: '알토 (여성 중·저음)',
    mezzo_soprano: '메조 소프라노 (여성 중음)',
    soprano: '소프라노 (여성 고음)',
  },
  en: {
    bass: 'Bass (very low male)',
    baritone: 'Baritone (low-mid male)',
    tenor: 'Tenor (mid-high male)',
    alto: 'Alto (low-mid female)',
    mezzo_soprano: 'Mezzo-Soprano (mid female)',
    soprano: 'Soprano (high female)',
  },
};

const VERDICT_LABELS: Record<Lang, Record<string, string>> = {
  ko: {
    accurate: '정확함',
    flat: '낮게 처짐',
    sharp: '높게 뜸',
    unstable: '흔들림',
    scooped: '끌어올림',
    breathy: '바람 섞임',
    strained: '목 조임',
    cracked: '삑사리',
    missing: '소리 없음',
  },
  en: {
    accurate: 'Accurate',
    flat: 'Flat',
    sharp: 'Sharp',
    unstable: 'Unstable',
    scooped: 'Scooped',
    breathy: 'Breathy',
    strained: 'Pressed',
    cracked: 'Cracked',
    missing: 'Missing',
  },
};

const SAFETY_LABELS: Record<Lang, Record<string, string>> = {
  ko: {
    ok: '안전',
    caution: '주의 필요',
    stop: '휴식 권장',
  },
  en: {
    ok: 'Safe',
    caution: 'Caution',
    stop: 'Rest Advised',
  },
};

export function registerLabel(code: string, lang: Lang): string {
  return REGISTER_LABELS[lang][code] || code;
}

export function registerShort(code: string, lang: Lang): string {
  return REGISTER_SHORT_LABELS[lang][code] || code;
}

export function vowelLabel(v: string, lang: Lang, short = false): string {
  if (lang === 'en') {
    return (short ? VOWEL_SHORT_EN[v] : VOWEL_EN[v]) || v;
  }
  return v;
}

export function opennessLabel(o: string, lang: Lang): string {
  if (lang === 'en') return OPENNESS_EN[o] || o;
  return o;
}

export function tagLabel(code: string, lang: Lang): string {
  return TAG_LABELS[lang][code] || code;
}

export function voiceTypeLabel(code: string, lang: Lang): string {
  return VOICE_TYPE_LABELS[lang][code] || code;
}

export function verdictLabel(code: string, lang: Lang): string {
  return VERDICT_LABELS[lang][code] || code;
}

export function safetyLabel(code: string, lang: Lang): string {
  return SAFETY_LABELS[lang][code] || code;
}

export function describeSnr(snrDb: number, lang: Lang): string {
  if (lang === 'en') {
    if (snrDb >= 28) return 'Very quiet & clean';
    if (snrDb >= 20) return 'Good (ready to practice)';
    return 'High background noise (quiet room needed)';
  }
  if (snrDb >= 28) return '매우 조용하고 깔끔함';
  if (snrDb >= 20) return '양호함 (연습 적합)';
  return '주변 소음이 많음 (조용히 필요)';
}

export function describeRt60(rt60: number, lang: Lang): string {
  if (lang === 'en') {
    if (rt60 <= 0.4) return 'Minimal reverb (optimal)';
    if (rt60 <= 0.6) return 'Moderate room reverb';
    return 'Echoey room (sing near curtains/blankets)';
  }
  if (rt60 <= 0.4) return '울림 거의 없음 (최적)';
  if (rt60 <= 0.6) return '적당한 방 울림';
  return '방 울림이 심함 (커튼/이불 근처 권장)';
}

export function describeCents(meanAbsCents: number, lang: Lang): string {
  if (lang === 'en') {
    if (meanAbsCents <= 15) return 'Very accurate';
    if (meanAbsCents <= 35) return 'Mostly on pitch';
    if (meanAbsCents <= 60) return 'Slightly off pitch';
    return 'Noticeably off pitch';
  }
  if (meanAbsCents <= 15) return '매우 정확함';
  if (meanAbsCents <= 35) return '대체로 잘 맞음';
  if (meanAbsCents <= 60) return '조금씩 어긋남';
  return '많이 어긋남';
}

export function describeStability(sigma: number, lang: Lang): string {
  if (lang === 'en') {
    if (sigma <= 18) return 'Steady & straight';
    if (sigma <= 35) return 'Slightly wobbly';
    return 'Unstable / wobbly';
  }
  if (sigma <= 18) return '흔들림 없이 곧음';
  if (sigma <= 35) return '약간 흔들림';
  return '많이 흔들림';
}

export function describeHnr(hnr: number, lang: Lang): string {
  if (lang === 'en') {
    if (hnr >= 18) return 'Firm fold closure & clear';
    if (hnr >= 11) return 'Moderate fold closure';
    return 'Airy or slightly rough';
  }
  if (hnr >= 18) return '성대가 탄탄하게 붙어 맑음';
  if (hnr >= 11) return '보통 수준의 성대 밀착';
  return '바람이 섞이거나 다소 거침';
}

export function describeSfr(sfr: number, lang: Lang): string {
  if (lang === 'en') {
    if (sfr >= 0.12) return 'Strong forward resonance';
    if (sfr >= 0.05) return 'Moderate ring';
    return 'Slightly dark or recessed';
  }
  if (sfr >= 0.12) return '소리가 앞으로 또렷하게 뻗음';
  if (sfr >= 0.05) return '적당한 울림';
  return '소리가 뒤로 먹거나 다소 멍함';
}
