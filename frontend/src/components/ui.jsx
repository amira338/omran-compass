export const VERDICT = {
  'متكامل': { cls: 'ok', label: 'متكامل' },
  'يحتاج تفسير من الجهة المختصة': { cls: 'warn', label: 'يحتاج تفسير' },
  'متعارض': { cls: 'bad', label: 'متعارض' },
}

export function VerdictBadge({ verdict }) {
  const v = VERDICT[verdict] ?? { cls: 'plain', label: verdict }
  return <span className={`badge ${v.cls}`} title={verdict}>{v.label}</span>
}

export function VerdictTiles({ counts }) {
  return (
    <div className="tiles">
      {Object.entries(VERDICT).map(([k, v]) => (
        <div key={k} className={`tile ${v.cls}`}><b>{counts[k] ?? 0}</b><span>{v.label}</span></div>
      ))}
    </div>
  )
}

export function Field({ label, children }) {
  return <label className="field">{label}{children}</label>
}

export const PROJECT_TYPES = [['residential', 'سكني'], ['commercial', 'تجاري'], ['mixed', 'مختلط']]
export const typeLabel = (t) => Object.fromEntries(PROJECT_TYPES)[t] ?? t

// Land-use tags of the library, in display order (same keys as backend app/core/schemas.py LAND_TYPES)
export const LAND_TYPES = [
  ['residential', 'سكني'], ['commercial', 'تجاري'], ['mixed', 'مختلط'], ['offices', 'مكاتب'],
  ['industrial', 'صناعي'], ['warehouses', 'مستودعات'], ['agricultural', 'زراعي'], ['education', 'تعليمي'],
  ['health', 'صحي'], ['religious', 'ديني (مساجد ومقابر)'], ['government', 'حكومي'], ['recreation', 'ترفيهي وحدائق'],
  ['tourism', 'سياحي وفندقي'], ['events', 'قاعات ومناسبات'], ['fuel', 'محطات وقود'], ['vehicles', 'خدمات المركبات'],
  ['utilities', 'مرافق وبنية تحتية'], ['heritage', 'تراثي'], ['general', 'عام (كل الأراضي)'],
]
const LAND_LABEL = Object.fromEntries(LAND_TYPES)
const LAND_ORDER = Object.fromEntries(LAND_TYPES.map(([k], i) => [k, i]))
export const landTypeLabel = (t) => LAND_LABEL[t] ?? t
/** a guide's tags in display order */
export const sortLandTypes = (ts = []) => [...ts].sort((a, b) => (LAND_ORDER[a] ?? 99) - (LAND_ORDER[b] ?? 99))

export function ProjectTypeSelect({ value, onChange }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {PROJECT_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  )
}

export function Citation({ c, value, unit }) {
  return (
    <div className="cite" title={c.guide_name}>
      {value !== undefined && (value == null
        ? <span className="cite-val missing">يحتاج إدخال</span>
        : <span className="num cite-val">{value}{unit ? ` ${unit}` : ''}</span>)}
      <span>{c.short_name ?? c.guide_name}</span>
      <span className="muted"> · {c.article} · ص{c.printed_page ?? c.page}</span>
    </div>
  )
}
