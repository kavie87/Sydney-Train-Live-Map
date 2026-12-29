"""Browser regression: the real local vector tiles render with no native rail tiles.

Start server.py first; then run with Python Playwright installed.
"""
import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
AREAS = {
    "Chullora": [151.048775, -33.8890515],
    "Rossmore": [150.7933345, -33.9522065],
    "Eveleigh": [151.194073, -33.8974365],
    "Newcastle": [151.7458025, -32.9177405],
    "Bathurst": [149.583623, -33.4251165],
}
LAYER = "nsw-rail-infrastructure"


async def main(args):
    source = (ROOT / "public/app.js").read_text()
    source = source[source.index("const RAIL_INFRASTRUCTURE ="):source.index("function addLayers()")]
    html = """<!doctype html><style>html,body,#map{margin:0;width:100%;height:100%}</style>
    <div id="map"></div><script src="/vendor/maplibre-gl.js"></script><script>
    const state = {basemap:"streets"};
    const style = theme => ({version:8,sources:{},layers:[{id:"background",
      type:"background",paint:{"background-color":theme==="dark"?"#141a24":"#f4f1ea"}}]});
    let map = new maplibregl.Map({container:"map",style:style("streets"),
      center:[151.048775,-33.8890515],zoom:11,attributionControl:false,
      fadeDuration:0,renderWorldCopies:false});
    map.on("error", e => console.error(e.error?.message));
    """ + source + """
    const changeTheme = theme => {state.basemap=theme;
      map.setStyle(style(theme),{diff:false});
      map.once("style.load",()=>addPhysicalInfrastructure());};
    map.on("load",()=>addPhysicalInfrastructure());
    </script>"""
    async with async_playwright() as p:
        options = {"args": ["--no-sandbox", "--enable-unsafe-swiftshader", "--use-angle=swiftshader"]}
        if args.chromium:
            options["executable_path"] = args.chromium
        browser = await p.chromium.launch(**options)
        page = await browser.new_page(viewport={"width": 440, "height": 440})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda response: errors.append(str(response.status) + " " + response.url)
                if "/infrastructure/railways/" in response.url and response.status >= 400 else None)
        await page.route(args.url, lambda route: route.fulfill(body=html, content_type="text/html"))
        await page.goto(args.url)
        await page.wait_for_function("map.getLayer('nsw-rail-infrastructure')", timeout=45000)
        count = 0
        for theme in ("streets", "light", "dark"):
            if theme != "streets":
                await page.evaluate("theme=>changeTheme(theme)", theme)
                await page.wait_for_function("map.getLayer('nsw-rail-infrastructure')", timeout=45000)
            for name, zoom in (("Chullora", 9), ("Chullora", 16), ("Chullora", 21), ("Rossmore", 10)) if theme != "streets" else (
                ("Chullora", 9), ("Chullora", 14), ("Chullora", 17), ("Chullora", 22),
                ("Rossmore", 10), ("Eveleigh", 15), ("Newcastle", 12), ("Bathurst", 13)):
                await page.evaluate("([center,zoom])=>map.jumpTo({center,zoom})", [AREAS[name], zoom])
                await page.wait_for_function("map.loaded() && map.areTilesLoaded() && map.isSourceLoaded('nsw-rail-infrastructure')", polling=100, timeout=45000)
                hits = await page.evaluate("""()=> {
                    const features=map.queryRenderedFeatures({layers:["nsw-rail-infrastructure"]});
                    return {count:features.length, allOperational:features.every(f=>f.properties.operationalstatus===1)};
                }""")
                assert hits["count"] > 0 and hits["allOperational"], (theme, name, zoom, hits)
                print(theme, name, zoom, hits["count"], flush=True)
                count += 1
                if args.output and name == "Chullora" and zoom in (9, 17, 21):
                    args.output.mkdir(parents=True, exist_ok=True)
                    await page.screenshot(path=args.output / f"{theme}-{zoom}.png")
        await browser.close()
        assert not errors, errors
        print(f"PASS: {count} real-tile browser scenarios")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:18794/")
    parser.add_argument("--chromium")
    parser.add_argument("--output", type=Path)
    asyncio.run(main(parser.parse_args()))
