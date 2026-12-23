import type { ReactNode } from 'react'
import { derive, type AutoField, type Courtyard, type NumField, type ProjectInputState } from './useProjectInput'

/** How the two areas were filled: computed by the page from the parcel and the setbacks (buildable.ts). */
export interface AutoInfo {
  status: 'ok' | 'zero' | 'needParcel' | 'needSide' | 'needSetbacks'
  approximate: boolean
  /** the guides' own buildable footprint (the dashed outline on the map), for comparison */
  guideFootprint: number | null
}

const LAND_USE_LABEL = { residential: 'سكني', commercial: 'تجاري', mixed: 'مختلط' } as const

const fmt = (n: number | null, digits = 1) =>
  n == null ? '—' : n.toLocaleString('ar-SA-u-nu-latn', { maximumFractionDigits: digits })

interface NumberInputProps {
  state: ProjectInputState
  field: NumField
  label: string
  unit: string
  placeholder?: string
  integer?: boolean
  disabled?: boolean
  hint?: ReactNode
}

function NumberInput({ state, field, label, unit, placeholder, integer, disabled, hint }: NumberInputProps) {
  const error = state.touched[field] ? state.errors[field] : undefined
  const id = `pf-${field}`
  return (
    <div className={`field ${error ? 'has-error' : ''}`}>
      <label htmlFor={id}>{label}</label>
      <div className="unit-input">
        <input id={id} type="text" inputMode={integer ? 'numeric' : 'decimal'} dir="ltr" autoComplete="off"
          placeholder={placeholder} disabled={disabled} value={state.draft[field]}
          aria-invalid={!!error} aria-describedby={error ? `${id}-err` : undefined}
          onChange={(e) => state.set(field, e.target.value)} onBlur={() => state.touch(field)} />
        <span className="unit" aria-hidden="true">{unit}</span>
      </div>
      {error ? <div id={`${id}-err`} className="field-error" role="alert">{error}</div>
        : hint && <div className="muted">{hint}</div>}
    </div>
  )
}

function AutoNote({ state, field, auto, what }: { state: ProjectInputState; field: AutoField; auto?: AutoInfo; what: 'fp' | 'total' }) {
  if (!auto) return null
  if (state.manual[field]) return (
    <div className="pf-auto own">أدخلته بنفسك ·{' '}
      <button type="button" className="o-linkbtn o-small" onClick={() => state.resetAuto(field)}>↺ ارجع للحساب التلقائي</button></div>
  )
  if (what === 'total') return state.draft.total_floor_area_m2
    ? <div className="pf-auto">محسوب تلقائيًا: الأرضي × عدد الأدوار</div>
    : <div className="pf-auto wait">يُحسب بعد إدخال الأرضي وعدد الأدوار</div>
  if (auto.status === 'zero') return <div className="pf-auto bad" role="alert">الارتدادات أكبر من القطعة، فلا تبقى مساحة للبناء. راجع الارتدادات.</div>
  if (auto.status !== 'ok') return <div className="pf-auto wait">{auto.status === 'needParcel' ? 'يُحسب تلقائيًا بعد تحديد القطعة'
    : auto.status === 'needSide' ? 'اختر واجهة القطعة أولًا' : 'يُحسب تلقائيًا بعد إدخال الارتدادات الثلاثة'}</div>
  return <div className="pf-auto">محسوب تلقائيًا · تقدير لأكبر مساحة ممكنة{auto.approximate ? ' · تقريبي لأن شكل القطعة غير منتظم' : ''}</div>
}

interface ProjectFormProps {
  state: ProjectInputState
  /** set by the analysis page: the areas follow the parcel and the setbacks until typed */
  auto?: AutoInfo
  /** parcel area from the API (m²); the fields can be filled before it exists, only the derived figures wait for it */
  parcelArea: number | null | undefined
  /** shown when the values are example values the user should replace */
  exampleNote?: boolean
}

