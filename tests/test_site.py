"""Browser tests for the portal (index.html + app.js), run with Playwright."""
from conftest import ROOT


def layer_visibility(page, layer_id):
    return page.evaluate(f"app.map.getLayoutProperty('{layer_id}', 'visibility') || 'visible'")


# --- Task 2: page shell ----------------------------------------------------

def test_loads_without_errors(page):
    assert "Alpmema" in page.title()
    assert page.console_errors == []


def test_panel_shows_about_md(page):
    first_heading = next(
        line.lstrip("# ").strip()
        for line in (ROOT / "about.md").read_text().splitlines()
        if line.startswith("#")
    )
    assert first_heading in page.inner_text("#panel")


def test_panel_collapses(page):
    page.click("#panel-toggle")
    assert "collapsed" in page.get_attribute("#panel", "class")
    page.click("#panel-toggle")
    assert "collapsed" not in (page.get_attribute("#panel", "class") or "")


def test_basemap_toggle(page):
    assert layer_visibility(page, "basemap-osm") == "visible"
    assert layer_visibility(page, "basemap-sat") == "none"
    page.evaluate("app.setBasemap('satellite')")
    assert layer_visibility(page, "basemap-sat") == "visible"
    assert layer_visibility(page, "basemap-osm") == "none"


# --- Task 3: country/site selection -----------------------------------------
import pytest


def option_values(page, sel):
    return page.eval_on_selector_all(f"{sel} option", "os => os.map(o => o.value)")


def source_feature_count(page):
    return page.evaluate("(async () => (await app.map.getSource('polygons').getData()).features.length)()")


def test_country_options(page):
    assert option_values(page, "#country") == ["Armenia", "Austria"]


def test_site_options(page):
    page.select_option("#country", "Austria")
    assert option_values(page, "#site") == ["AUT_1", "AUT_2", "AUT_3", "AUT_4"]


def test_site_loads(page):
    page.evaluate("app.selectSite('site_4')")
    assert source_feature_count(page) == 383
    assert page.evaluate("""() => {
        const id = app.state.geojson.features[0].properties.pol_id;
        return id in app.state.ts.series && app.state.featuresById[id].pol_id === id;
    }""")


def test_parse_csv(page):
    result = page.evaluate("app.parseCsv(',A,B\\n2023-01-01 00:00:00,0.5,\\n2023-01-11,0.6,0.7')")
    assert result == {"dates": ["2023-01-01", "2023-01-11"], "series": {"A": [0.5, 0.6], "B": [None, 0.7]}}


def test_last_selection_wins(page):
    # Make site_1's download slow, so it finishes AFTER site_4's.
    page.evaluate("""() => {
        const realFetch = window.fetch;
        window.fetch = (url, ...rest) => url.includes('site_1')
            ? new Promise(r => setTimeout(r, 800)).then(() => realFetch(url, ...rest))
            : realFetch(url, ...rest);
    }""")
    page.evaluate("(async () => { app.selectSite('site_1'); await app.selectSite('site_4'); })()")
    page.wait_for_timeout(1500)  # give the slow load time to (wrongly) land
    assert page.evaluate("app.state.siteId") == "site_4"
    assert source_feature_count(page) == 383


def test_switch_closes_chart(page):
    page.evaluate("(async () => { await app.selectSite('site_4'); app.showChart(app.state.geojson.features[0].properties.pol_id); await app.selectSite('site_5'); })()")
    assert "hidden" in page.get_attribute("#chart-panel", "class")
    assert page.evaluate("app.map.getFilter('polygons-highlight')") == ["==", ["get", "pol_id"], ""]


# --- Task 4: colouring, legends, adjustable scale ---------------------------

def fill_color(page):
    return page.evaluate("app.map.getPaintProperty('polygons-fill', 'fill-color')")


def legend_labels(page):
    return page.eval_on_selector_all("#legend .legend-item", "els => els.map(e => e.textContent.trim())")


