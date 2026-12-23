import { Link, NavLink } from 'react-router-dom'
import { BrandMark, ThemeToggle, type Theme } from './brand'
import { specialist, useLocal } from '../features/local/store'

const ICONS = {
  analyze: <><path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z" /><path d="M9 3v15M15 6v15" /></>,
  map: <><circle cx="12" cy="10" r="3" /><path d="M12 21s-7-6.2-7-11a7 7 0 0114 0c0 4.8-7 11-7 11z" /></>,
  ask: <><path d="M4 5h16v11H9l-5 4z" /><path d="M9.5 9a2.5 2.5 0 114 2c-.8.5-1.5 1-1.5 2M12 14.5v.5" /></>,
  mine: <><path d="M6 3h12v18l-6-4-6 4z" /></>,
  specialist: <><circle cx="9" cy="8" r="3.5" /><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6" /><path d="M16 4.5l5 0M16 8h5M18 11.5h3" /></>,
  report: <><path d="M6 3h9l4 4v14H6z" /><path d="M14 3v5h5M9 13h7M9 17h5" /></>,
  lib: <><path d="M4 4h5v16H4zM10 4h5v16h-5z" /><path d="M16 5l4 1-3 15-4-1" /></>,
  conflicts: <><path d="M7 4v16M17 4v16" /><path d="M3 8h8M13 16h8" /><path d="M10 12h4" /></>,
  trust: <><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" /><path d="M8.5 12l2.5 2.5 4.5-5" /></>,
  help: <><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 114 2c-.8.5-1.5 1-1.5 2M12 16.5v.5" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" /></>,
}
type Icon = keyof typeof ICONS
interface Item { to: string; icon: Icon; label: string; badge?: boolean }
const GROUPS: { title?: string; items: Item[] }[] = [
  { items: [
    { to: '/analyze', icon: 'analyze', label: 'حلّل أرضك' },
    { to: '/map', icon: 'map', label: 'استكشف الخريطة' },
    { to: '/ask', icon: 'ask', label: 'اسأل البوصلة' },
  ] },
  { title: 'عملي · محفوظ في جهازك فقط', items: [
    { to: '/my', icon: 'mine', label: 'تحليلاتي' },
    { to: '/specialist', icon: 'specialist', label: 'التواصل مع المختص', badge: true },
    { to: '/report', icon: 'report', label: 'التقرير' },
  ] },
  { title: 'الأدلة', items: [
    { to: '/guides', icon: 'lib', label: 'مكتبة الأدلة' },
    { to: '/conflicts', icon: 'conflicts', label: 'سجل التعارضات' },
  ] },
  { title: 'عن المنصة', items: [
    { to: '/trust', icon: 'trust', label: 'موثوقية الوكيل' },
    { to: '/help', icon: 'help', label: 'دليل المستخدم' },
    { to: '/settings', icon: 'settings', label: 'الإعدادات والخصوصية' },
  ] },
]

export default function Sidebar({ theme, setTheme }: { theme: Theme; setTheme: (t: Theme) => void }) {
  // items still waiting for an answer from the competent authority
  const open = useLocal(() => specialist.list().filter((s) => s.status !== 'replied').length)
  return (
    <aside className="o-side">
      <Link to="/" className="o-brand">
        <BrandMark size={34} />
        <span><b>بوصلة العمران</b><small>وكيل قراءة الأدلة العمرانية</small></span>
      </Link>
      <nav className="o-nav" aria-label="القائمة الرئيسية">
        {GROUPS.map((g, i) => (
          <div key={i} className="o-nav-group">
            {g.title && <div className="o-nav-title">{g.title}</div>}
            {g.items.map((it) => (
              <NavLink key={it.to} to={it.to}>
                <svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[it.icon]}</svg>
                <span>{it.label}</span>
                {it.badge && open > 0 && (
                  <em className="o-nav-badge" aria-label={`${open} بنود مفتوحة`}>{open.toLocaleString('ar-SA-u-nu-latn')}</em>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="o-side-foot"><span>المظهر</span><ThemeToggle theme={theme} onChange={setTheme} /></div>
    </aside>
  )
}
