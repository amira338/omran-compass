import type { GuideFeature } from '../../api/envelope'
import { fmt } from './model'

interface Props {
  envelopes: GuideFeature[]
  colorOf: (f: GuideFeature) => string
  hidden: Record<string, boolean>
  onToggle: (key: string) => void
  keyOf: (f: GuideFeature) => string
  onTilt: () => void
}

/** The allowed building envelope of each guide (POST /api/envelope), drawn as extrusions on the map above. */
export default function EnvelopeTab({ envelopes, colorOf, hidden, onToggle, keyOf, onTilt }: Props) {
  if (!envelopes.length) return <div className="o-muted">لا يوجد غلاف محسوب لهذه القطعة.</div>
  return (
    <div className="o-env">
      <div className="o-env-hd">
        <p className="o-muted">الغلاف المسموح لكل دليل على قطعتك. الأخضر هو الغلاف المجمّع من القيم الأشد (استرشادي)؛ أخفِه لتقارن أغلفة الأدلة.
          الدليل الذي لا يحدد ارتفاعًا يظهر مسطحًا.</p>
        <button type="button" className="o-btn ghost sm" onClick={onTilt}>اعرضه بزاوية ثلاثية الأبعاد</button>
      </div>
      <ul className="o-layers">
        {envelopes.map((f) => {
          const p = f.properties, k = keyOf(f)
          return (
            <li key={k} className={hidden[k] ? 'off' : ''}>
              <label>
                <input type="checkbox" checked={!hidden[k]} onChange={() => onToggle(k)} />
                <span className="o-swatch" style={{ background: colorOf(f) }} aria-hidden="true" />
                <b>{p.guide_name}</b>
              </label>
              <div className="o-muted o-small">الارتفاع {p.height_m == null ? 'غير محدد' : `${fmt(p.height_m, 1)} م`} · المساحة القابلة للبناء {fmt(p.footprint_area_m2, 0)} م²</div>
              {p.notes.length > 0 && <ul className="o-small o-muted">{p.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