def test_default_count(page):
    assert fill_color(page)[0] == "match"
    assert legend_labels(page) == ["0", "1", "2"]  # first site (site_1) has max count 2


def test_activity_legend(page):
    page.select_option("#colorby", "activity")
    assert legend_labels(page) == ["No activity", "Diffuse management", "Intense management"]
    expr = fill_color(page)
    assert expr[0] == "match" and expr[1] == ["get", "activity"]
    stops = page.evaluate("COLORMAPS.maps.navia")  # activity uses navia
    assert expr[2:8] == ["No activity", stops[0], "Diffuse management", stops[5], "Intense management", stops[10]]


def test_integral_expression(page):
    expr = page.evaluate("app.fillColorExpression('integral', [0, 100])")[3]
    navia = page.evaluate("app.stops()")
    assert expr[:5] == ["interpolate", ["linear"], ["get", "integral"], 0, navia[0]]
    assert expr[-2:] == [100, navia[10]]
    assert len(expr) == 3 + 2 * 11


def test_bio_ratio_reversed(page):
    expr = page.evaluate("app.fillColorExpression('bio_ratio', [0.9, 1])")[3]
    navia = page.evaluate("app.stops()")
    assert expr[4] == navia[10] and expr[-1] == navia[0]


def test_set_range_applies(page):
    page.evaluate("app.setColorBy('integral')")
    assert page.evaluate("app.setRange('integral', 10, 20)") is True
    expr = fill_color(page)[3]
    assert expr[3] == 10 and expr[-2] == 20
    assert page.input_value("#range-min") == "10"
    assert page.query_selector(".legend-bar") is not None


def test_set_range_rejects_bad(page):
    page.evaluate("app.setColorBy('integral')")
    before = fill_color(page)
    assert page.evaluate("app.setRange('integral', 20, 10)") is False
    assert page.evaluate("app.setRange('integral', NaN, 5)") is False
    assert fill_color(page) == before
    page.fill("#range-min", "")  # number inputs refuse letters; empty is the bad case
    page.dispatch_event("#range-min", "change")
    assert "invalid" in page.get_attribute("#range-min", "class")
    assert fill_color(page) == before


def test_reset_range(page):
    page.evaluate("app.setColorBy('integral')")
    page.evaluate("app.setRange('integral', 10, 20)")
    page.click("#range-reset")
    manifest = page.evaluate("app.state.sites.countries[app.state.country].find(s => s.id === app.state.siteId).ranges.integral")
    assert page.evaluate("app.state.ranges.integral") == manifest


def test_new_site_keeps_colorby_resets_range(page):
    page.evaluate("app.setColorBy('bio_ratio')")
    page.evaluate("app.setRange('bio_ratio', 0.5, 0.6)")
    page.evaluate("app.selectSite('site_4')")
    page.wait_for_function("app.state.siteId === 'site_4' && app.state.geojson.features.length === 383")
    assert page.evaluate("app.state.colorBy") == "bio_ratio"
    manifest = page.evaluate("app.state.sites.countries.Armenia.find(s => s.id === 'site_4').ranges.bio_ratio")
    assert page.evaluate("app.state.ranges.bio_ratio") == manifest


# --- Task 5: click -> NDVI chart ---------------------------------------------

def load_site_4(page):
    page.evaluate("app.selectSite('site_4')")
    page.wait_for_function("app.state.siteId === 'site_4' && app.state.geojson.features.length === 383")


def find_pol_id(page, condition):
    return page.evaluate(f"app.state.geojson.features.map(f => f.properties).find(p => {condition}).pol_id")


def chart_layout_shapes(page):
    return page.evaluate("document.getElementById('chart').layout.shapes || []")


