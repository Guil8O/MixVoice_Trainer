import React, { createContext, useContext, useState } from 'react';

interface ExpertModeCtx {
  expertMode: boolean;
  toggleExpertMode: () => void;
}

const Ctx = createContext<ExpertModeCtx>({
  expertMode: false,
  toggleExpertMode: () => {},
});

export const ExpertModeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [expertMode, setExpertMode] = useState<boolean>(() => {
    try {
      return localStorage.getItem('mixvoice_expert_mode') === '1';
    } catch {
      return false;
    }
  });

  const toggleExpertMode = () => {
    setExpertMode((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('mixvoice_expert_mode', next ? '1' : '0');
      } catch {
        // ignore
      }
      return next;
    });
  };

  return <Ctx.Provider value={{ expertMode, toggleExpertMode }}>{children}</Ctx.Provider>;
};

export function useExpertMode() {
  return useContext(Ctx);
}
