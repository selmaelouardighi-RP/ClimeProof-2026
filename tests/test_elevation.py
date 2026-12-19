import csv

from climeproof.elevation import add_elevations
from climeproof.pipeline import run, write_outputs
from climeproof.providers.acis import station_ref
from climeproof.schema import Location

from .conftest import FakeHttp

LOC = Location(id="t", latitude=47.4447, longitude=-122.3144)
STATION_META = {"name": "S", "sids": ["USW00024233 6"], "ll": [-122.31442, 47.44467], "elev": 369}


def _epqs(body):
    def handler(method, url, params):
        assert "epqs.nationalmap.gov" in url
        assert (params["x"], params["y"], params["units"]) == ("-122.314400", "47.444700", "Meters")
        return body

    return handler


def test_elevation_is_added_with_provenance(settings):
    [loc] = add_elevations(
        [LOC],
        settings,
        FakeHttp(_epqs({"value": "114.125289917", "rasterId": 136169, "resolution": 1})),
    )
    assert loc.elevation_m == 114.1
    assert loc.elevation_provenance.source == "USGS Elevation Point Query Service"
    assert "1 m" in loc.elevation_provenance.method
    assert LOC.elevation_m is None  # input location not mutated


def test_no_elevation_leaves_location_unchanged(settings):
    for body in ({"value": -1000000}, "Call failed.  [Failed cloud operation: Open]", {}):
        [loc] = add_elevations([LOC], settings, FakeHttp(_epqs(body)))
        assert loc.elevation_m is None and loc.elevation_provenance is None, body


def test_failed_request_does_not_fail(settings):
    def boom(*a):
        raise RuntimeError("service down")

    [loc] = add_elevations([LOC], settings, FakeHttp(boom))
    assert loc.elevation_m is None


def test_station_elevation_diff_is_station_minus_location():
    # 369 ft = 112.5 m
    assert (
        station_ref(LOC.model_copy(update={"elevation_m": 114.1}), STATION_META).elevation_diff_m
        == -1.6
    )
    assert (
        station_ref(LOC.model_copy(update={"elevation_m": 12.5}), STATION_META).elevation_diff_m
        == 100.0
    )
    assert station_ref(LOC, STATION_META).elevation_diff_m is None  # location elevation unknown
    no_elev = {k: v for k, v in STATION_META.items() if k != "elev"}
    assert (
        station_ref(LOC.model_copy(update={"elevation_m": 10.0}), no_elev).elevation_diff_m is None
    )


def test_pipeline_fills_elevation_and_long_csv_column(settings, tmp_path):
    def handler(method, url, payload):
        if "epqs" in url:
            return {"value": "250.0", "rasterId": 1, "resolution": 10}
        return {}

    [rec] = run([LOC], settings, FakeHttp(handler), registry={})
    assert rec.location.elevation_m == 250.0
    paths = write_outputs([rec], tmp_path)
    with paths["long"].open(encoding="utf-8") as f:
        assert "station_elevation_diff_m" in next(csv.reader(f))
