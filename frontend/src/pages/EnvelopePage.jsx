import DeckGL from '@deck.gl/react'
import { PolygonLayer } from '@deck.gl/layers'

// Placeholder envelope: sample parcel P-001 extruded to a sample max height.
const SAMPLE = [{
  guide: 'عينة',
  height: 12,
  polygon: [[46.634, 24.65], [46.635, 24.65], [46.635, 24.651], [46.634, 24.651]],
}]

export default function EnvelopePage() {
  const layer = new PolygonLayer({
    id: 'envelope', data: SAMPLE, extruded: true, wireframe: true,
    getPolygon: (d) => d.polygon, getElevation: (d) => d.height,
    getFillColor: [30, 120, 200, 140], getLineColor: [20, 20, 20],
  })
  return (
    <section style={{ position: 'relative', height: '70vh' }}>
      <h2>الغلاف المسموح (عينة)</h2>
      <DeckGL
        initialViewState={{ longitude: 46.6345, latitude: 24.6505, zoom: 17, pitch: 55, bearing: 20 }}
        controller layers={[layer]}
      />
    </section>
  )
}
