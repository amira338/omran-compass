import type { AnalyzeReport, Finding, Requirement, CheckResponse, CheckResult, CheckSource, ParcelInfo } from '../../api'

/* Everything shown by the agent panel and the results comes from the real API answers
   (/api/parcel/info, /api/analyze, /api/check). Nothing here invents a number. */

export type UiStatus = 'ok' | 'bad' | 'warn' | 'ref'
export const UI_STATUS: Record<UiStatus, string> = {
  ok: 'متوافق', bad: 'مخالف', warn: 'يحتاج تفسير', ref: 'تعارض محال',
}

// the city-wide zone is a synthetic rectangle: it says nothing about which special guide applies
const CITY_ZONE = 'Z-RIYADH'
// who rules when no special-zone guide is involved (same wording as the printed report's limits)
const DEFAULT_AUTHORITY = 'أمانة منطقة الرياض'

export const fmt = (n: number | null | undefined, d = 2) =>
  (n == null ? '—' : n.toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: d }))
export const withUnit = (n: number | null | undefined, unit: string) =>
  (n == null ? '—' : `${fmt(n)}${unit ? ` ${unit}` : ''}`)
export const opWords = (op: string | null | undefined) =>
  (op === '<=' ? 'لا يزيد على' : op === '>=' ? 'لا يقل عن' : 'يساوي')
const opShort = (op: string | null | undefined) => (op === '<=' ? 'كحد أقصى' : op === '>=' ? 'على الأقل' : '')

/** How a failing value misses its limit, in the limit's own direction: a minimum is fallen short of,
 *  a maximum is exceeded. «أقل من الحد الأدنى» / «يتجاوز الحد الأقصى» / «يختلف عن المطلوب» */
export const breachWords = (op: string | null | undefined) =>
  (op === '>=' ? 'أقل من الحد الأدنى' : op === '<=' ? 'يتجاوز الحد الأقصى' : 'يختلف عن المطلوب')

/** «6 م على الأقل» */
export const requiredText = (op: string | null | undefined, v: number | null | undefined, unit: string) =>
  (v == null ? 'مشروط' : `${withUnit(v, unit)} ${opShort(op)}`.trim())

/** The strictest source on one side of a result («<=»: the lowest maximum, «>=»: the highest minimum). */
export const strictest = (r: CheckResult, op: '<=' | '>='): CheckSource | null =>
  r.sources.filter((s) => s.value != null && (s.operator === op || s.operator === '='))
    .sort((a, b) => (op === '<=' ? a.value! - b.value! : b.value! - a.value!))[0] ?? null

/** «50 إلى 75 %» when the guides set both a minimum and a maximum, else the binding limit alone */
export const requiredOf = (r: CheckResult) => {
  const lo = strictest(r, '>='), hi = strictest(r, '<=')
  return lo && hi && lo.value! < hi.value! ? `${fmt(lo.value)} إلى ${withUnit(hi.value, r.unit)}` : requiredText(r.operator, r.limit, r.unit)
}

/** The last part of a long article title: «اشتراطات التطوير - الارتدادات» → «الارتدادات» */
export const shortArticle = (a: string) => {
  const parts = a.split(' - ')
  return parts.length > 1 ? parts[parts.length - 1] : a
}

export const specialZones = (info: ParcelInfo | null) => (info?.zones ?? []).filter((z) => z.zone_id !== CITY_ZONE)

export interface Conflict {
  finding: Finding
  /** the two requirements that cannot be met together (min side, max side) */
  a: Requirement
  b: Requirement
  infeasible: boolean
  authority: string
  unit: string
}

/** Real conflicts: the guides' requirements cannot be met together. The agent refers them, never resolves them. */
export function conflictsOf(report: AnalyzeReport | null, check: CheckResponse | null): Conflict[] {
  if (!report) return []
  return report.findings.filter((f) => f.verdict === 'متعارض').map((f) => {
    const reqs = f.requirements
    const minSide = reqs.find((r) => r.operator === '>=' && r.value === f.allowed_min)
    const maxSide = reqs.find((r) => r.operator === '<=' && r.value === f.allowed_max)
    const infeasible = f.allowed_min != null && f.allowed_max != null && f.allowed_min > f.allowed_max && !!minSide && !!maxSide
    let a = minSide, b = maxSide
    if (!infeasible || !a || !b) {
      a = reqs[0]
      b = reqs.find((r) => r.citation.guide_id !== a!.citation.guide_id) ?? reqs[1] ?? reqs[0]
    }
    const special = reqs.find((r) => r.scope === 'special')
    const unit = check?.results.find((r) => r.metric === f.metric)?.unit ?? (f.metric.endsWith('_m2') ? 'م²' : f.metric.endsWith('_m') ? 'م' : '')
    return { finding: f, a: a!, b: b!, infeasible, authority: special?.issuing_authority ?? DEFAULT_AUTHORITY, unit }
  })
}

export interface Row {
  r: CheckResult
  status: UiStatus
  why: string
  binding: CheckSource | null
  cite: string | null
}

