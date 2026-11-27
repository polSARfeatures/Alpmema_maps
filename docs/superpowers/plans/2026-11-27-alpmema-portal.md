# Alpmema Results Portal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A static GitHub Pages portal where visitors pick a country and a site, see grassland polygons coloured by one of four results, and click a polygon to see its NDVI time series with the detected management dates marked.

**Architecture:** A one-time Python script (`prepare_data.py`) turns each GeoParquet into a filtered, simplified, WGS84 GeoJSON. It also writes a `sites.json` manifest and a `colormaps.js` with cmcrameri colours. A plain HTML/CSS/JS page uses MapLibre GL JS for the map, Plotly.js for the chart, and marked.js for the side-panel text, all loaded from jsDelivr. There is no build step and no server.

**Tech Stack:** Python 3 (geopandas, pyarrow, cmcrameri, numpy, pytest, playwright); MapLibre GL JS 5.24.1, plotly.js-basic-dist-min 2.35.2, marked 15.0.12.

**Spec:** `docs/superpowers/specs/2026-11-27-alpmema-portal-design.md`

## Where the work happens

The repo lives on Paul's PC (`Alpmema_maps`, connected folder). Build and test in a cloud working copy at `/home/claude/Alpmema_maps`. Stage `data/**` (9 parquets + 9 CSVs) and `README.md` from the device into it. `git init` the cloud copy so the per-task commits below are checkpoints there. In the final task, copy the source files and `web/data/` back to the device and commit there. The cloud container can't reach CDNs or tile servers. Playwright tests therefore serve the three libraries from local npm copies via `page.route` (Task 2) and never assert on basemap tiles.

## Global Constraints

- No frameworks, bundlers, npm in the site, or build step. The site is plain `<script>` tags, and app code is plain JS in `app.js` (+ generated `colormaps.js`).
- Library URLs (exact): `https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/dist/maplibre-gl.js` and `.css`, `https://cdn.jsdelivr.net/npm/plotly.js-basic-dist-min@2.35.2/plotly-basic.min.js`, `https://cdn.jsdelivr.net/npm/marked@15.0.12/marked.min.js`.
- Drop every polygon with `Pred_class == "Insufficient data"`. Simplify at `SIMPLIFY_M = 2` metres in the native UTM CRS, then reproject to EPSG:4326 and round coordinates to 6 decimals.
- Kept properties only: `pol_id, count, integral, bio_ratio, Pred_class, activity, date`.
- Colours: navia for `integral`; navia **reversed** for `bio_ratio`; navia sampled at 6 points for `count` (0–5); batlowS for `Pred_class`. All navia sampling uses the range [0.1, 1.0], because navia's first 10% is near-black and disappears on the satellite basemap.
- Default colour-by is `count`. Categorized views (`count`, `Pred_class`) show a legend. Continuous views (`integral`, `bio_ratio`) show a gradient bar with editable min/max and a reset button.
- Chart: Plotly scatter (markers) of scaled NDVI vs date, with a red dotted vertical line spanning the full plot height at each `date` entry.
- Basemaps: OpenStreetMap standard (`https://tile.openstreetmap.org/{z}/{x}/{y}.png`) and Esri World Imagery (`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}`), each with attribution.
- Readability is a requirement. Each file gets a header comment saying what it is for, and each section of `app.js` gets a short comment explaining *why*, aimed at someone learning web mapping.

## Review Focus

- A clicked polygon whose `pol_id` has no column in the CSV shows "No time series for <pol_id>" in the chart panel instead of throwing (test in Task 5).
- A polygon with an empty `date` list gets a chart with no red lines and no error (test in Task 5).
- Typing min ≥ max (or a non-number) in the colour-scale inputs leaves the previous valid scale in place and marks the input invalid; the map never gets a broken expression (test in Task 4).
- Changing site while a chart is open closes the chart and clears the highlight. If two site loads overlap, only the last selected site ends up on the map (test in Task 3).
- Blank cells in a CSV become gaps (`null`), not zeros (test in Task 5).

---

### Task 1: Data preparation script

