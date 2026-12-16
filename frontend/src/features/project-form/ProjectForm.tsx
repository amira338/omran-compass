import type { ReactNode } from 'react'
import { derive, type Courtyard, type NumField, type ProjectInputState } from './useProjectInput'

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

interface ProjectFormProps {
  state: ProjectInputState
  /** parcel area from the API (m²); the fields can be filled before it exists, only the derived figures wait for it */
  parcelArea: number | null | undefined
  /** shown when the values are example values the user should replace */
  exampleNote?: boolean
}

export default function ProjectForm({ state, parcelArea, exampleNote }: ProjectFormProps) {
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
        <NumberInput {...common} field="built_footprint_m2" label="مساحة الدور الأرضي" unit="م²" placeholder="مثال: 250" />
        <NumberInput {...common} field="total_floor_area_m2" label="إجمالي المسطحات" unit="م²"
          placeholder={d.total ? fmt(d.total, 0) : 'اختياري'} hint="اختياري: الأرضي × الأدوار إن تُرك فارغاً" />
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
