"""Re-tag every guide with the fixed land-use vocabulary (app.core.schemas.LAND_TYPES).

The table below is a manual judgement from each guide's title (and, where the title was unclear, its first
pages). It is not produced by a model. Rules:
- residential / commercial / mixed / general are kept exactly as they were: for catalogue guides they decide
  applies_to (scripts/collect_catalog.py), which the parcel analysis uses. Nothing here changes applies_to.
- every other tag of the guide is replaced by the finer tags listed here (the old "services" tag is gone).
- a type with no official guide stays unused (no invented tags).

Writes data/guides/registry.json and data/guides/catalog_manifest.json. Run from backend/:
    .venv\\Scripts\\python.exe -m scripts.retag_land_types
"""
import json
import sys
from pathlib import Path

from app.core.schemas import LAND_TYPES

CORE = ("residential", "commercial", "mixed", "general")

FINE: dict[str, list[str]] = {
    # Wadi Hanifa farm transects and the codes that cover farms
    "RCRC-T2.1-v1.0": ["agricultural"], "RCRC-T2.1-v2.2": ["agricultural"], "RCRC-T2.2-v2.2": ["agricultural"],
    "RCRC-WH-T2.1-2025": ["agricultural"], "RCRC-WH-T2.2-2025": ["agricultural"],
    "RCRC-WH-EXISTING": ["agricultural"], "RCRC-WH-FENCES": ["agricultural"],
    # offices
    "MOMAH-OFFICES-2024": ["offices"],
    # industry, labs, workshops
    "MOMAH-FACTORIES": ["industrial"], "MOMAH-PRO-WORKSHOPS": ["industrial"], "MOMAH-FOOD-LABS": ["industrial"],
    "MOMAH-EQUIP-LABS": ["industrial"], "MOMAH-MATERIAL-LABS": ["industrial"], "MOMAH-COSMETIC-LABS": ["industrial"],
    "MOMAH-CONCRETE-UNIT": ["industrial"], "MOMAH-CHIMNEYS": ["industrial"],
    "MOMAH-BUILDING-MATERIALS": ["industrial"], "MOMAH-BUILDING-MATERIALS-2021": ["industrial"],
    "MOMAH-EQUIP-RENTAL": ["industrial"], "MOMAH-EQUIP-RENTAL-2021": ["industrial"],
    "MOMAH-HEALTH-OIL-PRESSES": ["industrial"], "MOMAH-HEALTH-GRAIN-MILLS": ["industrial"],
    "MOMAH-SOLAR": ["industrial", "utilities"],
    # warehouses
    "MOMAH-WAREHOUSES": ["warehouses"],
    # agriculture and animals
    "MOMAH-NURSERIES": ["agricultural"], "MOMAH-VETERINARY": ["agricultural"], "MOMAH-VET-HOSPITALS-2021": ["agricultural"],
    # education
    "MOMAH-TRAINING": ["education"], "MOMAH-AVIATION-SCHOOLS": ["education"], "MOMAH-PRIVATE-SCHOOLS": ["education"],
    # health and social care
    "MOMAH-PRIVATE-HEALTH": ["health"], "MOMAH-ALT-MEDICINE": ["health"], "MOMAH-SOCIAL-SERVICES": ["health"],
    "MOMAH-SOCIAL-BUILDINGS-2024": ["health"], "MOMAH-HEALTH-SOCIAL-2022": ["health"],
    # religious: cemeteries, washing of the dead
    "MOMAH-CEMETERIES": ["religious"], "MOMAH-MORGUES": ["religious"],
    # public services planning standards: schools, clinics, mosques, parks, civic buildings
    "MOMAH-PLANNING-STANDARDS": ["education", "health", "religious", "government", "recreation"],
    # recreation, parks, sport, culture
    "MOMAH-ZOO": ["recreation"], "MOMAH-RECREATION": ["recreation"], "MOMAH-SPORTS": ["recreation"],
    "MOMAH-CULTURAL": ["recreation"], "MOMAH-BIKE-RENTAL": ["recreation"],
    # tourism and lodging
    "MOMAH-HOSPITALITY": ["tourism"], "MOMAH-TEMP-LODGING": ["tourism"],
    # halls and events
    "MOMAH-EVENT-HALLS": ["events"], "MOMAH-TEMP-EVENTS": ["events"], "MOMAH-TEMP-EVENTS-PROPERTY": ["events"],
    # fuel
    "MOMAH-FUEL-STATIONS": ["fuel"],
    # vehicle services
    "MOMAH-VEHICLE-RENTAL": ["vehicles"], "MOMAH-VEHICLE-SHOWROOMS": ["vehicles"], "MOMAH-VEHICLE-PARKING": ["vehicles"],
    "MOMAH-PAID-PARKING": ["vehicles"], "MOMAH-SPARE-PARTS": ["vehicles"], "MOMAH-VEHICLE-INSPECTION": ["vehicles"],
    "MOMAH-TRANSPORT-CENTERS": ["vehicles"], "MOMAH-AUCTIONS": ["vehicles"], "MOMAH-EV-CHARGING": ["vehicles"],
    "MOMAH-VEHICLE-REPAIR": ["vehicles", "industrial"], "MOMAH-SCRAPYARDS": ["vehicles", "industrial"],
    "RCRC-WH-DRIVETHRU": ["vehicles"],
    # utilities and infrastructure: water, roads, lighting, excavation, public toilets, data centres
    "MOMAH-WATER-SERVICES": ["utilities"], "MOMAH-DATA-CENTERS": ["utilities"], "MOMAH-INFRA-CIVIL": ["utilities"],
    "MOMAH-EXCAVATION-PERMITS": ["utilities"], "MOMAH-PUBLIC-TOILETS": ["utilities"], "SBD-UTILITIES-v1.0": ["utilities"],
    "MOMAH-ROAD-STRUCTURES": ["utilities"], "MOMAH-ROAD-AUDIT": ["utilities"], "MOMAH-STREET-LIGHTING": ["utilities"],
    "MOMAH-ROAD-SPECS": ["utilities"], "MOMAH-ROAD-PARK-CONTRACTS": ["utilities"], "MOMAH-PAVEMENT-EVAL": ["utilities"],
    "MOMAH-UTILITIES-CIVIL": ["utilities"], "MOMAH-ROAD-GEOMETRIC": ["utilities"], "MOMAH-ROAD-QC": ["utilities"],
    # heritage: Najdi architectural style (DASC) and Diriyah Gate submissions
    "DASC-NAJDI-VILLAS": ["heritage"], "DASC-NAJDI-LOWRISE": ["heritage"], "DASC-NAJDI-GUIDELINES": ["heritage"],
    "DGDA-SUBMISSION": ["heritage"],
}


def retag(old: list[str], guide_id: str) -> list[str]:
    keep = [t for t in old if t in CORE]
    tags = set(keep) | set(FINE.get(guide_id, []))
    return [t for t in LAND_TYPES if t in tags]  # vocabulary order


def main() -> None:
    bad = [t for ts in FINE.values() for t in ts if t not in LAND_TYPES]
    if bad:
        sys.exit(f"unknown tags in FINE: {bad}")
    data = Path(__file__).resolve().parents[2] / "data" / "guides"
    reg_path, man_path = data / "registry.json", data / "catalog_manifest.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    man = json.loads(man_path.read_text(encoding="utf-8"))
    ids = {g["guide_id"] for g in reg}
    missing = sorted(set(FINE) - ids)
    if missing:
        sys.exit(f"FINE names guides that are not in the registry: {missing}")
    for g in reg:
        g["land_types"] = retag(g["land_types"], g["guide_id"])
    for g in man["guides"]:
        g["land_types"] = retag(g["land_types"], g["guide_id"])
    reg_path.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    man_path.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"re-tagged {len(reg)} registry guides and {len(man['guides'])} catalogue entries")


if __name__ == "__main__":
    main()