export default function ProjectForm({ state, parcelArea, exampleNote, auto }: ProjectFormProps) {
  const disabled = false // the project can be typed before a parcel is chosen
  const d = derive(state.draft, parcelArea, state.errors)
  const common = { state, disabled }
  return (
    <section className="card stack" aria-labelledby="pf-title">
      <div className="card-title" id="pf-title">
        أبعاد المبنى
        <span className="badge plain">{LAND_USE_LABEL[state.draft.land_use]}</span>
      </div>
      {!parcelArea
        ? <div className="muted">يمكنك إدخال البيانات الآن، ويبدأ التحليل بعد تحديد القطعة. الأرقام الباهتة أمثلة فقط والحقول فارغة.</div>
        : exampleNote && <div className="muted">القيم الحالية مثال للتجربة، عدّلها لتطابق مشروعك.</div>}

      <div className="grid-2">
        <NumberInput {...common} field="building_height_m" label="ارتفاع المبنى" unit="م" placeholder="مثال: 12" />
        <NumberInput {...common} field="floors" label="عدد الأدوار" unit="دور" placeholder="مثال: 3" integer />
      </div>

      <fieldset className="setbacks" disabled={disabled}>
        <legend>الارتدادات</legend>
        <div className="grid-3">
          <NumberInput {...common} field="setback_front" label="أمامي" unit="م" placeholder="مثال: 6" />
          <NumberInput {...common} field="setback_side" label="جانبي" unit="م" placeholder="مثال: 2" />
          <NumberInput {...common} field="setback_rear" label="خلفي" unit="م" placeholder="مثال: 2" />
        </div>
      </fieldset>

      <div className="grid-2">
        <div>
          <NumberInput {...common} field="built_footprint_m2" label="مساحة الدور الأرضي" unit="م²" placeholder="مثال: 250" />
          <AutoNote state={state} field="built_footprint_m2" auto={auto} what="fp" />
          {auto?.guideFootprint != null && (
            <div className="pf-auto wait">حسب الأدلة (الخط المتقطع على الخريطة): حتى {fmt(auto.guideFootprint, 0)} م²</div>
          )}
        </div>
        <div>
          <NumberInput {...common} field="total_floor_area_m2" label="إجمالي المسطحات" unit="م²"
            placeholder={d.total ? fmt(d.total, 0) : 'اختياري'} />
          <AutoNote state={state} field="total_floor_area_m2" auto={auto} what="total" />
        </div>
      </div>

      <div className="grid-2">
        <NumberInput {...common} field="units_count" label="عدد الوحدات" unit="وحدة" placeholder="مثال: 4" integer />
        <NumberInput {...common} field="parking_spaces" label="عدد المواقف" unit="موقف" placeholder="مثال: 6" integer />
      </div>

      <fieldset className="setbacks extra" disabled={disabled}>
        <legend>معلومات إضافية (اختيارية)</legend>
        <div className="muted">تحسم بنودًا تبقى «يحتاج تفسير» بدونها، مثل المواقف ونسبة البناء. عرض الشارع يُدخل مع القطعة.</div>
        <div className="grid-2">
          <NumberInput {...common} field="avg_unit_area_m2" label="متوسط مساحة الوحدة" unit="م²" placeholder="مثال: 120" />
          <NumberInput {...common} field="ground_floor_level_m" label="منسوب الأرضي فوق الرصيف" unit="م" placeholder="مثال: 0.5" />
        </div>
        <div className="grid-2">
          {state.draft.land_use !== 'residential' && (
            <NumberInput {...common} field="activity_area_m2" label={state.draft.land_use === 'mixed' ? 'المساحة التجارية' : 'مساحة النشاط'}
              unit="م²" placeholder="مثال: 200" />
          )}
          <div className="field">
            <label htmlFor="pf-courtyard">فناء داخلي</label>
            <select id="pf-courtyard" value={state.draft.has_courtyard}
              onChange={(e) => state.set('has_courtyard', e.target.value as Courtyard)}>
              <option value="">غير محدد</option><option value="no">لا</option><option value="yes">نعم</option>
            </select>
          </div>
        </div>
      </fieldset>

      <div className="derived" aria-live="polite">
        <div className="derived-head">محسوب تلقائيًا <span className="muted">{parcelArea ? `من مساحة القطعة ${fmt(parcelArea)} م²` : 'بعد تحديد القطعة'}</span></div>
        <dl className="kv">
          <dt>نسبة البناء (التغطية)</dt><dd className="num">{d.coverage == null ? '—' : `${fmt(d.coverage)}%`}</dd>
          <dt>معامل البناء (FAR)</dt><dd className="num">{fmt(d.far, 2)}</dd>
          <dt>إجمالي المسطحات</dt><dd className="num">{d.total == null ? '—' : `${fmt(d.total, 0)} م²`}</dd>
          <dt>مواقف لكل وحدة</dt><dd className="num">{fmt(d.parkingPerUnit, 2)}</dd>
        </dl>
        <div className="muted">هذه أرقام حسابية فقط، ولم تُقارن بعد باشتراطات الأدلة.</div>
      </div>
    </section>
  )
}
