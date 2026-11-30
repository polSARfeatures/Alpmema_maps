# Portal Tweaks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a colour-map selector, an opacity slider, hover labels, per-site count categories, and activity in place of Pred_class.

**Architecture:** `prepare_data.py` pre-samples every cmcrameri sequential map into `colormaps.js` and drops `Pred_class` from the GeoJSON. `app.js` gets new state fields (`cmap`, `countMax`, `opacity`) and reads colours from the selected map. There are no new libraries.

**Tech Stack:** unchanged (Python + geopandas/cmcrameri; MapLibre 5.24.1, Plotly basic 2.35.2, marked 15.0.12; pytest + Playwright).

**Spec:** `docs/superpowers/specs/2026-11-30-portal-tweaks-design.md` (builds on `2026-11-27-alpmema-portal-design.md`)

## Where the work happens

Cloud copy `/home/claude/Alpmema_maps`, branch `work`. Its tree equals the device's `main` at `25c2bf7`, which has been pushed; Paul made no edits. Add the new spec and this plan to the cloud copy first. When done, copy the changed files to the device and commit on `main`. Paul pushes.

## Global Constraints

- Sequential maps offered (exact list, in this order): acton, bamako, batlow, batlowK, batlowW, bilbao, buda, davos, devon, glasgow, grayC, hawaii, imola, lajolla, lapaz, lipari, navia, naviaW, nuuk, oslo, tokyo, turku. Default `lipari`.
- Each map has 11 stops sampled over [0.05, 0.95].
- Activity order (low → high): `No activity`, `Diffuse management`, `Intense management`. Any other value gets `#999999`.
- bio_ratio stays reversed. Missing values stay `#999999` / "No data".
- Opacity: slider 0–100, default 80, fill only. Outline and highlight are unaffected.
- Hover text: `<pol_id> · <attr> <value>`. integral uses 1 decimal, bio_ratio 4, count and activity are shown as-is, and `null` becomes `no data`.
- Keep the code learner-readable: comment each new section of `app.js`.

## Review Focus

- A site where every count is 0 gets one legend row ("0") and no division by zero (test in Task 2).
- At opacity 0, clicking a field still opens its chart (test in Task 3).
- Changing the colour map keeps a custom continuous range the user typed (test in Task 2).
- Hovering a field whose value is missing shows "no data", not "null" or "NaN" (test in Task 3).
- Switching colour-by while hovering updates the label to the new attribute on the next mouse move; no stale label stays on screen after the mouse leaves (test in Task 3).

---

### Task 1: Data — all sequential colour maps, activity instead of Pred_class

**Files:** Modify `prepare_data.py`, `tests/test_prepare_data.py`. Regenerate `colormaps.js` and `web/data/**`.

**Interfaces:**
- Produces: `colormaps.js` → `const COLORMAPS = {"default": "lipari", "activity_order": [3 names], "maps": {"<name>": [11 hex], ...}};` with the 22 maps in the Global Constraints order.
- GeoJSON properties: `pol_id, count, integral, bio_ratio, activity, date` (no `Pred_class`).
- `SEQUENTIAL_MAPS` (list) and `CMAP_RANGE = (0.05, 0.95)` constants.

- [ ] **Step 1: Update the tests.** `test_properties_exact` expects the new key set (without Pred_class). `test_colormaps` asserts `list(cm["maps"]) == SEQUENTIAL_MAPS`, every list has 11 `#rrggbb` entries, `cm["default"] == "lipari"` and `cm["activity_order"] == ["No activity", "Diffuse management", "Intense management"]`.
- [ ] **Step 2: Run `python -m pytest tests/test_prepare_data.py -q`.** Expected: 2 FAIL.
- [ ] **Step 3: Implement.** Remove `PRED_CLASS_COLOURS` and `NAVIA_RANGE`.
- [ ] **Step 4: Run the tests.** Expected: PASS. Run `python prepare_data.py`. Expected: the same 9 sites and polygon counts.
- [ ] **Step 5: Commit** with the message `feat: all cmcrameri sequential maps; activity replaces Pred_class in data`. The site tests are red until Task 2.

### Task 2: Colours — map selector, per-site count, activity

**Files:** Modify `index.html` (colour-by option `activity` replaces `Pred_class`; new `<select id="colormap">`), `app.js`, `tests/test_site.py`.

