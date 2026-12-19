"""Ground elevation at each location, from the USGS Elevation Point Query Service (EPQS).

EPQS returns the elevation at the exact point from the 3D Elevation Program (3DEP), the
best-available resolution at that spot (often 1 m lidar). Public, no key; covers the 50 states
and territories. Used so station-based metrics can report how much higher or lower their
station is than the location (StationRef.elevation_diff_m).

Docs: https://apps.nationalmap.gov/epqs/

A missing elevation never fails a record: the location's elevation and every station's
elevation_diff_m are then left empty.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from .config import Settings
from .http import CachedHttp
from .schema import Location, Provenance

log = logging.getLogger(__name__)

SOURCE = "usgs_epqs"
NO_DATA_BELOW = -100_000  # EPQS reports "no data" as -1000000


def lookup_elevation(http: CachedHttp, url: str, loc: Location) -> Location:
    """Copy of `loc` with elevation_m and elevation_provenance filled, or unchanged if none."""
    resp = http.get(
        SOURCE,
        url,
        {
            "x": f"{loc.longitude:.6f}",
            "y": f"{loc.latitude:.6f}",
            "units": "Meters",
            "wkid": "4326",
            "includeDate": "false",
        },
    )
    try:
        body = resp.json()
        value = float(body["value"])
    except (ValueError, KeyError, TypeError):
        # Outside 3DEP coverage (e.g. offshore) EPQS answers 200 with a plain-text error.
        log.warning("%s: no USGS elevation (%s)", loc.id, resp.text[:80])
        return loc
    if value <= NO_DATA_BELOW:
        log.warning("%s: USGS elevation is no-data at this point", loc.id)
        return loc
    prov = Provenance(
        source="USGS Elevation Point Query Service",
        dataset="3D Elevation Program (3DEP)",
        dataset_version=f"raster {body.get('rasterId')}",
        retrieved_at=resp.retrieved_at,
        request=resp.request,
        response_sha256=resp.sha256,
        method=f"point elevation, {body.get('resolution')} m source resolution",
    )
    return loc.model_copy(update={"elevation_m": round(value, 1), "elevation_provenance": prov})


def add_elevations(
    locations: list[Location], settings: Settings, http: CachedHttp
) -> list[Location]:
    def _safe(loc: Location) -> Location:
        if loc.elevation_m is not None:
            return loc
        try:
            return lookup_elevation(http, settings.elevation.url, loc)
        except Exception as exc:  # one failed lookup must not sink the batch
            log.warning("%s: elevation lookup failed: %s", loc.id, exc)
            return loc

    with ThreadPoolExecutor(max_workers=max(1, settings.pipeline.workers)) as pool:
        return list(pool.map(_safe, locations))
