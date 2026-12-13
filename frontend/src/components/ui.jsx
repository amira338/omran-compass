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
