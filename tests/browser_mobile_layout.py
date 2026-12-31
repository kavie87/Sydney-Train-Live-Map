"""Responsive layout regression with real frontend assets and synthetic train data.

Run: python tests/browser_mobile_layout.py
Requires Playwright and an installed Chromium (or CHROMIUM_PATH).
Set BROWSER_ENGINE=webkit to run with Safari's rendering engine.
The test uses intercepted local assets and does not need an API key or map tiles.
"""
import os
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1] / "public"
VIEWPORTS = [(320, 568), (375, 667), (390, 844), (393, 852), (430, 932), (844, 390), (860, 800), (1280, 900)]


def test_fleet_and_colours(page):
    """Exercise the real filter and colour controls with representative trains."""
    page.evaluate("""() => {
        catalog = [
            {code: "T1", name: "Western", group: "Sydney Trains", color: "#f99d1c", official: "#f99d1c"},
            {code: "BMT", name: "Blue Mountains", group: "Intercity", color: "#f99d1c", official: "#f99d1c"},
            {code: "M", name: "Metro", group: "Metro", color: "#009ca6", official: "#009ca6"}
        ];
        state.lines = new Set(catalog.map(line => line.code));
        state.hasKey = true;
        state.vehicles = [
            {id: "working", run: "181K", line: "T1", group: "Sydney Trains"},
            {id: "intercity", run: "B123", line: "BMT", group: "Intercity"},
            {id: "metro", run: "M123", line: "M", group: "Metro"},
            {id: "unknown", run: "X123"}
        ].map(vehicle => ({...vehicle, timestamp: Date.now()/1000, name: "Test train"}));
        renderLines();
        renderTrains();
        syncFleetMenu();
    }""")
    count = page.locator("#train-count")
    menu = page.locator("#fleet-menu")
    all_trains = page.locator("#fleet-all")
    reset = page.locator("#colours-reset")
    assert count.inner_text() == "4"
    assert not reset.is_visible()

    # A dropdown must not stretch or relocate the other toolbar buttons.
    control_layout = """() => {
        const toolbar = document.querySelector(".tool-row").getBoundingClientRect();
        return ["view-sydney", "view-network", "fleet-label", "basemap"].map(id => {
            const r = document.getElementById(id).getBoundingClientRect();
            return [r.x-toolbar.x, r.y-toolbar.y, r.width, r.height];
        });
    }"""
    before = page.evaluate(control_layout)
    if page.viewport_size["width"] <= 860:
        assert max(r[2] for r in before) - min(r[2] for r in before) < 1, before
        assert all(abs(r[3] - 44) < 1 for r in before), before
        rows = {round(r[1]) for r in before}
        expected_rows = 2 if page.viewport_size["width"] <= 360 else 1
        assert len(rows) == expected_rows, before
        assert page.locator("#basemap").evaluate("el => getComputedStyle(el).appearance") == "none"
        assert page.locator("#fleet-label-text").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        actions = [page.locator(selector).bounding_box() for selector in ("#lines-select-all", "#lines-clear-all")]
        assert abs(actions[0]["width"] - actions[1]["width"]) < 1
        assert abs(actions[0]["height"] - actions[1]["height"]) < 1
    else:
        toolbar = page.locator(".tool-row").bounding_box()
        heading = page.locator(".line-bar h2").bounding_box()
        first = page.locator("#lines-select-all").bounding_box()
        second = page.locator("#lines-clear-all").bounding_box()
        assert abs(first["x"] - toolbar["x"]) < 1
        assert first["y"] >= toolbar["y"] + toolbar["height"] - 1
        assert abs(first["y"] - second["y"]) < 1
        assert abs(first["width"] - second["width"]) < 1
        assert heading["y"] >= first["y"] + first["height"] - 1
    page.locator("#fleet-label").click()
    after = page.evaluate(control_layout)
    assert before == after, (before, after)
    assert page.locator("#fleet-options").evaluate("""el => {
        const r = el.getBoundingClientRect();
        return r.left >= -1 && r.right <= innerWidth + 1;
    }""")
    assert all_trains.get_attribute("aria-pressed") == "true"
    page.locator('#fleet-options input[value="working"]').check()
    assert count.inner_text() == "1"
    assert all_trains.get_attribute("aria-pressed") == "false"
    page.locator('#fleet-options input[value="intercity"]').check()
    assert count.inner_text() == "2"
    all_trains.click()
    assert menu.get_attribute("open") is None
    assert page.locator("#fleet-label").inner_text() == "All trains"
    assert count.inner_text() == "4"  # Includes Metro and uncategorised trains.
    assert page.evaluate("JSON.parse(localStorage.getItem(PREFS_KEY)).fleets.length") == 0
    page.locator("#fleet-label").click()
    assert all_trains.get_attribute("aria-pressed") == "true"
    assert page.locator("#fleet-options input:checked").count() == 0
    page.locator("#fleet-label").click()

    # All trains clears the fleet filter, not other independent filters.
    page.locator('input[type="checkbox"][data-line="BMT"]').uncheck()
    assert count.inner_text() == "3"
    page.locator("#fleet-label").click()
    page.locator('#fleet-options input[value="intercity"]').check()
    assert count.inner_text() == "1"
    all_trains.click()
    assert count.inner_text() == "3"
    assert not page.locator('input[type="checkbox"][data-line="BMT"]').is_checked()

    # Select/Clear all applies to every line across all groups and persists.
    line_checks = page.locator("#lines input[type='checkbox']")
    select_all = page.locator("#lines-select-all")
    clear_all = page.locator("#lines-clear-all")
    assert select_all.is_enabled() and clear_all.is_enabled()
    clear_all.click()
    assert page.locator("#lines input[type='checkbox']:checked").count() == 0
    assert page.evaluate("JSON.parse(localStorage.getItem(VISIBLE_KEY))") == []
    assert count.inner_text() == "1"  # Other trains remain independently enabled.
    assert clear_all.is_disabled() and select_all.is_enabled()
    select_all.click()
    assert page.locator("#lines input[type='checkbox']:checked").count() == line_checks.count() == 3
    assert set(page.evaluate("JSON.parse(localStorage.getItem(VISIBLE_KEY))")) == {"T1", "BMT", "M"}
    assert count.inner_text() == "4"
    assert select_all.is_disabled() and clear_all.is_enabled()

    # The reset action appears only for customised colours.
    swatch = page.locator('[data-colour="T1"]')
    swatch.evaluate("""el => {
        el.value = "#123456";
        el.dispatchEvent(new Event("input", {bubbles: true}));
    }""")
    assert reset.is_visible()
    assert reset.inner_text() == "Reset line colours"
    assert page.evaluate("JSON.parse(localStorage.getItem(COLOUR_KEY)).T1") == "#123456"
    reset.click()
    assert not reset.is_visible()
    assert swatch.input_value() == "#f99d1c"
    assert page.evaluate("localStorage.getItem(COLOUR_KEY)") is None
    swatch.evaluate("""el => {
        el.value = "#123456";
        el.dispatchEvent(new Event("input", {bubbles: true}));
        el.value = "#f99d1c";
        el.dispatchEvent(new Event("input", {bubbles: true}));
    }""")
    assert not reset.is_visible()
    assert page.evaluate("localStorage.getItem(COLOUR_KEY)") is None