**Interfaces:**
- Consumes: COLORMAPS from Task 1.
- Produces (on `window.app`):
  - `state.cmap` (default `COLORMAPS.default`) and `state.countMax` (max non-null `count` in the loaded site, 0 if none).
  - `stops() -> string[]` returns the selected map's 11 colours.
  - `categoryColors(n: number) -> string[]` returns n colours picked from `stops()` at indices `Math.round(i * 10 / (n - 1))`; `n === 1` gives `[stops()[0]]`.
  - `fillColorExpression(attr, range)` (same signature). count: match 0..countMax using `categoryColors(countMax + 1)`. activity: match on `activity_order` using `categoryColors(3)`. integral/bio_ratio: as before, but with `stops()`.
  - `setColormap(name: string) -> void` updates `state.cmap` and the `#colormap` value, re-applies colours, keeps `state.ranges`.
  - TITLES: `activity: "Management activity"`. `#colormap` options list every key of `COLORMAPS.maps`.

- [ ] **Step 1: Update and add tests.** Replace Pred_class tests with activity tests. Uses of `COLORMAPS.navia` become `app.stops()`.

```python
def test_activity_legend(page):          # setColorBy("activity") -> legend labels == activity_order; expr[0]=="match"
def test_count_legend_per_site(page):    # site_4 (max 2) -> labels ["0","1","2"]; AUT_4 (max 5) -> "0".."5"; last colour == stops()[10]
def test_count_all_zero(page):           # set every feature's count to 0 via app.state + re-apply (state.countMax=0; setColorBy("count")) -> labels ["0"], no console error
def test_colormap_options(page):         # #colormap options == Object.keys(COLORMAPS.maps); default value "lipari"
def test_colormap_switch(page):          # setColorBy("integral"); setRange("integral",10,20); setColormap("batlow") -> expr interp stops == COLORMAPS.maps.batlow; range still [10,20]
def test_colormap_kept_across_sites(page): # setColormap("buda"); selectSite("site_5") -> state.cmap == "buda", #colormap value "buda"
```

- [ ] **Step 2: Run `python -m pytest -q`.** Expected: the new and changed tests FAIL.
- [ ] **Step 3: Implement.** `#colormap` sits in the controls box after Colour by, labelled "Colour map".
- [ ] **Step 4: Run `python -m pytest -q`.** Expected: everything except Task 3 tests passes.
- [ ] **Step 5: Commit** with the message `feat: colour-map selector, per-site count classes, activity colouring`.

### Task 3: Opacity slider and hover label

**Files:** Modify `index.html` (`<input id="opacity" type="range" min="0" max="100" value="80">` plus `<span id="opacity-value">80</span>`, under Background), `app.js`, `style.css` (`.hover-label` popup style: small, no tip), `tests/test_site.py`.

**Interfaces:**
- Produces:
  - `setOpacity(percent: number) -> void` sets `fill-opacity` to percent/100, and updates `state.opacity`, the slider and `#opacity-value`. It is re-applied on site load.
  - `hoverText(props: object, attr: string) -> string` follows the Global Constraints format.
  - A `mousemove` on `polygons-fill` shows a `maplibregl.Popup({closeButton:false, closeOnClick:false, className:"hover-label", offset:12})` at the mouse. `mouseleave` removes it.

- [ ] **Step 1: Write the failing tests:**

```python
def test_opacity_slider(page):           # fill slider to 30 (input event) -> fill-opacity 0.3, #opacity-value "30"; default 0.8
def test_opacity_zero_still_clickable(page): # setOpacity(0); click a field found via queryRenderedFeatures scan -> chart panel visible
def test_hover_text(page):               # hoverText({pol_id:"A_1",integral:123.456},"integral") == "A_1 · integral 123.5"; bio_ratio 0.91234 -> "0.9123"; count 2 -> "A_1 · count 2"; activity -> text; integral null -> "A_1 · integral no data"
def test_hover_label_shows_and_hides(page): # mouse.move over a field -> .hover-label visible with that pol_id and current attr; move to an empty corner -> no .hover-label
```

- [ ] **Step 2: Run `python -m pytest -q`.** Expected: 4 FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `python -m pytest -q`.** Expected: all pass. Take a screenshot with lipari plus a hover label and check it visually.
- [ ] **Step 5: Update `README.md`** (colour maps are now picked in the page; `about.md` colour section mentions activity). Commit with the message `feat: opacity slider and hover label`.
- [ ] **Step 6: Deliver.** Copy the changed files and `web/data/**` to the device, check sha256 against the cloud copy, and commit on `main` with the attribution trailer. Paul pushes.
