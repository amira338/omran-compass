import { NavLink, Route, Routes } from 'react-router-dom'
import AnalyzePage from './pages/AnalyzePage'
import EnvelopePage from './pages/EnvelopePage'
import GuidesPage from './pages/GuidesPage'

export default function App() {
  return (
    <div className="app">
      <header>
        <h1>بوصلة العمران</h1>
        <nav>
          <NavLink to="/">تحليل قطعة أرض</NavLink>
          <NavLink to="/envelope">الغلاف ثلاثي الأبعاد</NavLink>
          <NavLink to="/guides">إدارة الأدلة</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<AnalyzePage />} />
          <Route path="/envelope" element={<EnvelopePage />} />
          <Route path="/guides" element={<GuidesPage />} />
        </Routes>
      </main>
      <footer>التقرير استرشادي ولا يغني عن قرار الجهة المختصة. لا يتم حفظ بيانات المستخدم.</footer>
    </div>
  )
}
