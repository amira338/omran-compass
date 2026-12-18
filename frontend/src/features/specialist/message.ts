import type { CheckResult, CheckSource, Requirement } from '../../api'
import { fmt, opWords, withUnit, type Conflict, type Row } from '../agent/model'
import type { ItemKind } from '../local/store'

/* The message for the competent authority is written here, in the browser, from the real results only:
   every statement carries its guide, clause and page. Nothing is sent: the user copies it or prints it. */

const DEFAULT_AUTHORITY = 'أمانة منطقة الرياض'

export interface ParcelFacts {
  label: string
  area_m2: number | null
  zones: string[]
  landUse: string
}

export interface SpecialistDraft {
  kind: ItemKind
  item: string
  authority: string
  message: string
  parcelLabel: string
}

const head = (to: string, subject: string, p: ParcelFacts) => [
  'السلام عليكم ورحمة الله وبركاته،',
  '',
  `إلى: ${to}`,
  `الموضوع: ${subject}`,
  '',
  `القطعة: ${p.label}${p.area_m2 != null ? ` · المساحة ${fmt(p.area_m2, 0)} م²` : ''}`,
  `النطاق: ${p.zones.length ? `داخل ${p.zones.join('، ')}` : 'خارج النطاقات الخاصة'}`,
  `نوع المشروع: ${p.landUse}`,
  '',
]
const tail = [
  '',
  'شاكرين تعاونكم.',
  '(أُعدّ هذا النص من تقرير استرشادي لبوصلة العمران، ولم يُرسل لأي جهة.)',
]

const reqLine = (r: Requirement, unit: string) =>
  `- ${r.citation.short_name ?? r.citation.guide_name} (${r.citation.article}، ص${r.citation.printed_page ?? r.citation.page}): ` +
  `${r.value == null ? 'بلا رقم محدد' : `${opWords(r.operator)} ${withUnit(r.value, unit)}`}${r.note ? ` — ${r.note}` : ''}`

const srcLine = (s: CheckSource, unit: string) =>
  `- ${s.guide_name} (${s.article}، ص${s.printed_page ?? s.page}): ` +
  `${s.value == null ? 'بلا رقم محدد' : `${opWords(s.operator)} ${withUnit(s.value, unit)}`}` +
  `${s.condition ? ` — بشرط: ${s.condition}` : ''}${s.applicability_note ? ` — ${s.applicability_note}` : ''}`

/** Two guides that cannot be met together. */
export function fromConflict(c: Conflict, p: ParcelFacts): SpecialistDraft {
  const message = [
    ...head(c.authority, `استيضاح عن «${c.finding.label}»`, p),
    'ورد في الأدلة السارية على القطعة حكمان مختلفان:',
    reqLine(c.a, c.unit), reqLine(c.b, c.unit),
    '',
    c.finding.reason,
    '',
    `السؤال: ما الحكم الواجب التطبيق على هذه القطعة في «${c.finding.label}»؟`,
    ...tail,
  ].join('\n')
  return { kind: 'conflict', item: c.finding.label, authority: c.authority, message, parcelLabel: p.label }
}

/** A requirement whose application is not certain (condition, scope or missing input). */
export function fromRow(row: Row, p: ParcelFacts): SpecialistDraft {
  const r: CheckResult = row.r
  const authority = row.binding?.issuing_authority ?? r.sources.find((s) => s.issuing_authority)?.issuing_authority ?? DEFAULT_AUTHORITY
  const message = [
    ...head(authority, `استفسار عن «${r.label}»`, p),
    'ورد في الأدلة السارية على القطعة:',
    ...r.sources.map((s) => srcLine(s, r.unit)),
    '',
    ...(r.project_value != null ? [`القيمة في مشروعي: ${withUnit(r.project_value, r.unit)}.`] : []),
    `سبب الاستفسار: ${r.audit}`,
    '',
    `السؤال: هل ينطبق هذا الاشتراط على قطعتي، وما القيمة الواجبة في «${r.label}»؟`,
    ...tail,
  ].join('\n')
  return { kind: 'interpret', item: r.label, authority, message, parcelLabel: p.label }
}

/** «المعلومات غير كافية؟»: a general question listing what is still open. */
export function general(rows: Row[], conflicts: Conflict[], guides: string[], p: ParcelFacts): SpecialistDraft {
  const open = [...conflicts.map((c) => `- ${c.finding.label}: تعارض بين دليلين`),
    ...rows.filter((x) => x.status === 'warn').map((x) => `- ${x.r.label}: يحتاج تفسير`)]
  const message = [
    ...head(DEFAULT_AUTHORITY, 'استفسار عن اشتراطات البناء على قطعة', p),
    `الأدلة السارية على القطعة حسب قراءتي: ${guides.join('، ') || 'لم تُحدد'}.`,
    ...(open.length ? ['', 'البنود التي لم أجد لها حكمًا واضحًا:', ...open] : []),
    '',
    'السؤال: ',
    ...tail,
  ].join('\n')
  return { kind: 'general', item: 'استفسار عام عن القطعة', authority: DEFAULT_AUTHORITY, message, parcelLabel: p.label }
}

/** Official channels; the competent authority from the result is shown next to them. */
export const CHANNELS = [
  { name: 'بلدي: خدمة الاستفسارات العامة', href: 'https://www.balady.gov.sa/ar/services/%D8%AE%D8%AF%D9%85%D8%A9-%D8%A7%D9%84%D8%A7%D8%B3%D8%AA%D9%81%D8%B3%D8%A7%D8%B1%D8%A7%D8%AA-%D8%A7%D9%84%D8%B9%D8%A7%D9%85%D8%A9' },
  { name: 'أمانة منطقة الرياض: الدعم (940)', href: 'https://alriyadh.gov.sa/ar/support' },
]
