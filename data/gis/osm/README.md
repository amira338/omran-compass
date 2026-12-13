# OpenStreetMap data

`riyadh_districts.geojson`: Riyadh district (حي) boundaries, OSM `boundary=administrative` + `admin_level=10`.

Data © OpenStreetMap contributors, available under the Open Database License (ODbL 1.0):
https://www.openstreetmap.org/copyright

Regenerate: `cd backend && python -m scripts.fetch_osm_districts`. Coverage is as complete as OSM itself;
some areas of the city have no district polygon yet.
