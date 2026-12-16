"""Version state of each guide, for retrieval.

    status      the registry status: verified / collected / unavailable
    superseded  a newer version of the guide is registered (whatever its status)
    in_use      the rule engine uses it: verified, and not replaced by a newer *verified* version

Search by default leaves out superseded versions, except those still in use: the verified older
versions keep serving the citations of the rule engine until their successor is verified.
The registry is the source of truth; the same fields are also written into the chunk metadata
(scripts/build_index.py, scripts/refresh_index_metadata.py) so the index can be inspected on its own.
"""
from app.core.schemas import GuideStatus
from app.ingest.versioning import load_registry


def version_info() -> dict[str, dict]:
    reg = load_registry()
    superseded_any = {g.supersedes for g in reg if g.supersedes}
    superseded_verified = {g.supersedes for g in reg if g.supersedes and g.status == GuideStatus.verified}
    return {
        g.guide_id: {
            "status": g.status.value,
            "superseded": g.guide_id in superseded_any,
            "in_use": g.status == GuideStatus.verified and g.guide_id not in superseded_verified,
        }
        for g in reg
    }


def searchable_guides(info: dict[str, dict] | None = None) -> list[str]:
    """Guides searched by default: current versions, plus superseded versions still in use."""
    info = info if info is not None else version_info()
    return sorted(gid for gid, v in info.items() if not v["superseded"] or v["in_use"])
