import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import type { CheckResult, CheckStatus, DataQuality } from '../api'
import { STATUS } from '../features/results/status'
import { opWords, requiredOf, shortArticle, strictest, withUnit } from '../features/agent/model'
import { getReport, type ReportData } from '../features/report/reportStore'

const ORDER: CheckStatus[] = ['conflict', 'uncertain', 'compliant']
const NODE_AR: Record<string, string> = {
  locate_parcel: 'تحديد موقع القطعة', applicable_requirements: 'الأدلة والاشتراطات السارية',
  compliance_check: 'الفحص بالقواعد الثابتة', source_quotes: 'نصوص المواد', explain: 'الشرح', assemble: 'تجميع التقرير',
}
const QUALITY: Record<DataQuality, string> = {
  official: 'رسمية', approximate: 'حدود تقريبية', synthetic: 'توضيحية', unknown: 'مصدر غير معروف',
}
const LAND_USE: Record<string, string> = { residential: 'سكني', commercial: 'تجاري', mixed: 'مختلط' }

const num = (n: number | null | undefined, d = 2) =>
  (n == null ? '—' : n.toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: d }))
const unitOf = (v: number | null | undefined, unit: string) => (v == null ? 'غير مدخلة' : `${num(v)}${unit ? ` ${unit}` : ''}`)
const limitWords = (op: string | null, v: number | null, unit: string) =>
  (v == null ? 'مشروط' : `${op === '<=' ? 'لا يزيد على' : op === '>=' ? 'لا يقل عن' : 'يساوي'} ${unitOf(v, unit)}`)
const dateAr = (iso: string) => new Date(iso).toLocaleString('ar-SA-u-nu-latn-ca-gregory',
  { dateStyle: 'long', timeStyle: 'short' })
const timeAr = (iso: string) => new Date(iso).toLocaleTimeString('ar-SA-u-nu-latn', { hour: '2-digit', minute: '2-digit', second: '2-digit' })

/** /report opened directly: the last report of this tab, if any. */
export default function ReportPage() {
  const data = getReport()
  if (!data) {
    return (
      <div className="o-page">
        <header className="o-top"><h1 className="o-crumb">التقرير</h1></header>
        <div className="o-page-body o-narrow">
          <div className="o-card o-pad o-empty-report">
            <h2 className="o-h2">لا يوجد تقرير بعد</h2>
            <p className="o-muted">التقرير يُبنى من آخر تحليل في هذه الصفحة ولا يُحفظ. حلّل أرضك مع بيانات مشروعك، ثم افتح التقرير.</p>
            <Link className="o-btn" to="/analyze">حلّل أرضك ←</Link>
          </div>
        </div>
      </div>
    )
  }
  return <ReportView data={data} />
}

/** Printable report of the last check (A4, RTL). Built from this tab's memory; nothing is stored.
 * Shown in place over the analysis page (onBack returns to it with everything kept), or at /report. */
