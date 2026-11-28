import React, { useEffect, useState } from 'react';
import { HashRouter, NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { ExpertModeProvider, useExpertMode } from './context/ExpertModeContext';
import { LanguageProvider, useI18n, useT } from './i18n';
import { appDict } from './i18n/dict/app';
import { Calibration } from './pages/Calibration';
import { Dashboard } from './pages/Dashboard';
import { History } from './pages/History';
import { Practice } from './pages/Practice';
import { RangeTest } from './pages/RangeTest';
import { Result } from './pages/Result';
import { Settings } from './pages/Settings';
import { SongAnalyzer } from './pages/SongAnalyzer';

const TopNav: React.FC = () => {
  const { expertMode, toggleExpertMode } = useExpertMode();
  const { lang, setLang } = useI18n();
  const t = useT(appDict);
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [menuOpen]);

  return (
    <header className="top-nav">
      <div className="top-nav-row">
        <div className="brand">
          <span>🎙️</span>
          <span>MixVoice Trainer</span>
        </div>
        <div className="nav-actions">
          <button
            className="btn btn-sm"
            onClick={() => setLang(lang === 'ko' ? 'en' : 'ko')}
            title={t('langSwitchTitle')}
          >
            {t('langSwitchLabel')}
          </button>
          <button
            className={`btn btn-sm ${expertMode ? 'btn-primary' : ''} desktop-expert-btn`}
            onClick={toggleExpertMode}
            title={t('expertTitle')}
          >
            {expertMode ? t('expertOn') : t('expertOff')}
          </button>
          <button
            className="btn btn-sm nav-toggle"
            aria-expanded={menuOpen}
            aria-label={menuOpen ? t('menuClose') : t('menuOpen')}
            onClick={() => setMenuOpen((o) => !o)}
          >
            {menuOpen ? '✕' : '☰'}
          </button>
        </div>
      </div>

      <nav className={`nav-links ${menuOpen ? 'open' : ''}`}>
        <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          {t('navHome')}
        </NavLink>
        <NavLink to="/calibration" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          {t('navCalibration')}
        </NavLink>
        <NavLink to="/range" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          {t('navRange')}
        </NavLink>
        <NavLink to="/practice" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          {t('navPractice')}
        </NavLink>
        <NavLink to="/analyze" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          {t('navAnalyze')}
        </NavLink>
        <NavLink to="/history" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          {t('navHistory')}
        </NavLink>
        <NavLink to="/settings" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          {t('navSettings')}
        </NavLink>
        <button
          className={`btn btn-sm ${expertMode ? 'btn-primary' : ''} mobile-expert-btn`}
          onClick={toggleExpertMode}
          title={t('expertTitle')}
        >
          {expertMode ? t('expertOn') : t('expertOff')}
        </button>
      </nav>
    </header>
  );
};

export const App: React.FC = () => {
  return (
    <LanguageProvider>
      <ExpertModeProvider>
        <HashRouter>
          <div className="app-shell">
            <TopNav />
            <main className="main-container">
              <Routes>
                <Route path="/" element={<Dashboard />} />
                <Route path="/calibration" element={<Calibration />} />
                <Route path="/range" element={<RangeTest />} />
                <Route path="/practice" element={<Practice />} />
                <Route path="/analyze" element={<SongAnalyzer />} />
                <Route path="/result/:id" element={<Result />} />
                <Route path="/history" element={<History />} />
                <Route path="/settings" element={<Settings />} />
              </Routes>
            </main>
          </div>
        </HashRouter>
      </ExpertModeProvider>
    </LanguageProvider>
  );
};

export default App;
