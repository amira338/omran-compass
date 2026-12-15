import { Suspense, lazy, useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes } from 'react-router-dom'
import AnalyzePage from './pages/AnalyzePage'
import LandingPage from './pages/LandingPage'
import GuidesPage from './pages/GuidesPage'
import ReportPage from './pages/ReportPage'

// the map (MapLibre) is the heaviest part, so it loads only when its page is opened
const EnvelopePage = lazy(() => import('./pages/EnvelopePage'))

function BrandMark() {
  // compass needle pointing at a land parcel; colors follow the theme tokens
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg width="40" height="40" viewBox="0 0 64 64">
        <circle className="lg-ring" cx="32" cy="32" r="27" strokeWidth="1.8" />
        <path className="lg-ring" d="M32 3V9M32 55V61M3 32H9M55 32H61" strokeWidth="1.8" strokeLinecap="round" />
        <path className="lg-parcel" d="M15 42L30 37.5L34.5 49L19.5 53.5Z" strokeWidth="1.6" strokeLinejoin="round" />
        <path className="lg-ring-a" d="M17.5 47.5L32 43.2" strokeWidth=".9" strokeDasharray="1.6 1.6" />
        <path className="lg-p" d="M27 42L36.7 31.7L31.3 28.3Z" />
        <path className="lg-t" d="M41 19L36.7 31.7L31.3 28.3Z" />
        <circle className="lg-hub" cx="34" cy="30" r="2.4" strokeWidth="1.4" />
      </svg>
    </span>
  )
}

function systemTheme(): 'light' | 'dark' {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

// theme choice lives in memory only (nothing about the user is stored)
function ThemeToggle() {
  const [theme, setTheme] = useState<'light' | 'dark'>(systemTheme)
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  const dark = theme === 'dark'
  return (
    <button type="button" className="theme-toggle" onClick={() => setTheme(dark ? 'light' : 'dark')}
      aria-label={dark ? 'التبديل إلى الوضع الفاتح' : 'التبديل إلى الوضع الداكن'}>
      {dark ? 'الوضع الفاتح' : 'الوضع الداكن'}
    </button>
  )
}

export default function App() {
  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/" className="brand">
          <BrandMark />
          <span>
            <div className="brand-name">بوصلة العمران</div>
            <div className="brand-sub">قراءة موحدة للأدلة والاشتراطات العمرانية</div>
          </span>
        </Link>
        <nav className="tabs">
          <NavLink to="/analyze">تحليل القطعة</NavLink>
          <NavLink to="/envelope">الغلاف ثلاثي الأبعاد</NavLink>
          <NavLink to="/guides">الأدلة والنسخ</NavLink>
        </nav>
        <ThemeToggle />
      </header>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/analyze" element={<AnalyzePage />} />
        <Route path="/envelope" element={<Suspense fallback={null}><EnvelopePage /></Suspense>} />
        <Route path="/guides" element={<GuidesPage />} />
        <Route path="/report" element={<ReportPage />} />
      </Routes>
      <footer className="footnote">النتائج استرشادية ولا تغني عن قرار الجهة المختصة. الوكيل لا يحسم التعارض بل يحيله. لا تُحفظ أي بيانات للمستخدم.</footer>
    </div>
  )
}