**Files:**
- Create: `prepare_data.py`, `requirements.txt` (`geopandas`, `pyarrow`, `cmcrameri`, `pytest`, `playwright`)
- Test: `tests/test_prepare_data.py`
- Generates: `web/data/sites.json`, `web/data/<Country>/<site>.geojson`, `web/data/<Country>/<site>_NDVI.csv`, `colormaps.js`

**Interfaces:**
- Produces:
  - `site_id_from_path(parquet_path: Path) -> str`: filename minus `_management_activities.parquet`.
  - `convert_site(parquet_path: Path, out_dir: Path, tolerance: float = SIMPLIFY_M) -> dict`. Writes `out_dir/<Country>/<site>.geojson` and copies `data/<Country>/timeseries/<site>_NDVI.csv` to `out_dir/<Country>/<site>_NDVI.csv`. Returns `{"id", "geojson": "<Country>/<site>.geojson", "csv": "<Country>/<site>_NDVI.csv", "bbox": [w, s, e, n], "n_polygons": int, "ranges": {"integral": [p2, p98], "bio_ratio": [p2, p98]}}`. Paths are relative to `web/data/`.
  - `build_all(data_dir: Path, out_dir: Path) -> dict`. Converts every `data/*/*_management_activities.parquet`, writes `out_dir/sites.json` as `{"countries": {"<Country>": [entry, ...]}}` (countries and sites sorted by name), and returns it.
  - `write_colormaps(path: Path) -> None`. Writes `const COLORMAPS = {"navia": [11 hex], "count": [6 hex], "pred_class": {"Managed Simple_grassland": "#f19d6b", "Managed Complex_grassland": "#226061"}};`
  - GeoJSON feature properties: `pol_id` (str), `count` (int), `integral` (float, 1 decimal), `bio_ratio` (float, 4 decimals), `Pred_class` (str), `activity` (str), `date` (list of `"YYYY-MM-DD"` strings, `[]` when None).
  - CLI: `python prepare_data.py` runs `build_all(Path("data"), Path("web/data"))` and `write_colormaps(Path("colormaps.js"))`, and prints one line per site: `<Country>/<site>: <n> polygons, <MB> MB`.

- [ ] **Step 1: Set up the working copy.** Stage `data/**` and `README.md` from the device into `/home/claude/Alpmema_maps` (same layout), then `pip install -r requirements.txt --break-system-packages`.

- [ ] **Step 2: Write the failing tests.** The fixture `tiny_data(tmp_path)` builds `data/Testland/T_1_management_activities.parquet`: three square polygons in EPSG:25832 near (600000, 5250000), index `pol_id` = `T_1_0..2`, all 11 original columns. Row 0 is `"Insufficient data"` (count NaN, date None). Row 1 has count 2.0 and date `np.array(['2023-07-09','2023-08-01'])`. Row 2 has count 0.0 and date None. It also writes `data/Testland/timeseries/T_1_NDVI.csv`.

```python
def test_site_id(): assert site_id_from_path(Path("data/A/sites_3_4_management_activities.parquet")) == "sites_3_4"
def test_drops_insufficient(tiny_data): # GeoJSON has 2 features, pol_ids T_1_1, T_1_2
def test_properties_exact(tiny_data):  # keys == {pol_id,count,integral,bio_ratio,Pred_class,activity,date}; T_1_1 date == ["2023-07-09","2023-08-01"], count == 2 (int); T_1_2 date == []
def test_wgs84_and_rounded(tiny_data): # all coords within lon 0..20, lat 40..60; no coord has >6 decimals
def test_simplify_keeps_shape(tiny_data): # polygon area after round-trip back to 25832 within 1% of original
def test_manifest(tiny_data):          # sites.json == {"countries":{"Testland":[{id:"T_1", geojson:"Testland/T_1.geojson", csv:"Testland/T_1_NDVI.csv", ...}]}}; bbox has 4 floats w<e, s<n; csv file copied
def test_colormaps(tmp_path):          # file starts with "const COLORMAPS ="; JSON part parses; len(navia)==11, len(count)==6, all '#rrggbb'
```

- [ ] **Step 3: Run `pytest tests/test_prepare_data.py -v`.** Expected: FAIL (ImportError).

