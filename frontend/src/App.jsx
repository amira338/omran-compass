import { useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes } from 'react-router-dom'
import AnalyzePage from './pages/AnalyzePage'
import EnvelopePage from './pages/EnvelopePage'
import GuidesPage from './pages/GuidesPage'

function BrandMark() {
  // compass rose framed by Najdi crenellation triangles; colors follow the theme tokens
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg width="40" height="40" viewBox="0 0 64 64">
        <path className="lg-p" d="M29.1 8.2L32 1.5L34.9 8.2ZM41.4 9.9L47.2 5.6L46.4 12.8ZM51.2 17.6L58.4 16.8L54.1 22.6ZM55.8 29.1L62.5 32L55.8 34.9ZM54.1 41.4L58.4 47.2L51.2 46.4ZM46.4 51.2L47.2 58.4L41.4 54.1ZM34.9 55.8L32 62.5L29.1 55.8ZM22.6 54.1L16.8 58.4L17.6 51.2ZM12.8 46.4L5.6 47.2L9.9 41.4ZM8.2 34.9L1.5 32L8.2 29.1ZM9.9 22.6L5.6 16.7L12.8 17.6ZM17.6 12.8L16.7 5.6L22.6 9.9Z" />
        <circle className="lg-ring" cx="32" cy="32" r="22" strokeWidth="2.5" />
        <circle className="lg-ring" cx="32" cy="32" r="17.5" strokeWidth="1" strokeDasharray="2 2.6" />
        <path className="lg-p" d="M32 13L36 32L28 32Z" />
        <path className="lg-a" d="M32 51L36 32L28 32Z" />
        <path className="lg-a" d="M45 32L32 35L32 29Z" opacity=".55" />
        <path className="lg-a" d="M19 32L32 35L32 29Z" opacity=".55" />
        <circle className="lg-hub" cx="32" cy="32" r="2.6" strokeWidth="1.4" />
      </svg>
    </span>
  )
}

function systemTheme() {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

// theme choice lives in memory only (nothing about the user is stored)
function ThemeToggle() {
  const [theme, setTheme] = useState(systemTheme)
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
          <NavLink to="/" end>تحليل القطعة</NavLink>
          <NavLink to="/envelope">الغلاف ثلاثي الأبعاد</NavLink>
          <NavLink to="/guides">الأدلة والنسخ</NavLink>
        </nav>
        <ThemeToggle />
      </header>
      <Routes>
        <Route path="/" element={<AnalyzePage />} />
        <Route path="/envelope" element={<EnvelopePage />} />
        <Route path="/guides" element={<GuidesPage />} />
      </Routes>
      <footer className="footnote">النتائج استرشادية ولا تغني عن قرار الجهة المختصة. الوكيل لا يحسم التعارض بل يحيله. لا تُحفظ أي بيانات للمستخدم.</footer>
    </div>
  )
}
