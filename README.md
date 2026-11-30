# Alpmema maps

A small web portal showing grassland management-intensity results for test
sites in Armenia and Austria. Pick a country and a site, colour the fields by
one of four results, and click a field to see its NDVI time series with the
detected management dates.

It is a **static website**: just files, served by GitHub Pages. There is no
server program and no database. Your browser downloads the files and does all
the work.

## What each file is for

| File | What it does | Why it exists |
|---|---|---|
| `data/` | Your original results (GeoParquet + NDVI CSVs) | The source of truth. Never edited by the site. |
| `prepare_data.py` | Converts `data/` into `web/data/` and writes `colormaps.js` | Browsers can't easily read GeoParquet in UTM. Converting once in Python keeps the website simple and fast. |
| `web/data/sites.json` | List of countries → sites, with file paths, map extent and default colour ranges | The dropdowns are built from it, so adding a site needs no code change. |
| `web/data/<Country>/<site>.geojson` | Polygons in longitude/latitude, only the columns the site uses | GeoJSON is the format web maps read natively. |
| `web/data/<Country>/<site>_NDVI.csv` | Copy of the NDVI time series | Loaded when a site is chosen, used by the chart. |
| `index.html` | The page layout: side panel, map, controls, legend, chart box | Says *what* is on the page. |
| `style.css` | Sizes, colours, positions | Says how it *looks*. |
| `app.js` | All behaviour: map, dropdowns, colours, legend, chart | Says what it *does*. Read it top to bottom; each section is commented. |
| `colormaps.js` | cmcrameri colour maps as hex codes, 11 colours each (generated) | So the website needs no Python. |
| `about.md` | The text in the left panel | Edit this to write your explanations (plain Markdown). |
| `.nojekyll` | Empty file | Tells GitHub Pages to serve the files as they are. |
| `tests/` | Automated checks for the script and the page | Catch mistakes when you change things. |
| `docs/superpowers/` | Design notes and build plan | Background on why things are built this way. |

## What happens when someone opens the page

1. The browser loads `index.html`.
2. `index.html` loads three libraries from a CDN (a public server that hosts
   them): **MapLibre GL JS** (map), **Plotly** (chart), **marked**
   (Markdown → HTML). Then it loads `colormaps.js` and `app.js`.
3. `app.js` creates the map with two backgrounds (OpenStreetMap and Esri
   satellite imagery), fetches `sites.json` and `about.md`, and opens the first
   site.
4. Choosing a site fetches its `.geojson` and `_NDVI.csv`. The polygons are
   handed to MapLibre, which draws them with the graphics card (fast even for
   13,000 polygons).
5. Colours come from MapLibre **expressions**, small rules like
   `["match", ["get", "count"], 0, "#063058", 1, "#206791", …]`.
   `fillColorExpression()` in `app.js` builds them.
6. Clicking a polygon calls `showChart()`, which looks up that polygon's column
   in the CSV and draws it with Plotly. Each date in the polygon's `date` list
   becomes a red dotted line.

## Updating the results

1. Replace or add files in `data/<Country>/` (parquet) and
   `data/<Country>/timeseries/` (CSV named `<site>_NDVI.csv`).
2. Install the Python packages once: `pip install -r requirements.txt`
3. Run `python prepare_data.py`. It prints one line per site.
4. Commit and push. GitHub Pages updates within a minute or two.

**After changing `app.js`, `style.css` or `colormaps.js`**, also change the
`?v=...` tag after those three file names in `index.html` (for example to
today's date). Browsers keep old copies of these files for a while; the tag
makes them fetch the new ones. Without it, a visitor can get a new
`index.html` with an old `app.js`, and the page breaks (empty dropdowns).
If that happens on your own computer, a hard refresh (Ctrl+Shift+R) fixes it.

Settings at the top of `prepare_data.py`:

- `SIMPLIFY_M`: simplification tolerance in metres (default 2).
- `MAIN_MAP` (lipari): colour map for count, integral and bio_ratio.
- `ACTIVITY_MAP` (navia): colour map for the management activity classes.
- `CMAP_RANGE`: how much of each colour map's ends is trimmed (near-black and
  near-white disappear on one background or the other).
  Re-run the script after changing any of them; any cmcrameri map name works.

## Previewing on your computer

The page fetches files, which browsers block when you open `index.html`
directly. Start a tiny local server in the repo folder instead:

```
python -m http.server
```

Then open http://localhost:8000.

## Putting it online (GitHub Pages)

On GitHub: **Settings → Pages → Build and deployment → Deploy from a branch →
`main` / `(root)` → Save.** The site appears at
`https://polsarfeatures.github.io/Alpmema_maps/`.

## Running the tests

```
pip install -r requirements.txt
python -m playwright install chromium
npm install --prefix tests/.vendor maplibre-gl@5.24.1 plotly.js-basic-dist-min@2.35.2 marked@15.0.12
python -m pytest
```

## Credits

Colour maps: Crameri, F. (2018). *Scientific colour maps*.
https://www.fabiocrameri.ch/colourmaps/. Basemaps ©
OpenStreetMap contributors and © Esri.