- [ ] **Step 4: Implement `prepare_data.py`.** Constants at the top: `SIMPLIFY_M = 2`, `KEEP = [...]`. For each colour, sample `cm.navia(np.linspace(0.1, 1.0, n))`, converted with `matplotlib.colors.to_hex`.

- [ ] **Step 5: Run the tests.** Expected: all PASS.

- [ ] **Step 6: Run on the real data with `python prepare_data.py`.** Expected: 9 lines. `Austria/AUT_4` shows ~13323 polygons and ≤ 40 MB; `Armenia/site_4` shows 383 polygons. Every CSV is copied.

- [ ] **Step 7: Commit** `prepare_data.py requirements.txt tests/test_prepare_data.py colormaps.js web/data` with the message `feat: data preparation script`.

### Task 2: Page shell — map, basemap toggle, side panel

**Files:**
- Create: `index.html`, `style.css`, `app.js`, `about.md`, `.nojekyll` (empty, so GitHub Pages serves files as-is)
- Test: `tests/conftest.py`, `tests/test_site.py`

**Interfaces:**
- Produces (in `app.js`; all page state lives in one object):
  - `window.app = { map, state, setBasemap, ... }`. Later tasks add their functions to `window.app` so tests can call them.
  - `state = { sites: null, country: null, siteId: null, geojson: null, featuresById: {}, ts: null, colorBy: "count", ranges: {}, selected: null, loadToken: 0 }`
  - `setBasemap(name: "map" | "satellite") -> void`. Toggles visibility of raster layers `basemap-osm` / `basemap-sat`.
  - `app.ready: Promise` resolves after map `load` + `sites.json` + `about.md` are loaded.
  - DOM ids: `#panel` (side text), `#panel-toggle`, `#map`, `#country`, `#site`, `#colorby`, `#basemap`, `#legend`, `#chart-panel`, `#chart`, `#chart-close`, `#chart-msg`.
- `tests/conftest.py` fixtures:
  - `server`: runs `http.server` on a free port, rooted at the repo, and yields the base URL.
  - `page`: a Playwright Chromium page that routes `https://cdn.jsdelivr.net/npm/<pkg>@<ver>/<path>` to `tests/.vendor/node_modules/<pkg>/<path>`. Install once with `npm install --prefix tests/.vendor maplibre-gl@5.24.1 plotly.js-basic-dist-min@2.35.2 marked@15.0.12`, and add `tests/.vendor/` to `.gitignore`. Tile requests are aborted. It navigates to `server + "/index.html"` and awaits `window.app.ready`.

- [ ] **Step 1: Write the failing tests** in `tests/test_site.py`:

```python
def test_loads_without_errors(page): # no console errors; title contains "Alpmema"
def test_panel_shows_about_md(page):  # #panel contains the first heading text of about.md
def test_panel_collapses(page):       # click #panel-toggle -> #panel has class "collapsed"; click again -> not
def test_basemap_toggle(page):        # app.setBasemap("satellite") -> layout visibility basemap-sat=="visible", basemap-osm=="none"; default is map
```

- [ ] **Step 2: Run `pytest tests/test_site.py -v`.** Expected: FAIL (no index.html).

- [ ] **Step 3: Implement** `index.html` (layout from the spec: collapsible left panel, full map, control box top-right with the 4 selects, `#legend` bottom-left, hidden bottom `#chart-panel`), `style.css`, and the map/basemap/panel sections of `app.js`. The map style is an inline object with the two raster sources, so no style URL is needed. `about.md` gets the headings Data, Method, How to read the map, Colour scales, Contact, each with a one-line placeholder for Paul.

- [ ] **Step 4: Run the tests.** Expected: PASS.

- [ ] **Step 5: Commit** with the message `feat: page shell with map, basemaps and side panel`.

### Task 3: Country/site selection and loading

**Files:** Modify `app.js`, `tests/test_site.py`

