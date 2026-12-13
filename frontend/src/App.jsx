import { Link, NavLink, Route, Routes } from 'react-router-dom'
import AnalyzePage from './pages/AnalyzePage'
import EnvelopePage from './pages/EnvelopePage'
import GuidesPage from './pages/GuidesPage'

function BrandMark() {
  // compass needle over a parcel grid
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
        <rect x="3" y="3" width="18" height="18" rx="3" stroke="#fff" strokeOpacity=".45" />
        <path d="M12 4 15 12 12 20 9 12Z" fill="#fff" />
        <path d="M12 12 15 12 12 20Z" fill="#e3a07c" />
      </svg>
    </span>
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
