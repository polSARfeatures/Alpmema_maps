/*
  app.js — everything the page DOES.

  How it works, in short:
    1. The browser loads index.html, which loads the libraries and this file.
    2. We create the map and fetch web/data/sites.json (the list of sites).
    3. When a site is chosen we fetch its GeoJSON (polygons) and CSV (NDVI).
    4. Polygons are coloured with MapLibre "expressions" (small rules such as
       "if count is 2, use this colour").
    5. Clicking a polygon draws its time series with Plotly.

  There is no server: every file is static and fetched by the browser.
  The code is split into sections; each section starts with a comment.
*/

// ---------------------------------------------------------------------------
// State: everything the page currently "knows", in one place.
// ---------------------------------------------------------------------------
const DATA_DIR = "web/data/";

const state = {
  sites: null,          // contents of sites.json
  country: null,        // selected country
  siteId: null,         // selected site id, e.g. "AUT_1"
  geojson: null,        // polygons of the selected site
  featuresById: {},     // pol_id -> properties (quick lookup on click)
  ts: null,             // parsed NDVI csv: {dates: [...], series: {pol_id: [...]}}
  colorBy: "count",     // which attribute colours the polygons
  countMax: 0,          // highest "count" in the loaded site
  opacity: 80,          // fill opacity in percent (0 = transparent)
  ranges: {},           // current colour-scale range per continuous attribute
  selected: null,       // pol_id of the clicked polygon
  loadToken: 0,         // increases on each site load; lets us ignore stale loads
};

// ---------------------------------------------------------------------------
// Map and background maps.
// A MapLibre "style" lists sources (where data comes from) and layers (how to
// draw it). We define two raster tile sources — a street map and satellite
// imagery — and show one at a time.
// ---------------------------------------------------------------------------
const map = new maplibregl.Map({
  container: "map",
  center: [30, 45],
  zoom: 3,
  style: {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        maxzoom: 19,
        attribution: "© <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a> contributors",
      },
      sat: {
        type: "raster",
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
        tileSize: 256,
        maxzoom: 19,
        attribution: "Powered by Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community",
      },
    },
    layers: [
      { id: "basemap-osm", type: "raster", source: "osm" },
      { id: "basemap-sat", type: "raster", source: "sat", layout: { visibility: "none" } },
    ],
  },
});
map.addControl(new maplibregl.NavigationControl(), "top-left");
map.addControl(new maplibregl.ScaleControl(), "bottom-right");

function setBasemap(name) {
  const satellite = name === "satellite";
  map.setLayoutProperty("basemap-sat", "visibility", satellite ? "visible" : "none");
  map.setLayoutProperty("basemap-osm", "visibility", satellite ? "none" : "visible");
  document.getElementById("basemap").value = satellite ? "satellite" : "map";
}
document.getElementById("basemap").addEventListener("change", (e) => setBasemap(e.target.value));

// ---------------------------------------------------------------------------
// Side panel: fetch about.md and turn its Markdown into HTML with "marked".
// ---------------------------------------------------------------------------
async function loadAbout() {
  const text = await (await fetch("about.md")).text();
  document.getElementById("panel-content").innerHTML = marked.parse(text);
}

document.getElementById("panel-toggle").addEventListener("click", () => {
  const panel = document.getElementById("panel");
  panel.classList.toggle("collapsed");
  document.getElementById("panel-toggle").textContent = panel.classList.contains("collapsed") ? "⟩" : "⟨";
  map.resize(); // the map area changed size
});

// ---------------------------------------------------------------------------
// Reading the NDVI csv.
// Line 1 holds the polygon ids; every following line is one date followed by
// one value per polygon. Empty cells become null, so the chart shows a gap.
// ---------------------------------------------------------------------------
function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/);
  const ids = lines[0].split(",").slice(1);
  const dates = [];
  const series = {};
  ids.forEach((id) => (series[id] = []));
  for (const line of lines.slice(1)) {
    const cells = line.split(",");
    dates.push(cells[0].slice(0, 10)); // keep "YYYY-MM-DD"
    ids.forEach((id, i) => {
      const cell = cells[i + 1];
      const value = cell === undefined || cell.trim() === "" ? NaN : Number(cell);
      series[id].push(Number.isFinite(value) ? value : null);
    });
  }
  return { dates, series };
}

// ---------------------------------------------------------------------------
// Polygon layers. One GeoJSON source ("polygons") drawn three times:
//   polygons-fill      the coloured area
//   polygons-line      a thin outline
//   polygons-highlight a thick outline, only for the clicked polygon
// ---------------------------------------------------------------------------
const NO_SELECTION = ["==", ["get", "pol_id"], ""];