**Interfaces:**
- Consumes: `sites.json` shape from Task 1, `state` from Task 2.
- Produces:
  - `selectCountry(name: string) -> void` fills `#site`, then calls `selectSite` on the first site.
  - `selectSite(id: string) -> Promise<void>`. Fetches the GeoJSON and CSV in parallel (`web/data/` + manifest paths), and ignores the result if `state.loadToken` changed meanwhile. It sets `state.geojson` and `state.featuresById` (pol_id → properties, taken from the parsed GeoJSON because MapLibre stringifies array properties), sets `state.ts` via `parseCsv`, and updates source `polygons` (layers `polygons-fill`, `polygons-line`, and `polygons-highlight` filtered by `["==", ["get","pol_id"], ""]`). Finally it calls `fitBounds(bbox, {padding: 40})`, closes the chart, and clears the selection.
  - `parseCsv(text: string) -> {dates: string[], series: {[pol_id]: (number|null)[]}}`. Blank or non-numeric cells become `null`. Dates come from column 0 (keep the first 10 chars).
  - On startup it picks the first country and its first site.

- [ ] **Step 1: Write the failing tests:**

```python
def test_country_options(page):      # #country options == ["Armenia","Austria"]
def test_site_options(page):         # select Austria -> #site options == ["AUT_1","AUT_2","AUT_3","AUT_4"]
def test_site_loads(page):           # await app.selectSite("site_4") -> map source "polygons" has 383 features; state.ts.series has key of a feature's pol_id
def test_parse_csv(page):            # app.parseCsv(",A,B\n2023-01-01 00:00:00,0.5,\n2023-01-11,0.6,0.7") == {dates:["2023-01-01","2023-01-11"], series:{A:[0.5,0.6], B:[null,0.7]}}
def test_last_selection_wins(page):  # without awaiting: selectSite("site_1"); await selectSite("site_4") -> state.siteId=="site_4", 383 features
def test_switch_closes_chart(page):  # open chart via app.showChart(<a site_4 pol_id>), then selectSite("site_5") -> #chart-panel hidden, highlight filter pol_id == ""
```

(`test_switch_closes_chart` uses `showChart` from Task 5; mark it `xfail(strict=True)` until then, and remove the mark in Task 5.)

- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement** the functions above.
- [ ] **Step 4: Run the tests.** Expected: PASS (one xfail).
- [ ] **Step 5: Commit** with the message `feat: country and site selection`.

### Task 4: Colouring, legends and adjustable scale

**Files:** Modify `app.js`, `style.css`, `tests/test_site.py`

**Interfaces:**
- Consumes: `COLORMAPS` (Task 1), `ranges` from the manifest entry.
- Produces:
  - `fillColorExpression(attr: string, range?: [number, number]) -> Array`. For `count`: `["match", ["get","count"], 0, c0, …, 5, c5, "#999999"]`. For `Pred_class`: `match` with both classes and fallback `"#999999"`. For `integral`: `["interpolate", ["linear"], ["get","integral"], …stops]`, spreading the 11 navia stops evenly from range[0] to range[1]. For `bio_ratio`: the same with the navia list reversed.
  - `setColorBy(attr: string) -> void` applies the expression to `polygons-fill` and redraws `#legend`.
  - `setRange(attr: string, min: number, max: number) -> boolean`. Returns false (and changes nothing) if not finite or min ≥ max; otherwise stores it in `state.ranges[attr]` and re-applies.
  - `resetRange(attr: string) -> void` restores the manifest p2/p98 range.
  - Legend DOM: categorized → `.legend-item` rows (swatch + label: `0`…`5` for count, class names for Pred_class). Continuous → `.legend-bar` (CSS linear-gradient of the same stops), `input#range-min`, `input#range-max`, `button#range-reset`. An invalid input gets class `invalid`.
  - Selecting a new site resets `state.ranges` to that site's manifest ranges and keeps the current `colorBy`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_default_count(page):            # paint fill-color of polygons-fill [0]=="match"; 6 .legend-item rows labelled 0..5
