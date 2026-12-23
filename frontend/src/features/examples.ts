import type { Draft } from './project-form/useProjectInput'

/** Ready examples on the demo parcels (data/gis/sample_parcels.geojson, drawn for the demo).
 *  The labels describe what the real check returns for these exact values (backend on branch v2):
 *  - P-003 lies outside Wadi Hanifa: one guide applies, and this project meets every checked requirement.
 *  - P-002 lies in Wadi Hanifa T5.2: the two guides set a ground-floor level that cannot be met together
 *    (min 0.3 m vs max 0.15 m), a real conflict the agent refers; the 1 m side setback breaks the 2 m rule.
 *  - P-001 (street 20 m) with three floors where T5.2 allows two: a what-if case. */
export interface Example {
  id: string
  parcelId: string
  title: string
  sub: string
  chip: { cls: 'ok' | 'ref' | 'warn'; label: string }
  project: Partial<Draft>
  tab: 'results' | 'whatif'
}

export const EXAMPLES: Example[] = [
  {
    id: 'simple', parcelId: 'P-003', title: 'أرض سكنية خارج وادي حنيفة', sub: 'دليل واحد ساري · حالة بسيطة',
    chip: { cls: 'ok', label: 'متوافقة كلها' }, tab: 'results',
    project: { land_use: 'residential', building_type: 'apartment', building_height_m: '12', floors: '3', setback_front: '6', setback_side: '2',
      setback_rear: '2', built_footprint_m2: '1849', total_floor_area_m2: '', units_count: '6', parking_spaces: '9',
      street_width_m: '', avg_unit_area_m2: '150', ground_floor_level_m: '0.5', has_courtyard: 'no' },
  },
  {
    id: 'wadi', parcelId: 'P-002', title: 'قطعة داخل نطاق وادي حنيفة', sub: 'تداخل دليلين · فيها تعارض حقيقي',
    chip: { cls: 'ref', label: 'تعارض يُحال' }, tab: 'results',
    project: { land_use: 'residential', building_type: 'apartment', building_height_m: '8', floors: '2', setback_front: '8', setback_side: '1',
      setback_rear: '3', built_footprint_m2: '1500', total_floor_area_m2: '3000', units_count: '12', parking_spaces: '24',
      street_width_m: '', avg_unit_area_m2: '150', ground_floor_level_m: '0.5', has_courtyard: 'no' },
  },
  {
    id: 'whatif', parcelId: 'P-001', title: 'عمارة على شارع ٢٠ م', sub: 'ماذا لو خفّضت دورًا؟',
    chip: { cls: 'warn', label: 'تجربة «ماذا لو؟»' }, tab: 'whatif',
    project: { land_use: 'residential', building_type: 'apartment', building_height_m: '12', floors: '3', setback_front: '6', setback_side: '2',
      setback_rear: '2', built_footprint_m2: '1849', total_floor_area_m2: '', units_count: '6', parking_spaces: '12',
      street_width_m: '', avg_unit_area_m2: '150', ground_floor_level_m: '0.1', has_courtyard: 'no' },
  },
]

export const exampleById = (id: string | null) => EXAMPLES.find((e) => e.id === id) ?? null