def test_chart_with_dates(page):
    load_site_4(page)
    pid = find_pol_id(page, "p.date.length >= 1")
    page.evaluate(f"app.showChart('{pid}')")
    n_values = page.evaluate(f"app.state.ts.series['{pid}'].filter(v => v !== null).length")
    assert page.locator("#chart .scatterlayer .point").count() == n_values
    dates = page.evaluate(f"app.state.featuresById['{pid}'].date")
    shapes = chart_layout_shapes(page)
    assert [s["x0"] for s in shapes] == dates
    for s in shapes:
        assert s["line"]["color"] == "red" and s["line"]["dash"] == "dot"
        assert s["yref"] == "paper" and s["y0"] == 0 and s["y1"] == 1
    assert pid in page.evaluate("document.getElementById('chart').layout.title.text")


def test_chart_no_dates(page):
    load_site_4(page)
    pid = find_pol_id(page, "p.date.length === 0")
    page.evaluate(f"app.showChart('{pid}')")
    assert chart_layout_shapes(page) == []
    assert page.locator("#chart .scatterlayer .point").count() > 0
    assert page.console_errors == []


def test_chart_missing_series(page):
    load_site_4(page)
    pid = find_pol_id(page, "true")
    page.evaluate(f"delete app.state.ts.series['{pid}']; app.showChart('{pid}')")
    assert page.inner_text("#chart-msg") == f"No time series for {pid}"
    assert "hidden" not in page.get_attribute("#chart-panel", "class")


def test_click_opens_chart(page):
    load_site_4(page)
    page.wait_for_function("app.map.loaded()")
    # scan the map canvas for a pixel that shows a polygon
    hit = page.evaluate("""() => {
        const c = app.map.getCanvas();
        for (let y = 60; y < c.clientHeight - 60; y += 15)
            for (let x = 60; x < c.clientWidth - 260; x += 15) {
                const f = app.map.queryRenderedFeatures([x, y], {layers: ['polygons-fill']});
                if (f.length) return {x, y, id: f[0].properties.pol_id};
            }
        return null;
    }""")
    assert hit is not None
    box = page.locator("#map canvas").bounding_box()
    page.mouse.click(box["x"] + hit["x"], box["y"] + hit["y"])
    page.wait_for_function("!document.getElementById('chart-panel').classList.contains('hidden')")
    assert page.evaluate("app.map.getFilter('polygons-highlight')") == ["==", ["get", "pol_id"], hit["id"]]


def test_close_chart(page):
    load_site_4(page)
    page.evaluate(f"app.showChart('{find_pol_id(page, 'true')}')")
    page.click("#chart-close")
    assert "hidden" in page.get_attribute("#chart-panel", "class")
    assert page.evaluate("app.map.getFilter('polygons-highlight')") == ["==", ["get", "pol_id"], ""]


# --- Final review fixes -------------------------------------------------------

def slow_fetch(page, name, ms):
    page.evaluate(f"""() => {{
        const realFetch = window.fetch;
        window.fetch = (url, ...rest) => url.includes('{name}')
            ? new Promise(r => setTimeout(r, {ms})).then(() => realFetch(url, ...rest))
            : realFetch(url, ...rest);
    }}""")


def test_missing_continuous_value_is_grey(page):
    expr = page.evaluate("app.fillColorExpression('bio_ratio', [0.9, 1])")
    assert expr[:3] == ["case", ["==", ["get", "bio_ratio"], None], "#999999"]
    assert expr[3][0] == "interpolate"
    page.evaluate("app.setColorBy('bio_ratio')")
    assert "No data" in legend_labels(page)


def test_loading_message(page):
    slow_fetch(page, "site_5", 800)
    page.evaluate("() => { app.selectSite('site_5'); }")  # start loading, don't wait
    assert "Loading" in page.inner_text("#legend")
    page.wait_for_function("app.state.geojson.features.length === 395")
    assert "Loading" not in page.inner_text("#legend")


