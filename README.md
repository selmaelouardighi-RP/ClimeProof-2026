# ClimeProof Geospatial Pipeline

Given any U.S. address or coordinates, this tool produces a structured profile of its
environmental-hazard exposure using recent data from public datasets. Each metric in the
work-scope schema has a value, status, and provenance. This is all deterministic and repeatable.

---

## Quick start

### Install and setup

Python ≥ 3.11. [uv](https://docs.astral.sh/uv/) is recommended (it gives a lockfile for
reproducible installs); plain `pip` works too.

```bash
uv venv && uv pip install -e ".[dev,wildfire]"
# or, with pip:
python -m venv .venv && .venv/bin/pip install -e ".[dev,wildfire]"   # Windows: .venv\Scripts\pip
```

The `wildfire` extra (icechunk/xarray/zarr) is only needed for the Open Climate Risk fields;
without it those fields come back as `ERROR` with an install hint.

Then create a local `outputs/` folder for results:

```bash
mkdir -p outputs
```

`outputs/` is git-ignored, so it doesn't exist in a fresh clone, and `--out` / `--summary` don't
create missing folders. Keeping results there also keeps them out of git (see
[Data handling](#data-handling)).

Every command has `--help`, e.g. `climeproof profile --help`.

### 1. See what the pipeline covers

```bash
climeproof catalog --implemented    # metrics computed so far, with the provider for each
climeproof catalog                  # every metric in the schema, including NOT_IMPLEMENTED ones
```

### 2. Profile one location

The core command: one address or point in, one full JSON record out.

```bash
# by coordinates, record printed to stdout
climeproof profile --lat 33.4484 --lon -112.0740

# by address (geocoded with the U.S. Census Geocoder)
climeproof profile "350 S 5th St, Minneapolis, MN 55415"

# save the full record, plus the short client summary
climeproof profile --lat 33.4484 --lon -112.0740 --out outputs/phoenix.json --summary outputs/phoenix_summary.json

# rerun from cached responses only, with no network calls
climeproof profile --lat 33.4484 --lon -112.0740 --offline

# ignore the cache and refetch everything, with progress logging
climeproof profile --lat 33.4484 --lon -112.0740 --refresh -v
```

| option | what it does |
|---|---|
| `--out FILE` | write the full record to a file instead of stdout |
| `--summary FILE` | also write the short client summary |
| `--offline` | use cached raw responses only; a missing response becomes an `ERROR` value |
| `--refresh` | ignore the cache and refetch everything |
| `--config FILE` | use a different `pipeline.toml` |
| `-v` | log progress |

`--offline` reproduces a run only on the day it was made: record highs and lows run through
yesterday, so on a later day their request isn't in the cache.

### 3. More commands

**Many locations from a CSV.** Rows need an `id` plus coordinates (`latitude`, `longitude`),
address parts (`street`, `city`, `state`, `zip`) or a one-line `address`; see
`data/inputs/examples/public_landmarks.csv`. Writes the files described under [Output](#output).

```bash
climeproof batch data/inputs/examples/public_landmarks.csv --out-dir outputs/demo
```

`batch` also takes `--offline`, `--refresh`, `--config` and `-v`.

**Client summaries from existing records**, without rerunning anything:

```bash
climeproof summarize outputs/phoenix.json --out outputs/phoenix_summary.json
climeproof summarize outputs/demo/records.jsonl --out outputs/demo/summary.jsonl
```

**Cross-source check** of extreme-heat day counts (PRISM, NRCC grids, Daymet and NOAA Normals)
at one point:

```bash
climeproof compare --lat 33.4484 --lon -112.0740
```

### 4. Tests

```bash
pytest              # offline unit tests (the default)
pytest -m live      # smoke test against the real APIs
ruff check src tests
```

## Output

`batch` writes these files to the output folder:

| file | contents |
|---|---|
| `records.jsonl` | one full record per location (nested provenance), the canonical output |
| `metrics_long.csv` | one row per location × metric, with source/version/station/hash columns |
| `metrics_wide.csv` | one row per location, one column per metric (value, or the status) |
| `summary.jsonl` | one short client-facing summary per location (see below) |
| `unplaced.csv` | rows that could not be geocoded, with the reason (only if any) |

**Client summary.** `summary.jsonl` (or `profile --summary FILE` for one point) is derived from
the full record and adds nothing to it. It drops `NOT_IMPLEMENTED` metrics, keeps `NO_DATA`,
`N/A` and `ERROR` with their note, rounds values for reading, and cuts provenance down to a
source key (listed once under `sources`) plus the station name, id, distance and elevation
difference for station-based metrics. Requests, hashes and retrieval times stay in the full record.
`climeproof summarize FILE` builds summaries from an existing `.json` / `records.jsonl` without
rerunning anything.

Every record contains **every** metric in [`catalog.py`](src/climeproof/catalog.py), in the same
order, so records are directly comparable. Each value has one status:

| status | meaning |
|---|---|
| `OK` | value present, provenance attached |
| `N/A` | hazard does not apply here (e.g. storm surge inland) |
| `NO_DATA` | hazard could apply, but no public dataset covers this location. **A gap the assessment needs to see.** |
| `NOT_IMPLEMENTED` | the pipeline doesn't compute this yet. Development-only; must be zero at handoff |
| `ERROR` | a source failed for this location; `note` says why. Rerun, don't interpret |

## Current coverage

20 of 77 catalog metrics are computed so far. Everything else is emitted as `NOT_IMPLEMENTED`.
`climeproof catalog --implemented` always lists the current set.

**Climate metrics describe the recent climate**: the mean over the most recent 15 complete
calendar years. For a run in 2026 that's **2011–2025**. The window moves forward about 60 days
into each new year (around March 1), once late station reports for the previous year have
arrived. Every value's `period` field states the exact years it used.

Each metric comes from one of two kinds of data:

- **Gridded:** a value at the exact point, read from a continuous grid. There's no station
  distance involved.
- **Station:** measured at a nearby weather station, chosen by the rules in
  [How stations are chosen](#how-stations-are-chosen). Each value records which station it used.

| hazard | metrics | data | source and window |
|---|---|---|---|
| Heat | days ≥ 90 / 100 / 105 °F, cooling degree days, heat-wave events/yr | gridded | PRISM (~4 km) via ACIS GridData, recent 15 yr |
| Heat | trend in ≥ 100 °F days | gridded | PRISM via ACIS, last 30 yr (1996–2025), since a trend needs a longer record |
| Heat | record high | station | ACIS StnData, station's full record **through yesterday** |
| Cold | freeze days (≤ 32 °F), hard-freeze days (≤ 28 °F), days ≤ 0 °F, heating degree days | gridded | PRISM via ACIS, recent 15 yr |
| Cold | record low | station | ACIS StnData, station's full record **through yesterday** |
| Winter storm | annual snowfall, days with snow depth ≥ 1 in | station | ACIS MultiStnData, recent 15 yr |
| Extreme precip | annual precip, days ≥ 1 in, mean annual max 1-day precip | gridded | PRISM via ACIS, recent 15 yr |
| Wildfire | burn probability (≈2011, ≈2047), risk to potential structures | gridded (modelled) | CarbonPlan Open Climate Risk (30 m, CONUS), the latest edition |

PRISM is updated daily (ACIS currently serves data through yesterday). Because only complete
calendar years are averaged, a partial year never skews an annual count.

### How stations are chosen

PRISM has no snow, and record extremes need a long observed record, so these metrics use
GHCN-Daily stations served by ACIS. For each location the pipeline:

1. **Finds every station within 50 km** of the point (great-circle distance). ACIS only accepts a
   rectangular search box, so the pipeline requests a box reaching 60 km in each direction and
   then drops anything farther than 50 km.
2. **Applies each metric's record rule**, then **takes the nearest station that passes**:
   - **Record high / low:** the station's Tmax *and* Tmin records must each span at least 30 years
     and still be reporting in the last complete year. The span is first to last
     observation; gaps inside it aren't checked. Record high and low always come from the same
     station.
   - **Snowfall / snow-depth days:** a year counts only if it has at most 15 missing days, and at
     least 90 % of the recent 15 years (14 of 15) must count. Snowfall and snow depth are checked
     separately, so they can come from different stations.
3. **Returns `NO_DATA`** with a note if no station qualifies, rather than reaching farther.

Station elevation is not part of the rule, so a station can be much higher or lower than the
point. To make that visible, every station records `elevation_diff_m`: the station's elevation
minus the location's, in metres, so a **positive value means the station is higher**. The
location's elevation comes from the USGS Elevation Point Query Service; if it can't be found,
`elevation_diff_m` is left empty. ACIS station metadata can carry legacy coordinates and
elevations, so `distance_km` and `elevation_diff_m` inherit that error.

Each value's provenance records the station's id, name, coordinates, elevation, distance and
elevation difference, and the client summary shows its name, id, distance and elevation
difference. The distances, record length and missing-day limit are set under `[acis]` in
`config/pipeline.toml`, and the 90 % under `periods.min_year_coverage`.

### Data sources

All sources are public and need no API key. How each is queried, and its known limitations:
[docs/sources.md](docs/sources.md).

| source | provides | coverage | used in |
|---|---|---|---|
| ACIS GridData: PRISM daily grid (~4 km) | heat and cold day counts, degree days, precipitation, heat-day trend, heat waves | CONUS | records |
| ACIS StnData / MultiStnData: GHCN-Daily stations | record high and low, snowfall, snow-depth days | stations within 50 km | records |
| [CarbonPlan Open Climate Risk](https://carbonplan.org/research/climate-risk) (30 m) | wildfire burn probability, risk to potential structures | CONUS | records |
| U.S. Census Geocoder | address to coordinates and county FIPS | U.S. | records (location) |
| USGS Elevation Point Query Service (3DEP) | ground elevation at the location, for station elevation differences | U.S. and territories | records (location) |
| NOAA NCEI U.S. Climate Normals 1991–2020 | long-term baseline for heat-day counts | stations within 50 km | `climeproof compare` only |
| NASA/ORNL Daymet V4 (1 km) | independent cross-check of heat-day counts | North America, HI, PR | `climeproof compare` only |

Wildfire values are modelled estimates of burn probability and of risk to a generic structure,
not observations or a building-specific assessment. CarbonPlan's
[FAQ and caveats](https://carbonplan.org/research/climate-risk-faq) explain what the model does
and doesn't capture.

The NOAA Normals are the latest NOAA edition (the next is due around 2031), but they describe a
period centred on ~2005, so they serve only as a long-term reference next to the recent values.
The reasoning behind the first iteration's scope, and what comes next:
[docs/iteration-1-plan.md](docs/iteration-1-plan.md).

## Data windows and traceability

- **Recent by default.** `config/pipeline.toml` sets `periods.recent_years` (15) and
  `periods.trend_years` (30), both ending at the last complete calendar year. A year only counts
  as complete `periods.rollover_lag_days` (60) into the next year, because the sources keep
  revising it: GHCN-Daily station data is replaced by archive-quality data about 45–60 days
  after each month, and PRISM re-models each day for up to 6 months. Records include
  observations up to yesterday. Each record's `run` block states the windows it used
  (`recent_period`, `trend_period`, `records_through`).
- **Traceable values.** Every raw response is cached under `data/cache/<source>/`. Each value's
  provenance carries the request and the response's sha256, so any number can be traced to the
  data it came from.
- **Re-creating an earlier run** (for an audit, say): set `periods.end_year` to that year and rerun.
  Records then stop at the end of that year too.
- **Versioned schema and config.** `schema.SCHEMA_VERSION`, `pipeline.config_version` and the
  config's sha256 are written into every record. Thresholds such as "≥ 100 °F" are part of each
  metric's definition, in `catalog.py`.

## Repository layout

```
config/pipeline.toml          every tunable that can change an output
src/climeproof/
  catalog.py                  the full Section-4 metric schema (implemented or not)
  schema.py                   pydantic models: record, metric value, status, provenance
  http.py                     cached HTTP client (raw-response audit trail)
  geocode.py                  U.S. Census geocoder (single + batch up to 10k rows)
  inputs.py                   bulk CSV loading (coords / address components / one-line address)
  pipeline.py                 orchestration + JSONL/CSV writers
  climate_stats.py            pure statistics (means with coverage, trends, percentiles, runs)
  compare.py                  cross-source QC for heat-day counts
  providers/                  one module per data source
    base.py                   Provider / PointProvider contract
    acis.py                   PRISM grid stats, station records, station snow
    open_climate_risk.py      wildfire (vectorised over the batch)
    ncei_normals.py daymet.py reference / cross-check sources for `compare`
tests/                        offline unit tests (+ `-m live` smoke test)
data/inputs/examples/         public example inputs (civic landmarks only)
docs/                         sources, limitations, plan
```

## Contributing

The git workflow, the checks to run before committing, how to add a source or metric, and when
to bump versions are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Data handling

The pipeline is developed and tested on bulk public inputs only, such as county sets, national
facility datasets and public landmarks. Participating facilities' names, addresses and
coordinates never enter the repository. In-house runs read from `data/inputs/private/` and
write to `outputs/`; both, along with the raw-response cache in `data/cache/`, are git-ignored.
See [CONTRIBUTING.md](CONTRIBUTING.md) for the working rules.