/** One row per checked requirement. A requirement whose guides truly conflict is shown as referred. */
export function rowsOf(check: CheckResponse | null, conflicts: Conflict[]): Row[] {
  if (!check) return []
  const shortName = new Map(check.guides.map((g) => [g.guide_id, g.name]))
  const referred = new Set(conflicts.map((c) => c.finding.metric))
  const order: UiStatus[] = ['ref', 'bad', 'warn', 'ok']
  return check.results.map((r) => {
    const status: UiStatus = r.status === 'compliant' ? 'ok' : r.status === 'conflict' ? 'bad'
      : referred.has(r.metric) ? 'ref' : 'warn'
    const binding = r.sources.find((s) => s.value === r.limit) ?? r.sources[0] ?? null
    const name = (s: CheckSource) => shortName.get(s.guide_id) ?? s.guide_name
    const guides = [...new Set(r.sources.map((s) => s.guide_id))]
    const values = [...new Set(r.sources.map((s) => s.value))]
    let why: string
    if (status === 'ref') why = 'الدليلان لا يمكن الجمع بينهما · أُحيل للجهة المختصة'
    else if (guides.length > 1 && values.length > 1 && binding) {
      const other = r.sources.find((s) => s.guide_id !== binding.guide_id && s.value !== binding.value)
      why = `الأشد: ${name(binding)} (${withUnit(binding.value, r.unit)})` +
        (other ? ` — ${name(other)}: ${withUnit(other.value, r.unit)}` : '')
    } else if (guides.length > 1) why = 'الأدلة متفقة'
    else why = binding ? name(binding) : ''
    if (status === 'bad' && r.margin != null && r.margin < 0) why = `${breachWords(r.operator)} بـ ${withUnit(-r.margin, r.unit)} · ${why}`
    const cite = binding ? `${name(binding)} · ${shortArticle(binding.article)} · ص${binding.printed_page ?? binding.page}` : null
    return { r, status, why, binding, cite }
  }).sort((x, y) => order.indexOf(x.status) - order.indexOf(y.status))
}

export const countsOf = (rows: Row[]) =>
  rows.reduce((a, x) => ({ ...a, [x.status]: a[x.status] + 1 }), { ok: 0, bad: 0, warn: 0, ref: 0 } as Record<UiStatus, number>)

const plural = (n: number, one: string, two: string, many: string) => (n === 1 ? one : n === 2 ? two : `${fmt(n)} ${many}`)

export type StepState = 'done' | 'warn' | 'wait'
export interface Step { key: string; title: string; subs: string[]; state: StepState; ready: boolean }

export interface AgentData {
  info: ParcelInfo | null
  report: AnalyzeReport | null
  check: CheckResponse | null
  /** the check is not asked for while the project form is incomplete */
  checkSkipped: boolean
  conflicts: Conflict[]
  rows: Row[]
}

const requirementsCount = (d: AgentData) => {
  const line = d.report?.audit_trail.find((a) => a.startsWith('عدد الاشتراطات المستخرجة'))
  const m = line?.match(/(\d+)/)
  if (m) return Number(m[1])
  const t = d.check?.trail?.find((x) => x.node === 'applicable_requirements')?.detail.match(/(\d+) اشتراط/)
  return t ? Number(t[1]) : null
}

/** «نص المادة لـ7 من 7 بند» from the check graph's source_quotes node */
const quotesFound = (d: AgentData) => {
  const t = d.check?.trail?.find((x) => x.node === 'source_quotes')?.detail.match(/(\d+) من (\d+)/)
  return t ? { found: Number(t[1]), total: Number(t[2]) } : null
}