def test_click_during_load_is_closed(page):
    old_id = page.evaluate("app.state.geojson.features[0].properties.pol_id")
    slow_fetch(page, "site_5", 800)
    page.evaluate("() => { app.selectSite('site_5'); }")  # start loading, don't wait
    page.evaluate(f"app.showChart('{old_id}')")  # user clicks an old polygon mid-load
    page.wait_for_function("app.state.geojson.features.length === 395")
    assert "hidden" in page.get_attribute("#chart-panel", "class")
    assert page.evaluate("app.map.getFilter('polygons-highlight')") == ["==", ["get", "pol_id"], ""]


def test_esri_attribution(page):
    attribution = page.evaluate("app.map.getStyle().sources.sat.attribution")
    assert "Powered by Esri" in attribution
    assert "Maxar, Earthstar Geographics, and the GIS User Community" in attribution


# --- Tweaks: colour maps, per-site count, activity ---------------------------

def wait_site(page, site_id, n):
    page.wait_for_function(f"app.state.siteId === '{site_id}' && app.state.geojson && app.state.geojson.features.length === {n}", timeout=60000)


def test_count_legend_per_site(page):
    page.evaluate("app.selectSite('site_4')")
    wait_site(page, "site_4", 383)
    assert legend_labels(page) == ["0", "1", "2"]
    expr = fill_color(page)
    assert expr[-2] == page.evaluate("app.stops()[10]")  # highest count gets the strongest colour


def test_count_legend_aut4(page):
    page.select_option("#country", "Austria")
    page.evaluate("app.selectSite('AUT_2')")
    wait_site(page, "AUT_2", 1231)
    assert legend_labels(page) == ["0", "1", "2", "3", "4"]


def test_count_all_zero(page):
    page.evaluate("app.state.countMax = 0; app.setColorBy('count')")
    assert legend_labels(page) == ["0"]
    assert fill_color(page)[2:4] == [0, page.evaluate("app.stops()[0]")]
    assert page.console_errors == []


def test_lipari_is_main_map(page):
    assert page.query_selector("#colormap") is None  # no colour-map menu any more
    assert page.evaluate("app.stops()") == page.evaluate("COLORMAPS.maps.lipari")
    page.evaluate("app.setColorBy('integral')")
    assert fill_color(page)[3][4::2] == page.evaluate("COLORMAPS.maps.lipari")
    assert page.evaluate("app.fillColorExpression('count', null)")[3] == page.evaluate("COLORMAPS.maps.lipari[0]")


# --- Tweaks: opacity slider, hover label ---------------------------------------

def find_field_pixel(page):
    """Screen position (relative to the page) of some visible field."""
    page.wait_for_function("app.map.loaded()")
    hit = page.evaluate("""() => {
        const c = app.map.getCanvas();
        for (let y = 200; y < c.clientHeight - 60; y += 15)
            for (let x = 60; x < c.clientWidth - 260; x += 15) {
                const f = app.map.queryRenderedFeatures([x, y], {layers: ['polygons-fill']});
                if (f.length) return {x, y, id: f[0].properties.pol_id};
            }
        return null;
    }""")
    box = page.locator("#map canvas").bounding_box()
    return box["x"] + hit["x"], box["y"] + hit["y"], hit["id"]


def fill_opacity(page):
    return page.evaluate("app.map.getPaintProperty('polygons-fill', 'fill-opacity')")


def test_opacity_slider(page):
    assert fill_opacity(page) == 0.8
    page.fill("#opacity", "30")
    page.dispatch_event("#opacity", "input")
    assert fill_opacity(page) == 0.3
    assert page.inner_text("#opacity-value") == "30"


def test_opacity_kept_across_sites(page):
    page.evaluate("app.setOpacity(40)")
    page.evaluate("app.selectSite('site_5')")
    wait_site(page, "site_5", 395)
    assert fill_opacity(page) == 0.4


def test_opacity_zero_still_clickable(page):
    load_site_4(page)
    x, y, pid = find_field_pixel(page)
    page.evaluate("app.setOpacity(0)")
    page.mouse.click(x, y)
    page.wait_for_function("!document.getElementById('chart-panel').classList.contains('hidden')")
    assert page.evaluate("app.state.selected") == pid