def test_map_shortcuts(page, mobile):
    # Exercise existing bounds selection and new mobile scroll using a map stub.
    page.evaluate("""() => {
        window.maplibregl = {LngLatBounds: class {
            constructor() { this.coords = []; }
            extend(coord) { this.coords.push(coord); }
        }};
        lineFeatures = [
            {properties: {group: "Sydney Trains"}, geometry: {type: "LineString", coordinates: [[151,-33],[151.1,-33.1]]}},
            {properties: {group: "Metro"}, geometry: {type: "LineString", coordinates: [[151.2,-33.2],[151.3,-33.3]]}},
            {properties: {group: "Regional"}, geometry: {type: "LineString", coordinates: [[145,-34],[146,-35]]}}
        ];
        map = {
            getCanvas: () => ({clientWidth: 400, clientHeight: 400}),
            fitBounds: (bounds, options) => {window.lastFit = {coords: bounds.coords, zoom: options.maxZoom};}
        };
        mapReady = true;
    }""")
    page.locator("#view-sydney").click()
    fit = page.evaluate("lastFit")
    assert len(fit["coords"]) == 4 and fit["zoom"] == 11
    if mobile:
        assert page.evaluate("scrollY") <= 1
    page.locator("#view-network").click()
    fit = page.evaluate("lastFit")
    assert len(fit["coords"]) == 6 and fit["zoom"] == 8
    if mobile:
        assert page.evaluate("scrollY") <= 1
    assert page.locator("#lines input[type='checkbox']:checked").count() == 3


