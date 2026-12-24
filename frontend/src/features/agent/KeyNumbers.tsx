import type { AnalyzeReport, CheckResponse, CheckResult, Citation, GuideFeature } from '../../api'
import type { ProjectInput } from '../project-form/useProjectInput'
import { fmt, shortArticle, strictest, type Conflict } from './model'

/* «أهم الأرقام لقطعتك»: the governing (stricter) value of each key requirement, taken from the real answers.
   Priority: the value the project was checked against (/api/check, which knows the street width and the
   project), then the analysis of the parcel (/api/analyze), then the envelope's height (/api/envelope).
   No value: «—» with «لا يوجد رقم موثّق». */

interface Tile {
  key: string
  label: string
  value: number | null
  unit: string
  cite: string | null
  sub?: string | null
  uncertain?: boolean
}

const citeOf = (c: Citation | null | undefined) =>
  (c ? `${c.short_name ?? c.guide_name} · ${shortArticle(c.article)} · ص${c.printed_page ?? c.page}` : null)
const citeCheck = (r: CheckResult, value: number) => {
  const s = r.sources.find((x) => x.value === value) ?? r.sources[0]
  return s ? `${s.guide_name} · ${shortArticle(s.article)} · ص${s.printed_page ?? s.page}` : null
}

function governing(metric: string, op: '<=' | '>=', check: CheckResponse | null, report: AnalyzeReport | null) {
  const r = check?.results.find((x) => x.metric === metric)
  // the side the tile is about: «أقصى عدد أدوار» is never the guide's minimum number of floors
  const value = r ? strictest(r, op)?.value ?? r.limit : null
  if (r && value != null) return { value, cite: citeCheck(r, value), uncertain: r.status === 'uncertain' }
  const f = report?.findings.find((x) => x.metric === metric)
  if (f && f.governing_value != null) return { value: f.governing_value, cite: citeOf(f.governing_citation), uncertain: false }
  return { value: null, cite: null, uncertain: !!f }
}

interface Props {
  check: CheckResponse | null
  report: AnalyzeReport | null
  envelopes: GuideFeature[]
  project: ProjectInput | null
  conflicts: Conflict[]
}

export default function KeyNumbers({ check, report, envelopes, project, conflicts }: Props) {
  const combined = envelopes.find((e) => e.properties.kind === 'combined')
  const h = combined?.properties.height_m ?? null
  const hGuide = h != null ? envelopes.find((e) => e.properties.kind === 'guide' && e.properties.height_m === h && !e.properties.height_estimated) : null
  const floors = governing('floors', '<=', check, report)
  const cover = governing('coverage_ratio', '<=', check, report)
  const front = governing('setback_front_m', '>=', check, report)
  const side = governing('setback_side_m', '>=', check, report)
  const rear = governing('setback_rear_m', '>=', check, report)
  const park = governing('parking_per_unit', '>=', check, report)
  const spaces = governing('parking_spaces', '>=', check, report)
  const units = project?.units_count ?? null

  const tiles: Tile[] = [
    { key: 'h', label: 'أقصى ارتفاع', value: h, unit: 'م', cite: combined?.properties.height_estimated ? 'تقدير: 4 م لكل دور'
      : hGuide ? `${hGuide.properties.guide_name} · الغلاف المسموح` : null },
    { key: 'f', label: 'أقصى عدد أدوار', value: floors.value, unit: 'دور', cite: floors.cite, uncertain: floors.uncertain },
    { key: 'c', label: 'نسبة البناء', value: cover.value, unit: '٪', cite: cover.cite, uncertain: cover.uncertain },
    { key: 's', label: 'الارتداد الأمامي', value: front.value, unit: 'م', cite: front.cite, uncertain: front.uncertain,
      sub: `جانبي ${side.value == null ? '—' : `${fmt(side.value)} م`} · خلفي ${rear.value == null ? '—' : `${fmt(rear.value)} م`}` },
    spaces.value != null ? { key: 'p', label: 'مواقف مطلوبة', value: spaces.value, unit: 'موقف', cite: spaces.cite, uncertain: spaces.uncertain }
      : { key: 'p', label: 'مواقف مطلوبة', value: park.value != null && units != null ? park.value * units : park.value,
      unit: park.value != null && units != null ? 'موقف' : 'لكل وحدة', cite: park.cite, uncertain: park.uncertain,
      sub: park.value != null && units != null ? `${fmt(park.value)} لكل وحدة × ${fmt(units)} وحدات` : null },
  ]

  return (
    <section className="o-keys" aria-labelledby="keys-title">
      <h3 className="o-h3" id="keys-title">أهم الأرقام لقطعتك</h3>
      <div className="o-keys-grid">
        {tiles.map((t) => (
          <div key={t.key} className={`o-key ${t.value == null ? 'none' : ''}`}>
            <span className="o-key-l">{t.label}</span>
            <b className="o-key-v">{t.value == null ? '—' : fmt(t.value)}{t.value != null && <small>{t.unit}</small>}</b>
            {t.sub && <span className="o-key-sub">{t.sub}</span>}
            <span className="o-key-c">{t.value == null ? 'لا يوجد رقم موثّق' : t.cite}</span>
            {t.uncertain && t.value != null && <span className="o-chip warn sm"><i />يحتاج تفسير</span>}
          </div>
        ))}
        <div className={`o-key ref ${conflicts.length ? '' : 'zero'}`}>
          <span className="o-key-l">تعارضات محالة</span>
          <b className="o-key-v">{fmt(conflicts.length)}</b>
          <span className="o-key-c">{conflicts.length ? conflicts.map((c) => c.finding.label).join('، ') : 'لا يوجد تعارض حقيقي'}</span>
        </div>
      </div>
    </section>
  )
}