export function ReportView({ data, onBack }: { data: ReportData; onBack?: () => void }) {
  useEffect(() => {
    const t = document.title
    document.title = 'تقرير بوصلة العمران'
    window.scrollTo(0, 0)
    return () => { document.title = t }
  }, [])

  const { check, project: p, info } = data
  const conflicts = data.conflicts ?? []
  const referred = new Set(conflicts.map((c) => c.finding.metric))
  const results = [...check.results].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status))
  const usedLlm = results.some((r) => r.explanation?.source === 'llm')

  return (
    <div className="o-page">
      <header className="o-top no-print">
        <h1 className="o-crumb">التقرير</h1>
        <span className="o-muted">{data.parcelLabel}</span>
        <span className="o-push" />
        {onBack ? <button type="button" className="o-btn ghost" onClick={onBack}>رجوع إلى التحليل</button>
          : <Link className="o-btn ghost" to="/analyze">رجوع إلى التحليل</Link>}
        <button type="button" className="o-btn" onClick={() => window.print()}>تصدير PDF</button>
      </header>
    <div className="page report">
      <p className="o-muted no-print o-mb">اختر «حفظ بصيغة PDF» في نافذة الطباعة.</p>

      <article className="report-sheet">
        <header className="report-head">
          <div>
            <div className="report-brand">بوصلة العمران</div>
            <div className="muted">تقرير فحص مشروع مقابل الأدلة العمرانية السارية</div>
          </div>
          <div className="report-meta">
            <div>{data.parcelLabel}</div>
            <div className="muted">{dateAr(check.generated_at ?? data.createdAt)}</div>
          </div>
        </header>
        <div className="report-warning">تقرير استرشادي وليس قرارًا رسميًا. لا يحسم التعارض بين الأدلة بل يحيله للجهة المختصة، ولا تُحفظ أي بيانات.</div>

        <section className="report-section report-grid">
          <div>
            <h2>القطعة</h2>
            <dl className="kv">
              <dt>المساحة</dt><dd>{num(info?.area_m2 ?? check.parcel_info.area_m2, 1)} م²</dd>
              <dt>المحيط</dt><dd>{info ? `${num(info.perimeter_m, 1)} م` : '—'}</dd>
              <dt>الحي</dt><dd>{info?.district?.name ?? 'غير محدد في OpenStreetMap'}</dd>
            </dl>
            <h3>النطاقات</h3>
            {(info?.zones ?? check.parcel_info.zones).length === 0 && <p className="muted">لا تقع القطعة في نطاق خاص.</p>}
            <ul className="report-zones">
              {(info?.zones ?? check.parcel_info.zones).map((z) => (
                <li key={z.zone_id}>{z.name} — تداخل {num(z.overlap_pct, 1)}%
                  <span className={`badge ${z.data_quality === 'official' ? 'ok' : z.data_quality === 'approximate' ? 'warn' : 'plain'}`}>
                    {QUALITY[z.data_quality] ?? QUALITY.unknown}</span></li>
              ))}
            </ul>
          </div>
          {data.mapImage
            ? <figure className="report-map"><img src={data.mapImage} alt="لقطة من الخريطة ثلاثية الأبعاد للقطعة والأغلفة" />
                <figcaption className="muted">لقطة من العرض ثلاثي الأبعاد (استرشادية). صور: Esri, Maxar · © OpenStreetMap</figcaption></figure>
            : <div className="muted report-map">لم تتوفر لقطة للخريطة.</div>}
        </section>

        <section className="report-section">
          <h2>بيانات المشروع</h2>
          <dl className="kv report-inputs">
            <dt>نوع المشروع</dt><dd>{LAND_USE[p.land_use] ?? p.land_use}{p.building_type ? ` · ${p.building_type === 'villa' ? 'فيلا' : 'عمارة'}` : ''}</dd>
            <dt>الارتفاع</dt><dd>{num(p.building_height_m)} م</dd>
            <dt>عدد الأدوار</dt><dd>{num(p.floors)}</dd>
            <dt>الارتدادات (أمامي/جانبي/خلفي)</dt><dd>{num(p.setbacks_m.front)} / {num(p.setbacks_m.side)} / {num(p.setbacks_m.rear)} م</dd>
            <dt>مساحة الدور الأرضي</dt><dd>{num(p.built_footprint_m2)} م²</dd>
            <dt>إجمالي المسطحات</dt><dd>{p.total_floor_area_m2 ? `${num(p.total_floor_area_m2)} م²` : '—'}</dd>
            <dt>عدد الوحدات / المواقف</dt><dd>{num(p.units_count)} / {num(p.parking_spaces)}</dd>
            {p.street_width_m != null && <><dt>عرض الشارع</dt><dd>{num(p.street_width_m)} م</dd></>}
            {p.ground_floor_level_m != null && <><dt>منسوب الدور الأرضي</dt><dd>{num(p.ground_floor_level_m)} م</dd></>}
            {p.has_courtyard != null && <><dt>فناء داخلي</dt><dd>{p.has_courtyard ? 'نعم' : 'لا'}</dd></>}
          </dl>
        </section>

        <section className="report-section">
          <h2>الملخص</h2>
          <div className="report-tiles">
            {(['compliant', 'conflict', 'uncertain'] as const).map((k) => {
              const n = check.results.filter((r) => r.status === k && !(k === 'uncertain' && referred.has(r.metric))).length
              return <div key={k} className={`tile ${STATUS[k].cls}`}><b>{n}</b><span>{STATUS[k].icon} {STATUS[k].label}</span></div>
            })}
            <div className="tile ref"><b>{check.results.filter((r) => r.status === 'uncertain' && referred.has(r.metric)).length}</b><span>≠ تعارض محال</span></div>
          </div>
          <p className="muted">الأدلة السارية: {check.guides.map((g) => `${g.name} (${g.version})`).join('، ')}</p>
        </section>

        {conflicts.length > 0 && (
          <section className="report-section">
            <h2>تعارضات بين الأدلة أُحيلت للجهة المختصة</h2>
            {conflicts.map((c) => (
              <div key={c.finding.metric} className="report-row ref">
                <div className="report-row-head"><b>{c.finding.label}</b><span className="status ref"><span aria-hidden="true">≠</span> تعارض محال</span></div>
                <ul className="report-sources report-conf">
                  {[c.a, c.b].map((r, i) => (
                    <li key={i}><b>{r.citation.short_name ?? r.citation.guide_name}</b>: {opWords(r.operator)} {withUnit(r.value, c.unit)}
                      {' · '}{shortArticle(r.citation.article)} · ص{r.citation.printed_page ?? r.citation.page}</li>
                  ))}
                </ul>
                <p className="report-explain">{c.finding.reason}</p>
                <p className="report-explain"><b>الجهة المختصة:</b> {c.authority}. الوكيل لم يحسم هذا التعارض.</p>
              </div>
            ))}
          </section>
        )}

        <section className="report-section">
          <h2>نتائج الفحص</h2>
          {results.map((r) => <ReportRow key={r.metric} r={r} referred={referred.has(r.metric) && r.status === 'uncertain'} />)}
          {check.not_covered.length > 0 && (
            <p className="muted">لم تُفحص لعدم وجود اشتراط موثق: {check.not_covered.map((m) => m.label).join('، ')}.</p>
          )}
        </section>

        <section className="report-section page-break">
          <h2>سجل التدقيق</h2>
          {(data.auditTrail ?? []).length > 0 && <>
            <h3>خطوات الوكيل: الأدلة السارية والتعارضات</h3>
            <ol className="report-trail">{data.auditTrail!.map((a, i) => <li key={i}>{a}</li>)}</ol>
            <h3>فحص المشروع بالقواعد الثابتة</h3>
          </>}
          <ol className="report-trail">
            {(check.trail ?? []).map((t, i) => (
              <li key={i}><b>{NODE_AR[t.node] ?? t.node}</b> <span className="muted">{timeAr(t.at)}</span><div>{t.detail}</div></li>
            ))}
          </ol>
          <p><b>مصدر الشرح:</b> {usedLlm ? 'شرح آلي لبعض البنود (فُحص أنه لا يغيّر الحكم ولا يضيف أرقامًا)، والباقي من قوالب ثابتة.' : 'قوالب ثابتة.'}</p>
          {check.data_versions && (
            <p className="muted"><b>نسخ جداول القواعد:</b> {check.data_versions.map((d) => `${d.file} (${d.sha256})`).join('، ')}</p>
          )}
          {check.notes.length > 0 && <ul className="muted">{check.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
        </section>

        <section className="report-section report-limits">
          <h2>حدود البيانات</h2>
          <ul>
            <li>حدود نطاقات وادي حنيفة في هذا الإصدار تقريبية وليست الطبقة الرسمية، والقطع التجريبية مرسومة للتوضيح.</li>
            <li>الاشتراطات المفحوصة هي ما تحقق منه يدويًا من صفحات الأدلة فقط (دليل الوزارة للمباني السكنية 2024 والكود العمراني لوادي حنيفة T5.2)، وبعض البنود الأخرى لم تُفحص.</li>
            <li>بعض ملفات PDF خطوطها تالفة، فنص المادة المقتبس قد يكون مشوّهًا؛ المرجع هو الصفحة في الملف الرسمي.</li>
            <li>اشتراطات قطع الزوايا وحالات الاستثناء غير ممثلة.</li>
            <li>الحكم النهائي للجهة المختصة: أمانة منطقة الرياض، والهيئة الملكية لمدينة الرياض في نطاقاتها.</li>
          </ul>
        </section>

        <footer className="report-foot">بوصلة العمران · تقرير استرشادي وليس قرارًا رسميًا</footer>
      </article>
    </div>
    </div>
  )
}

function ReportRow({ r, referred }: { r: CheckResult; referred?: boolean }) {
  const s = referred ? { cls: 'ref', icon: '≠', label: 'تعارض محال' } : STATUS[r.status]
  const src = r.sources.find((x) => x.value === r.limit) ?? r.sources[0]
  // two records of one guide often cite the same clause and page: list each citation once
  const cites = r.sources.filter((x, i, all) =>
    all.findIndex((y) => y.guide_id === x.guide_id && y.article === x.article && y.page === x.page) === i)
  return (
    <div className={`report-row ${s.cls}`}>
      <div className="report-row-head">
        <b>{r.label}</b>
        <span className={`status ${s.cls}`}><span aria-hidden="true">{s.icon}</span> {s.label}</span>
      </div>
      <div className="report-row-values">
        <span>قيمة مشروعك: <b>{unitOf(r.project_value, r.unit)}</b></span>
        <span>الحد: <b>{strictest(r, '>=') && strictest(r, '<=') ? requiredOf(r) : limitWords(r.operator, r.limit, r.unit)}</b></span>
        {r.margin != null && <span>{r.margin < 0 ? 'تجاوز' : 'الهامش'}: <b>{unitOf(Math.abs(r.margin), r.unit)}</b></span>}
      </div>
      <ul className="report-sources">
        {cites.map((x, i) => (
          <li key={i}>{x.guide_name}{x.version && !x.guide_name.includes(x.version) ? ` · النسخة ${x.version}` : ''} · {x.article} · ص{x.printed_page ?? x.page}
            {x.url && <> · <a href={`${x.url}#page=${x.page}`}>{x.url}</a></>}</li>
        ))}
      </ul>
      {r.quote && src && (
        r.quote.text_quality === 'garbled'
          ? <p className="muted">نص الصفحة في ملف PDF مشوّه (خط تالف)؛ راجع ص{src.printed_page ?? r.quote.page} في الملف الرسمي.</p>
          : <blockquote className="report-quote">{r.quote.text}</blockquote>
      )}
      {r.explanation && <p className="report-explain">{r.explanation.text} <span className="muted">({r.explanation.source_ar})</span></p>}
    </div>
  )
}