def test_pred_class_legend(page):        # setColorBy("Pred_class") -> 2 .legend-item with the two class names
def test_integral_expression(page):      # fillColorExpression("integral",[0,100]) starts ["interpolate",["linear"],["get","integral"],0,COLORMAPS.navia[0]] and ends 100, COLORMAPS.navia[10]
def test_bio_ratio_reversed(page):       # fillColorExpression("bio_ratio",[0.9,1])[4] == COLORMAPS.navia[10]
def test_set_range_applies(page):        # setColorBy("integral"); setRange("integral",10,20) True -> paint expression contains 10 and 20; #range-min value "10"
def test_set_range_rejects_bad(page):    # setRange("integral",20,10) False, and setRange("integral",NaN,5) False -> expression unchanged; typing "abc" in #range-min -> class "invalid", expression unchanged
def test_reset_range(page):              # after setRange, click #range-reset -> state.ranges.integral == manifest p2/p98
```

- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement** the functions. The inputs apply on `change`.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** with the message `feat: colour-by modes, legends and adjustable scale`.

### Task 5: Click → NDVI chart with management dates

**Files:** Modify `app.js`, `style.css`, `tests/test_site.py`

**Interfaces:**
- Consumes: `state.ts`, `state.featuresById`.
- Produces:
  - `showChart(polId: string) -> void`. Sets the highlight filter and shows `#chart-panel`. If `state.ts.series[polId]` is missing, it hides `#chart` and sets `#chart-msg` to `No time series for <polId>`. Otherwise it calls `Plotly.react("chart", [{x: dates, y: values, type:"scatter", mode:"markers"}], layout)`. The layout title is `<polId> — <activity> (count <count>)`, the y-axis title is `Scaled NDVI`, and `shapes` holds one line per date: `{type:"line", xref:"x", yref:"paper", x0:d, x1:d, y0:0, y1:1, line:{color:"red", dash:"dot", width:1.5}}`.
  - `closeChart() -> void` hides the panel and resets the highlight filter to `""`.
  - Map `click` on `polygons-fill` → `showChart(feature.properties.pol_id)`. The cursor becomes a pointer on hover. `#chart-close` → `closeChart`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_chart_with_dates(page):    # pick a site_4 pol_id whose featuresById date has 1+ entries; showChart -> #chart .scatterlayer .point count == number of non-null values; layout.shapes length == len(dates); shape line color red, dash "dot"
def test_chart_no_dates(page):      # pol_id with date [] -> chart drawn, layout.shapes length 0, no console error
def test_chart_missing_series(page):# delete app.state.ts.series[id]; showChart(id) -> #chart-msg text == f"No time series for {id}"
def test_click_opens_chart(page):   # map.fire-free: project the centroid of one feature to screen, mouse.click there -> #chart-panel visible, highlight filter == that pol_id
def test_close_chart(page):         # click #chart-close -> panel hidden, highlight filter ""
```

Also remove the xfail mark from `test_switch_closes_chart`.

- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement** the functions.
- [ ] **Step 4: Run `pytest -v`.** Expected: the full suite passes.
- [ ] **Step 5: Commit** with the message `feat: NDVI time-series chart with management dates`.

### Task 6: README, end-to-end check, delivery

**Files:** Modify `README.md`; Create `.gitignore` (`tests/.vendor/`, `__pycache__/`, `.pytest_cache/`)

- [ ] **Step 1: Write `README.md`** for a learner:
  - what the portal is
  - a file-by-file table (role + why it exists)
  - how a page load flows (browser → `index.html` → libraries → `sites.json` → GeoJSON/CSV, no server)
  - updating results (`pip install -r requirements.txt`, `python prepare_data.py`, commit)
  - local preview (`python -m http.server` → http://localhost:8000)
  - enabling Pages (Settings → Pages → Deploy from branch → `main` / root)
  - swapping a colour map (one line in `prepare_data.py`)
  - running the tests
- [ ] **Step 2: Visual check.** Take a Playwright screenshot (deviceScaleFactor 2) of AUT_4 coloured by `integral` with a chart open, look at it, and fix any layout problems. Then measure that a pan/zoom on AUT_4 doesn't hang: `map.zoomIn()` followed by an `idle` event within 5 s.
- [ ] **Step 3: Run `pytest -v`.** Expected: all pass.
- [ ] **Step 4: Deliver to the device.** Copy `prepare_data.py, requirements.txt, index.html, style.css, app.js, colormaps.js, about.md, README.md, .gitignore, .nojekyll, tests/*.py, web/data/**, docs/superpowers/**` into the connected `Alpmema_maps` folder. Ask Paul once for delete permission on that folder (git needs to remove its lock files). Then, in the device shell: `git add -A && git commit` with a summary message and the session's attribution trailer. Don't push; Paul pushes and enables Pages himself.
