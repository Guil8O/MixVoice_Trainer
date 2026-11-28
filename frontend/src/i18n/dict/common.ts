import { defineDict } from '../index';

export const commonDict = defineDict({
  ko: {
    requestError: '요청 오류 ({status})',
    defaultMicPrefix: '마이크 {num}',
    loading: '불러오는 중...',
    secUnit: '{val}초',
    ptsUnit: '{val}점',
    timesUnit: '{val}회',
  },
  en: {
    requestError: 'Request error ({status})',
    defaultMicPrefix: 'Microphone {num}',
    loading: 'Loading...',
    secUnit: '{val}s',
    ptsUnit: '{val} pts',
    timesUnit: '{val}x',
  },
});
