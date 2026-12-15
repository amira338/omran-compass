import { Suspense, lazy, useEffect, useState } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import LandingPage from './pages/LandingPage'
import GuidesPage from './pages/GuidesPage'
import ReportPage from './pages/ReportPage'
import AboutPage from './pages/AboutPage'
import { BrandMark, ThemeToggle, systemTheme, type Theme } from './components/brand'

// the analysis page carries the map (MapLibre), the heaviest part: it loads only once it is opened
const AnalyzePage = lazy(() => import('./pages/AnalyzePage'))

const ICONS = {
  analyze: <><path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z" /><path d="M9 3v15M15 6v15" /></>,
  report: <><path d="M6 3h9l4 4v14H6z" /><path d="M14 3v5h5M9 13h7M9 17h5" /></>,
  lib: <><path d="M4 4h5v16H4zM10 4h5v16h-5z" /><path d="M16 5l4 1-3 15-4-1" /></>,
  about: <><circle cx="12" cy="12" r="9" /><path d="M12 11v6M12 7.5v.5" /></>,
}
const NAV: [string, keyof typeof ICONS, string][] = [
  ['/analyze', 'analyze', 'حلّل أرضك'], ['/report', 'report', 'التقرير'],
  ['/guides', 'lib', 'مكتبة الأدلة'], ['/about', 'about', 'عن المنصة'],
]

function Sidebar({ theme, setTheme }: { theme: Theme; setTheme: (t: Theme) => void }) {
  return (
    <aside className="o-side">
      <Link to="/" className="o-brand">
        <BrandMark size={38} />
        <span><b>بوصلة العمران</b><small>وكيل قراءة الأدلة العمرانية</small></span>
      </Link>
      <nav className="o-nav" aria-label="القائمة الرئيسية">
        {NAV.map(([to, icon, label]) => (
          <NavLink key={to} to={to}>
            <svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[icon]}</svg>{label}
          </NavLink>
        ))}
      </nav>
      <div className="o-side-foot"><span>المظهر</span><ThemeToggle theme={theme} onChange={setTheme} /></div>
    </aside>
  )
}

export default function App() {
  const [theme, setTheme] = useState<Theme>(systemTheme)
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  const { pathname } = useLocation()
  const onAnalyze = pathname === '/analyze'
  // the analysis page stays mounted once opened, so going to the report or the library and back keeps
  // the parcel, the project and the results (in this tab's memory only)
  const [analyzeOpened, setAnalyzeOpened] = useState(onAnalyze)
  useEffect(() => { if (onAnalyze) setAnalyzeOpened(true) }, [onAnalyze])

  if (pathname === '/') return <LandingPage theme={theme} setTheme={setTheme} />
  return (
    <div className="o-app">
      <Sidebar theme={theme} setTheme={setTheme} />
      <div className="o-main">
        {analyzeOpened && (
          <div className="o-keep" hidden={!onAnalyze}>
            <Suspense fallback={<div className="o-loading">جاري التحميل…</div>}><AnalyzePage active={onAnalyze} /></Suspense>
          </div>
        )}
        <Routes>
          <Route path="/analyze" element={null} />
          <Route path="/envelope" element={<Navigate to="/analyze" replace />} />
          <Route path="/guides" element={<GuidesPage />} />
          <Route path="/report" element={<ReportPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </div>
  )
}