/** The six steps of the agent, in the order the agent graph runs them. */
export function stepsOf(d: AgentData): Step[] {
  const { info, report, check } = d
  const zones = specialZones(info)
  const guides = report?.guides ?? []
  const excluded = report?.audit_trail.filter((a) => a.startsWith('استُبعدت')) ?? []
  const nReq = requirementsCount(d)
  const q = quotesFound(d)
  const c = countsOf(d.rows)
  const labels = [...new Set(report?.findings.map((f) => f.label) ?? [])]
  const conflicts = d.conflicts
  const interpret = report?.findings.filter((f) => f.verdict === 'يحتاج تفسير من الجهة المختصة').length ?? 0

  return [
    {
      key: 'locate', ready: !!info, state: 'done', title: 'حدّدت موقع قطعتك',
      subs: info ? [[info.district ? `حي ${info.district.name}` : null, `${fmt(info.area_m2, 0)} م²`,
        zones.length ? `تقع داخل نطاق ${zones.map((z) => z.name).join('، ')}` : 'خارج النطاقات الخاصة'].filter(Boolean).join(' · ')] : [],
    },
    {
      key: 'guides', ready: !!report, state: 'done',
      title: `وجدت ${plural(guides.length, 'دليلًا واحدًا ساريًا', 'دليلين ساريين', 'أدلة سارية')} على أرضك`,
      subs: [guides.map((g) => g.short_name ?? `${g.name} (${g.version})`).join(' · '),
        ...(excluded.length ? [`استبعدت ${plural(excluded.length, 'نسخة ملغاة', 'نسختين ملغاتين', 'نسخ ملغاة')}`] : []),
        ...(report?.newer_versions ?? []).map((n) => `توجد نسخة أحدث، الإصدار ${n.newer_version}، لم تُستخرج اشتراطاتها بعد`)],
    },
    {
      key: 'extract', ready: !!report, state: 'done',
      title: nReq != null ? `استخرجت ${fmt(nReq)} اشتراطًا رقميًا` : 'استخرجت الاشتراطات الرقمية',
      subs: labels.length ? [labels.join('، ')] : [],
    },
    {
      key: 'verify', ready: !!check || d.checkSkipped, state: check || !d.checkSkipped ? 'done' : 'wait',
      title: 'تحققت من نص كل مادة في الدليل',
      subs: q ? [`نص المادة متاح لـ${fmt(q.found)} من ${fmt(q.total)} بند`]
        : d.checkSkipped ? ['يتم بعد إدخال بيانات مشروعك'] : [],
    },
    {
      key: 'compare', ready: !!check || d.checkSkipped, state: check ? 'done' : 'wait',
      title: 'قارنت مشروعك بالأشد من الاشتراطات',
      subs: check ? [`${fmt(c.ok)} متوافق · ${fmt(c.bad)} مخالف · ${fmt(c.warn)} يحتاج تفسير` +
        (c.ref ? ` · ${fmt(c.ref)} تعارض محال` : '')] : d.checkSkipped ? ['أدخل بيانات مشروعك لأقارنه'] : [],
    },
    {
      key: 'refer', ready: !!report, state: conflicts.length ? 'warn' : 'done',
      title: conflicts.length
        ? `${plural(conflicts.length, 'تعارض واحد حقيقي', 'تعارضان حقيقيان', 'تعارضات حقيقية')}، أحلته ولم أحسمه`
        : 'لا يوجد تعارض حقيقي بين الأدلة',
      subs: conflicts.length
        ? [`${conflicts.map((x) => x.finding.label).join('، ')} · إلى ${[...new Set(conflicts.map((x) => x.authority))].join(' و')}`]
        : [interpret ? `${plural(interpret, 'بند واحد يحتاج', 'بندان يحتاجان', 'بنود تحتاج')} تفسيرًا من الجهة المختصة، ولا أحسمه بنفسي` : 'لا أحسم أي تعارض بنفسي'],
    },
  ]
}

/** Running wording of each step (shown while it is the current one). */
export const RUNNING: Record<string, string> = {
  locate: 'أحدد موقع قطعتك', guides: 'أجمع الأدلة السارية على أرضك', extract: 'أستخرج الاشتراطات الرقمية',
  verify: 'أتحقق من نص كل مادة في الدليل', compare: 'أقارن مشروعك بالأشد من الاشتراطات',
  refer: 'أفرز التعارضات وأحيلها للجهة المختصة',
}

/** Text for «انسخ طلب الاستيضاح». */
export function clarificationText(c: Conflict, parcelLabel: string) {
  const side = (r: Requirement) => `- ${r.citation.short_name ?? r.citation.guide_name} (${r.citation.article}، ص${r.citation.printed_page ?? r.citation.page}): ` +
    `${opWords(r.operator)} ${withUnit(r.value, c.unit)}${r.note ? ` — ${r.note}` : ''}`
  return [
    `إلى: ${c.authority}`,
    `الموضوع: طلب استيضاح بشأن «${c.finding.label}»`,
    `القطعة: ${parcelLabel}`,
    '',
    'ورد في الأدلة السارية على القطعة حكمان مختلفان:',
    side(c.a), side(c.b),
    '',
    c.finding.reason,
    '',
    'نرجو إفادتنا بالحكم الواجب التطبيق على هذه القطعة.',
    '(أُعدّ هذا الطلب من تقرير استرشادي لبوصلة العمران.)',
  ].join('\n')
}

/** After the run: the short version of the same steps (all from the same answers). */
export function summaryOf(steps: Step[], d: AgentData): Step[] {
  const by = Object.fromEntries(steps.map((s) => [s.key, s]))
  const nReq = requirementsCount(d)
  const latest = !(d.report?.newer_versions?.length)
  return [
    { ...by.guides, title: `${plural(d.report?.guides.length ?? 0, 'دليل واحد ساري', 'دليلان ساريان', 'أدلة سارية')} على أرضك`,
      subs: [latest ? 'آخر نسخة معتمدة لكل منها' : 'آخر نسخة استُخرجت اشتراطاتها؛ توجد نسخة أحدث لم تُستخرج بعد'] },
    { ...by.extract, title: nReq != null ? `${fmt(nReq)} اشتراطًا، كلها موثقة` : 'الاشتراطات موثقة',
      subs: ['كل اشتراط باسم الدليل ورقم المادة والصفحة', ...by.verify.subs.slice(0, 1)] },
    { ...by.compare, title: d.check ? 'قارنت مشروعك بالأشد' : by.compare.title,
      subs: d.check ? [...by.compare.subs, 'اختلاف الأرقام وحده ليس تعارضًا ما دام مشروعك يحقق الأشد'] : by.compare.subs },
    by.refer,
  ]
}
