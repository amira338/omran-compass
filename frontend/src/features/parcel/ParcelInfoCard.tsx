import type { DataQuality, ParcelInfo } from '../../api/parcel'

const QUALITY: Record<DataQuality, { label: string; cls: string }> = {
  official: { label: 'رسمية', cls: 'ok' },
  approximate: { label: 'حدود تقريبية', cls: 'warn' },
  synthetic: { label: 'توضيحية', cls: 'plain' },
  unknown: { label: 'مصدر غير معروف', cls: 'plain' },
}

const fmt = (n: number, digits = 1) => n.toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: digits })

interface Props {
  info: ParcelInfo | null
  loading?: boolean
  error?: string | null
}

/** Spatial facts about the parcel from /api/parcel/info. Shows data quality next to every zone. */
export default function ParcelInfoCard({ info, loading, error }: Props) {
  if (error) return <div className="alert bad">{error}</div>
  if (!info) return loading ? <div className="card muted">جاري تحليل موقع القطعة...</div> : null
  return (
    <section className="card stack" aria-labelledby="pi-title">
      <div className="card-title" id="pi-title">معلومات القطعة</div>
      <dl className="kv">
        <dt>المساحة</dt><dd className="num">{fmt(info.area_m2)} م²</dd>
        <dt>المحيط</dt><dd className="num">{fmt(info.perimeter_m)} م</dd>
        <dt>الحي</dt><dd>{info.district?.name ?? 'غير محدد في OpenStreetMap'}</dd>
      </dl>

      {info.on_boundary && (
        <div className="alert warn-box" role="alert">
          القطعة تقع على حدود نطاق أو أكثر، فجزء منها داخل النطاق وجزء خارجه. قد ينطبق عليها أكثر من دليل،
          ويُحال تحديد الدليل الساري على كل جزء إلى الجهة المختصة.
        </div>
      )}

      <div className="zone-list">
        <div className="muted">النطاقات التي تتقاطع معها القطعة</div>
        {info.zones.length === 0 && <div className="muted">لا تقع القطعة في أي نطاق معروف.</div>}
        {info.zones.map((z) => {
          const q = QUALITY[z.data_quality] ?? QUALITY.unknown
          return (
            <div key={z.zone_id} className="zone-row">
              <div className="zone-head">
                <b>{z.name}</b>
                <span className={`badge ${q.cls}`}>{q.label}</span>
              </div>
              <div className="overlap" aria-label={`نسبة التداخل ${fmt(z.overlap_pct)}%`}>
                <div className="overlap-bar"><span style={{ width: `${Math.min(z.overlap_pct, 100)}%` }} /></div>
                <span className="num">{fmt(z.overlap_pct)}% · {fmt(z.overlap_m2, 0)} م²</span>
              </div>
              {z.guides.length > 0 && (
                <div className="muted">
                  الأدلة: {z.guides.map((g) => (g.name.includes(g.version) ? g.name : `${g.name} (${g.version})`)).join('، ')}
                </div>
              )}
            </div>
          )
        })}
      </div>
      <div className="muted">محسوبة بنظام الإحداثيات EPSG:32638. القطعة لا تُحفظ.</div>
    </section>
  )
}