def test_hover_text(page):
    ht = lambda props, attr: page.evaluate("([p, a]) => app.hoverText(p, a)", [props, attr])
    assert ht({"pol_id": "A_1", "integral": 123.456}, "integral") == "A_1 · integral 123.5"
    assert ht({"pol_id": "A_1", "bio_ratio": 0.91234}, "bio_ratio") == "A_1 · bio_ratio 0.9123"
    assert ht({"pol_id": "A_1", "count": 2}, "count") == "A_1 · count 2"
    assert ht({"pol_id": "A_1", "activity": "No activity"}, "activity") == "A_1 · activity No activity"
    assert ht({"pol_id": "A_1", "integral": None}, "integral") == "A_1 · integral no data"


def test_hover_label_shows_and_hides(page):
    load_site_4(page)
    page.evaluate("app.setColorBy('integral')")
    x, y, pid = find_field_pixel(page)
    page.mouse.move(x, y)
    label = page.locator(".hover-label")
    label.wait_for(state="visible")
    assert label.inner_text().startswith(f"{pid} · integral ")
    page.evaluate("app.setColorBy('activity')")
    page.mouse.move(x + 1, y)
    page.wait_for_function(f"document.querySelector('.hover-label').innerText.startsWith('{pid} · activity ')")
    box = page.locator("#map canvas").bounding_box()
    page.mouse.move(box["x"] + box["width"] - 5, box["y"] + box["height"] - 5)  # empty corner
    page.wait_for_function("!document.querySelector('.hover-label')")


# --- Cache busting -------------------------------------------------------------

def test_own_files_have_version_tag():
    """Browsers cache app.js/style.css/colormaps.js. After an update, a stale
    cached app.js with a new index.html broke the page (empty dropdowns). Each
    of our own files is therefore loaded with the same ?v=<version> tag."""
    import re
    html = (ROOT / "index.html").read_text()
    refs = re.findall(r'(?:src|href)="((?:app|colormaps|style)\.(?:js|css)[^"]*)"', html)
    assert sorted(r.split("?")[0] for r in refs) == ["app.js", "colormaps.js", "style.css"]
    versions = {r.split("?v=")[1] if "?v=" in r else None for r in refs}
    assert len(versions) == 1 and None not in versions


# --- Chart width: follows the map area, centred, capped ---------------------------

def chart_sizes(page):
    return page.evaluate("""() => {
        const main = document.getElementById('main').getBoundingClientRect();
        const box = document.getElementById('chart-panel').getBoundingClientRect();
        const plot = document.querySelector('#chart .main-svg').getBoundingClientRect();
        return {mainLeft: main.left, mainRight: main.right, boxLeft: box.left, boxRight: box.right,
                boxWidth: box.width, plotWidth: plot.width, chartWidth: document.getElementById('chart').clientWidth};
    }""")


def test_chart_redraws_when_side_panel_collapses(page):
    page.evaluate("app.showChart(app.state.geojson.features[0].properties.pol_id)")
    page.click("#panel-toggle")
    page.wait_for_timeout(800)  # panel animation + redraw
    s = chart_sizes(page)
    assert abs(s["plotWidth"] - s["chartWidth"]) <= 2


def test_chart_box_centred_and_capped_on_wide_screen(page):
    page.set_viewport_size({"width": 2560, "height": 1300})
    page.evaluate("app.showChart(app.state.geojson.features[0].properties.pol_id)")
    page.click("#panel-toggle")
    page.wait_for_timeout(800)
    s = chart_sizes(page)
    assert s["boxWidth"] <= 1400                     # capped
    left_gap = s["boxLeft"] - s["mainLeft"]
    right_gap = s["mainRight"] - s["boxRight"]
    assert abs(left_gap - right_gap) <= 2            # centred over the map
    assert abs(s["plotWidth"] - s["chartWidth"]) <= 2
