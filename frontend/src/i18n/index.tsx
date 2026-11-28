import React, { createContext, useContext, useEffect, useState } from 'react';

export type Lang = 'ko' | 'en';

function detectInitialLang(): Lang {
  try {
    const saved = localStorage.getItem('mixvoice_lang');
    if (saved === 'ko' || saved === 'en') return saved;
  } catch {
    // ignore
  }
  if (typeof navigator !== 'undefined' && navigator.language) {
    return navigator.language.toLowerCase().startsWith('ko') ? 'ko' : 'en';
  }
  return 'ko';
}

let currentLang: Lang = detectInitialLang();

export function getLang(): Lang {
  return currentLang;
}

export type Dict<K extends string> = {
  ko: Record<K, string>;
  en: Record<K, string>;
};

export function defineDict<K extends string>(d: Dict<K>): Dict<K> {
  return d;
}

function interpolate(template: string, vars?: Record<string, string | number>): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (_, k) =>
    vars[k] !== undefined ? String(vars[k]) : `{${k}}`,
  );
}

export function tStatic<K extends string>(
  d: Dict<K>,
  key: K,
  vars?: Record<string, string | number>,
): string {
  const tpl = d[currentLang][key] ?? d.ko[key];
  return interpolate(tpl, vars);
}

interface I18nCtx {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

const Ctx = createContext<I18nCtx>({
  lang: currentLang,
  setLang: () => {},
});

function syncDocumentLang(lang: Lang): void {
  if (typeof document !== 'undefined') {
    document.documentElement.lang = lang;
    document.title =
      lang === 'en'
        ? 'MixVoice Trainer - AI Mixed Voice Training'
        : 'MixVoice Trainer - AI 믹스보이스 트레이닝';
  }
}

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [lang, setLangState] = useState<Lang>(currentLang);

  useEffect(() => {
    currentLang = lang;
    syncDocumentLang(lang);
  }, [lang]);

  const setLang = (next: Lang) => {
    currentLang = next;
    try {
      localStorage.setItem('mixvoice_lang', next);
    } catch {
      // ignore
    }
    syncDocumentLang(next);
    setLangState(next);
  };

  return <Ctx.Provider value={{ lang, setLang }}>{children}</Ctx.Provider>;
};

export function useI18n(): I18nCtx {
  return useContext(Ctx);
}

export function useT<K extends string>(d: Dict<K>) {
  const { lang } = useI18n();
  return (key: K, vars?: Record<string, string | number>): string => {
    const tpl = d[lang][key] ?? d.ko[key];
    return interpolate(tpl, vars);
  };
}
