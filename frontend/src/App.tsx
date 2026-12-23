import { Suspense, lazy, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import LandingPage from './pages/LandingPage'
import GuidesPage from './pages/GuidesPage'
import GuideDetailPage from './pages/GuideDetailPage'
import ReportPage from './pages/ReportPage'
import { systemTheme, type Theme } from './components/brand'
import Sidebar from './components/Sidebar'
import AskPlaceholder from './pages/AskPlaceholder'
import AskPanel from './features/ask/AskPanel'
import MyAnalysesPage from './pages/MyAnalysesPage'
import SpecialistPage from './pages/SpecialistPage'
import ConflictsPage from './pages/ConflictsPage'
import TrustPage from './pages/TrustPage'
import HelpPage from './pages/HelpPage'
import SettingsPage from './pages/SettingsPage'

// the analysis page carries the map (MapLibre), the heaviest part: it loads only once it is opened
const AnalyzePage = lazy(() => import('./pages/AnalyzePage'))
const MapPage = lazy(() => import('./pages/MapPage'))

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
          <Route path="/guides/:guideId" element={<GuideDetailPage />} />
          <Route path="/report" element={<ReportPage />} />
          <Route path="/about" element={<Navigate to="/trust" replace />} />
          <Route path="/map" element={<Suspense fallback={<div className="o-loading">جاري التحميل…</div>}><MapPage /></Suspense>} />
          <Route path="/ask" element={<AskPlaceholder />} />
          <Route path="/my" element={<MyAnalysesPage />} />
          <Route path="/specialist" element={<SpecialistPage />} />
          <Route path="/conflicts" element={<ConflictsPage />} />
          <Route path="/trust" element={<TrustPage />} />
          <Route path="/help" element={<HelpPage />} />
          <Route path="/settings" element={<SettingsPage theme={theme} setTheme={setTheme} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        {pathname !== '/ask' && <AskPanel />}
      </div>
    </div>
  )
}