function addPolygonLayers() {
  map.addSource("polygons", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addLayer({ id: "polygons-fill", type: "fill", source: "polygons", paint: { "fill-color": "#3a8484", "fill-opacity": 0.8 } });
  map.addLayer({ id: "polygons-line", type: "line", source: "polygons", paint: { "line-color": "#333", "line-width": 0.4 } });
  map.addLayer({ id: "polygons-highlight", type: "line", source: "polygons", filter: NO_SELECTION, paint: { "line-color": "#e8112d", "line-width": 3 } });
}

// ---------------------------------------------------------------------------
// Colouring the polygons.
// MapLibre colours features with "expressions": small rules written as arrays.
//   ["match", ["get","count"], 0, "#aaa", 1, "#bbb", "#999"]
//      -> look at the "count" property; 0 gets #aaa, 1 gets #bbb, else #999
//   ["interpolate", ["linear"], ["get","integral"], 0, "#aaa", 100, "#bbb"]
//      -> blend smoothly from #aaa at 0 to #bbb at 100
// The colours come from colormaps.js (generated from cmcrameri): each colour
// map is a list of 11 colours from "low" to "high".
// ---------------------------------------------------------------------------
const OTHER_COLOR = "#999999"; // for unexpected values
const CONTINUOUS = ["integral", "bio_ratio"];
const TITLES = {
  count: "Number of management events",
  integral: "Integral",
  activity: "Management activity",
  bio_ratio: "Biomass ratio (reversed scale)",
};

// bio_ratio goes DOWN when management goes up, so its scale is flipped:
// "more management" gets the same colour end as a high integral.
function continuousColors(attr) {
  return attr === "bio_ratio" ? [...stops()].reverse() : stops();
}

// The 11 colours of a colour map: lipari by default (COLORMAPS.main).
function stops(name = COLORMAPS.main) {
  return COLORMAPS.maps[name];
}

// n colours spread evenly over a colour map, from its first to its last.
function categoryColors(n, name = COLORMAPS.main) {
  const colors = stops(name);
  if (n === 1) return [colors[0]];
  return Array.from({ length: n }, (_, i) => colors[Math.round((i * 10) / (n - 1))]);
}

// Categories of a categorized attribute: [value, label, colour] triples.
//   count:    0 .. the highest count in this site (so the scale fits the site)
//   activity: ordered from least to most intense management, coloured with
//             its own colour map (navia, COLORMAPS.activity)
function categories(attr) {
  const values = attr === "count"
    ? Array.from({ length: state.countMax + 1 }, (_, i) => i)
    : COLORMAPS.activity_order;
  const colors = categoryColors(values.length, attr === "activity" ? COLORMAPS.activity : COLORMAPS.main);
  return values.map((v, i) => [v, String(v), colors[i]]);
}

function fillColorExpression(attr, range) {
  if (!CONTINUOUS.includes(attr)) {
    const expr = ["match", ["get", attr]];
    for (const [value, , color] of categories(attr)) expr.push(value, color);
    return [...expr, OTHER_COLOR];
  }
  // Continuous: spread the colour stops evenly between min and max.
  const [min, max] = range;
  const colors = continuousColors(attr);
  const scale = ["interpolate", ["linear"], ["get", attr]];
  colors.forEach((color, i) => scale.push(min + ((max - min) * i) / (colors.length - 1), color));
  // Polygons without a value would otherwise be drawn black: make them grey.
  return ["case", ["==", ["get", attr], null], OTHER_COLOR, scale];
}

function applyColors() {
  const attr = state.colorBy;
  map.setPaintProperty("polygons-fill", "fill-color", fillColorExpression(attr, state.ranges[attr]));
  drawLegend();
}

function setColorBy(attr) {
  state.colorBy = attr;
  document.getElementById("colorby").value = attr;
  applyColors();
}

// Returns false (and changes nothing) when the range makes no sense.
function setRange(attr, min, max) {
  if (!Number.isFinite(min) || !Number.isFinite(max) || min >= max) return false;
  state.ranges[attr] = [min, max];
  applyColors();
  return true;
}

function siteEntry() {
  return findSite(state.siteId).entry;
}

function resetRange(attr) {
  state.ranges[attr] = [...siteEntry().ranges[attr]];
  applyColors();
}

document.getElementById("colorby").addEventListener("change", (e) => setColorBy(e.target.value));

// ---------------------------------------------------------------------------
// Opacity slider: only the fill fades; outlines stay, so fields can still
// be found and clicked at 0.
// ---------------------------------------------------------------------------
function setOpacity(percent) {
  state.opacity = percent;
  map.setPaintProperty("polygons-fill", "fill-opacity", percent / 100);
  document.getElementById("opacity").value = percent;
  document.getElementById("opacity-value").textContent = percent;
}
document.getElementById("opacity").addEventListener("input", (e) => setOpacity(Number(e.target.value)));

// ---------------------------------------------------------------------------
// Hover label: shows the value of the current colour-by attribute next to
// the mouse. A MapLibre "Popup" is a small HTML box pinned to a map position.
// ---------------------------------------------------------------------------
const DECIMALS = { integral: 1, bio_ratio: 4 };

function hoverText(props, attr) {
  const value = props[attr];
  let shown;
  if (value === null || value === undefined) shown = "no data";
  else if (attr in DECIMALS) shown = value.toFixed(DECIMALS[attr]);
  else shown = value;
  return `${props.pol_id} · ${attr} ${shown}`;
}

const hoverLabel = new maplibregl.Popup({ closeButton: false, closeOnClick: false, className: "hover-label", offset: 12, maxWidth: "none" });
map.on("mousemove", "polygons-fill", (e) => {
  hoverLabel.setLngLat(e.lngLat).setText(hoverText(e.features[0].properties, state.colorBy)).addTo(map);
});
map.on("mouseleave", "polygons-fill", () => hoverLabel.remove());

// ---------------------------------------------------------------------------
// Legend: a list of swatches for categories, or a colour bar with editable
// min / max for continuous values.
// ---------------------------------------------------------------------------
function drawLegend() {
  const attr = state.colorBy;
  const legend = document.getElementById("legend");
  legend.innerHTML = `<div class="legend-title">${TITLES[attr]}</div>`;

  if (!CONTINUOUS.includes(attr)) {
    for (const [, label, color] of categories(attr)) {
      legend.insertAdjacentHTML("beforeend",
        `<div class="legend-item"><span class="swatch" style="background:${color}"></span>${label}</div>`);
    }
    return;
  }

  const [min, max] = state.ranges[attr];
  legend.insertAdjacentHTML("beforeend", `
    <div class="legend-bar" style="background:linear-gradient(to right, ${continuousColors(attr).join(",")})"></div>
    <div class="range-row">
      <input id="range-min" type="number" step="any" value="${min}" title="Lowest value of the scale">
      <button id="range-reset" title="Back to the default range">reset</button>
      <input id="range-max" type="number" step="any" value="${max}" title="Highest value of the scale">
    </div>
    <div class="legend-item"><span class="swatch" style="background:${OTHER_COLOR}"></span>No data</div>`);

  const minInput = document.getElementById("range-min");
  const maxInput = document.getElementById("range-max");
  const onEdit = (e) => {
    const ok = setRange(attr, parseFloat(minInput.value), parseFloat(maxInput.value));
    if (!ok) e.target.classList.add("invalid"); // keep the previous scale
  };
  minInput.addEventListener("change", onEdit);
  maxInput.addEventListener("change", onEdit);
  document.getElementById("range-reset").addEventListener("click", () => resetRange(attr));
}

// ---------------------------------------------------------------------------
// Choosing a country and a site.
// ---------------------------------------------------------------------------
function fillSelect(select, values) {
  select.innerHTML = "";
  for (const v of values) select.add(new Option(v, v));
}

function findSite(id) {
  for (const [country, sites] of Object.entries(state.sites.countries)) {
    const entry = sites.find((s) => s.id === id);
    if (entry) return { country, entry };
  }
  throw new Error("Unknown site " + id);
}

function selectCountry(name) {
  state.country = name;
  document.getElementById("country").value = name;
  const sites = state.sites.countries[name];
  fillSelect(document.getElementById("site"), sites.map((s) => s.id));
  return selectSite(sites[0].id);
}

async function selectSite(id) {
  // Each load gets a number. If the user picks another site before this one
  // has finished downloading, the number changes and we drop this result.
  const token = ++state.loadToken;
  const { country, entry } = findSite(id);
  state.siteId = id;
  document.getElementById("site").value = id;
  closeChart();
  document.getElementById("legend").innerHTML = `<div class="legend-title">Loading ${id}…</div>`;

  const [geojson, csvText] = await Promise.all([
    fetch(DATA_DIR + entry.geojson).then((r) => r.json()),
    fetch(DATA_DIR + entry.csv).then((r) => r.text()),
  ]);
  if (token !== state.loadToken) return; // a newer selection won
  closeChart(); // in case an old polygon was clicked while loading

  state.country = country;
  state.geojson = geojson;
  state.featuresById = {};
  // Keep properties from the GeoJSON itself: MapLibre turns list properties
  // (like "date") into text when you click, so we look them up here instead.
  for (const f of geojson.features) state.featuresById[f.properties.pol_id] = f.properties;
  state.ts = parseCsv(csvText);
  state.ranges = structuredClone(entry.ranges); // default colour scales for this site
  const counts = geojson.features.map((f) => f.properties.count).filter((c) => c !== null);
  state.countMax = counts.length ? Math.max(...counts) : 0;
  map.getSource("polygons").setData(geojson);
  applyColors();
  setOpacity(state.opacity);
  map.fitBounds(entry.bbox, { padding: 40, duration: 0 });
}

document.getElementById("country").addEventListener("change", (e) => selectCountry(e.target.value));
document.getElementById("site").addEventListener("change", (e) => selectSite(e.target.value));

// ---------------------------------------------------------------------------
// Chart panel: the NDVI time series of the clicked polygon, drawn by Plotly.
// Each date in the polygon's "date" list becomes a red dotted vertical line
// (a Plotly "shape" that spans the full height of the plot).
// ---------------------------------------------------------------------------
function showChart(polId) {
  state.selected = polId;
  map.setFilter("polygons-highlight", ["==", ["get", "pol_id"], polId]);
  document.getElementById("chart-panel").classList.remove("hidden");

  const chart = document.getElementById("chart");
  const message = document.getElementById("chart-msg");
  const values = state.ts.series[polId];
  if (!values) {
    message.textContent = `No time series for ${polId}`;
    chart.classList.add("hidden");
    return;
  }
  message.textContent = "";
  chart.classList.remove("hidden");

  const props = state.featuresById[polId];
  const shapes = props.date.map((d) => ({
    type: "line", xref: "x", yref: "paper", x0: d, x1: d, y0: 0, y1: 1,
    line: { color: "red", dash: "dot", width: 1.5 },
  }));
  const trace = {
    x: state.ts.dates, y: values, type: "scatter", mode: "markers",
    marker: { color: "#2d788c", size: 7 }, name: "Scaled NDVI",
  };
  Plotly.react(chart, [trace], {
    title: { text: `${polId} — ${props.activity} (count ${props.count})`, font: { size: 14 } },
    yaxis: { title: { text: "Scaled NDVI" } },
    xaxis: { type: "date" },
    shapes,
    margin: { l: 55, r: 30, t: 40, b: 40 },
  }, { responsive: true, displaylogo: false });
}

// Plotly only redraws by itself when the browser WINDOW changes size. The
// chart box also changes size when the side panel opens or closes, so we
// watch the box itself (a ResizeObserver) and ask Plotly to fit it again.
new ResizeObserver(() => {
  const chart = document.getElementById("chart");
  if (chart.data) Plotly.Plots.resize(chart); // only once a chart was drawn
}).observe(document.getElementById("chart"));

// Click on a polygon -> show its chart. Pointer cursor when hovering one.
map.on("click", "polygons-fill", (e) => showChart(e.features[0].properties.pol_id));
map.on("mouseenter", "polygons-fill", () => (map.getCanvas().style.cursor = "pointer"));
map.on("mouseleave", "polygons-fill", () => (map.getCanvas().style.cursor = ""));
document.getElementById("chart-close").addEventListener("click", () => closeChart());

function closeChart() {
  state.selected = null;
  document.getElementById("chart-panel").classList.add("hidden");
  if (map.getLayer("polygons-highlight")) map.setFilter("polygons-highlight", NO_SELECTION);
}

// ---------------------------------------------------------------------------
// Start-up: wait for the map, the site list and the text, then show a site.
// ---------------------------------------------------------------------------
const mapLoaded = new Promise((resolve) => map.on("load", resolve));

async function start() {
  const [, sites] = await Promise.all([
    mapLoaded,
    fetch(DATA_DIR + "sites.json").then((r) => r.json()),
    loadAbout(),
  ]);
  state.sites = sites;
  addPolygonLayers();
  const countries = Object.keys(sites.countries);
  fillSelect(document.getElementById("country"), countries);
  await selectCountry(countries[0]);
}

// window.app exposes the main pieces, handy for debugging in the browser
// console (and used by the automated tests).
window.app = {
  map, state, setBasemap, parseCsv, selectCountry, selectSite, showChart, closeChart,
  fillColorExpression, setColorBy, setRange, resetRange, stops,
  setOpacity, hoverText,
};
window.app.ready = start();