def run():
    with sync_playwright() as playwright:
        engine = os.environ.get("BROWSER_ENGINE", "chromium")
        if engine == "webkit":
            browser = playwright.webkit.launch(headless=True)
        else:
            path = os.environ.get("CHROMIUM_PATH")
            if not path and not Path(playwright.chromium.executable_path).exists():
                path = shutil.which("chromium") or shutil.which("google-chrome")
            browser = playwright.chromium.launch(executable_path=path, headless=True)
        for width, height in VIEWPORTS:
            mobile = width <= 860
            page = browser.new_page(viewport={"width": width, "height": height},
                                    is_mobile=mobile, has_touch=mobile)

            def handle(route):
                name = route.request.url.split("rail.test/", 1)[-1].split("?")[0]
                if name in ("", "index.html", "style.css", "app.js"):
                    file = ROOT / (name or "index.html")
                    kind = {"html": "text/html", "css": "text/css", "js": "application/javascript"}[file.suffix[1:]]
                    route.fulfill(body=file.read_bytes(), content_type=kind)
                elif name.startswith("vendor/") or name == "favicon.svg":
                    route.fulfill(body="")
                elif name.startswith("api/trip"):
                    route.fulfill(json={"near": "Blacktown Station", "stops": []})
                else:
                    # Skip map initialisation; exercise the real layout and UI handlers.
                    route.fulfill(status=404, body="")

            page.route("http://rail.test/**", handle)
            page.goto("http://rail.test/", wait_until="networkidle")
            page.evaluate("""() => {
                const makeRows = (target, count) => {
                    target.innerHTML = Array.from({length: count}, (_, i) =>
                        '<button class="train"><b>T1</b><b>181K</b><span>Schofields Station to Central Station</span><small>2m</small></button>').join('');
                };
                makeRows(document.getElementById("lines"), 20);
                makeRows(document.getElementById("trains"), 50);
            }""")
            detail = page.locator("#detail")
            sidebar = page.locator(".sidebar")
            map_box = page.locator("#map").bounding_box()
            assert not detail.is_visible()
            if mobile:
                assert abs(sidebar.bounding_box()["y"] - (map_box["y"] + map_box["height"])) < 2, (width, height)
            page.evaluate("""() => {
                const vehicle = {
                    id: "synthetic", run: "181K", name: "Schofields Station to Central Station",
                    train: "Waratah", consist: "9089.3535.5809.3566.3803.7849.4320.9230",
                    cars: 8, line: "T1", routeId: "WST_2d", lat: -33.76888, lon: 150.90915,
                    timestamp: 1798696478, bearing: 112
                };
                state.selectedId = vehicle.id;
                showDetail(vehicle);
                document.getElementById("fact-head").textContent = "Schofields Station to Central Station";
                document.getElementById("fact-near").textContent = "at Blacktown Station";
                const now = sydneyMinutes();
                const stops = Array.from({length: 24}, (_, i) => {
                    const minutes = (now + i - 16 + 1440) % 1440;
                    return {name: "A very long station name, Platform " + (i+1),
                        clock: String(Math.floor(minutes/60)).padStart(2,"0") + ":" + String(minutes%60).padStart(2,"0")};
                });
                window.renderTestStops = () => renderTimetable(stops, false);
                renderTestStops();
            }""")
            assert detail.is_visible()
            detail_box = detail.bounding_box()
            bar_box = page.locator(".detail-bar").bounding_box()
            timetable_box = page.locator("#timetable").bounding_box()
            sidebar_box = sidebar.bounding_box()
            map_box = page.locator("#map").bounding_box()
            if mobile:
                assert detail_box["y"] >= map_box["y"] + map_box["height"] - 1
                assert sidebar_box["y"] >= detail_box["y"] + detail_box["height"] - 1
                assert timetable_box["y"] >= bar_box["y"] + bar_box["height"] - 1
                assert timetable_box["y"] + timetable_box["height"] <= detail_box["y"] + detail_box["height"] + 1
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, height)
                assert page.locator("#search").evaluate("el => getComputedStyle(el).fontSize") == "16px"
                assert page.locator("#detail-close").bounding_box()["height"] >= 44
                # Async timetable rendering must not scroll the page away from the map.
                assert page.evaluate("scrollY") == 0
                assert page.locator("#timetable").evaluate("el => el.scrollHeight > el.clientHeight")
                assert page.locator("#timetable .next").evaluate("""el => {
                    const row = el.getBoundingClientRect();
                    const list = el.parentElement.getBoundingClientRect();
                    return row.top >= list.top - 1 && row.bottom <= list.bottom + 1;
                }""")
                # All fleet choices must fit even when the menu opens on a narrow phone.
                page.locator("#fleet-label").click()
                assert page.locator("#fleet-options").is_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.locator("#fleet-label").click()
                page.locator("footer").scroll_into_view_if_needed()
                assert page.locator("footer").is_visible()
            else:
                assert sidebar_box["width"] == 372
                assert map_box["x"] >= sidebar_box["width"] - 1
                assert detail_box["y"] >= map_box["y"] + map_box["height"] - 1
            page.locator("#detail-close").click()
            assert not detail.is_visible()
            if mobile:
                map_box = page.locator("#map").bounding_box()
                assert abs(sidebar.bounding_box()["y"] - map_box["y"] - map_box["height"]) < 2
            test_fleet_and_colours(page)
            test_map_shortcuts(page, mobile)
            print(f"PASS {engine} {width}×{height} ({'mobile' if mobile else 'desktop'})")
            page.close()
        browser.close()


if __name__ == "__main__":
    run()
