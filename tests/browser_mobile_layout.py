"""Responsive layout regression with real frontend assets and synthetic train data.

Run: python tests/browser_mobile_layout.py
Requires Playwright and an installed Chromium (or CHROMIUM_PATH).
The test uses intercepted local assets and does not need an API key or map tiles.
"""
import os
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1] / "public"
VIEWPORTS = [(320, 568), (375, 667), (390, 844), (430, 932), (844, 390), (860, 800), (1280, 900)]


def run():
    with sync_playwright() as playwright:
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
            print(f"PASS {width}×{height} ({'mobile' if mobile else 'desktop'})")
            page.close()
        browser.close()


if __name__ == "__main__":
    run()
