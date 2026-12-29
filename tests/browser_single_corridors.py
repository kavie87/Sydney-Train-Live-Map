"""Run the real app with a neutral basemap and deterministic vehicle reports."""
import argparse
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

ROOT=Path(__file__).resolve().parents[1]
CASES={"Granville":[151.0093,-33.8305],"Hornsby":[151.0985,-33.705],
       "Leppington":[150.793149,-33.95219],"Chullora":[151.048832,-33.889038],
       "Eveleigh":[151.193593,-33.897447],"Sutherland":[151.056381,-34.032898]}


async def main(args):
    async with async_playwright() as p:
        browser=await p.chromium.launch(executable_path=args.chromium,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
        page=await browser.new_page(viewport={"width":640,"height":480})
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type=="error" and not msg.text.startswith("Failed to load resource") else None)
        neutral={"version":8,"sources":{},"glyphs":args.url+"glyphs/{fontstack}/{range}.pbf",
                 "layers":[{"id":"background","type":"background","paint":{"background-color":"#f4f1ea"}}]}
        await page.route("**/styles/*",lambda route:route.fulfill(json=neutral))
        await page.route("**/glyphs/**",lambda route:route.fulfill(body=b"",content_type="application/x-protobuf"))
        await page.route("**/api/vehicles",lambda route:route.fulfill(json={"hasKey":True,"vehicles":[]}))
        app=(ROOT/"public/app.js").read_text().replace("setInterval(poll, 20000);", "")
        await page.route("**/app.js?*",lambda route:route.fulfill(body=app,content_type="application/javascript"))
        await page.goto(args.url,wait_until="domcontentloaded")
        await page.wait_for_function("mapReady && familyCorridors && map.getLayer('lines-color') && map.getLayer('trains-arrow')",timeout=60000)
        await page.evaluate("()=>{state.lines=new Set(catalog.map(x=>x.code));applyMap();}")
        for area,center in ({"Granville":CASES["Granville"]} if args.quick else CASES).items():
            for zoom in ((16,) if args.quick else (10,16,19) if area in ("Granville","Leppington","Chullora") else (16,)):
                await page.evaluate("([center,zoom])=>map.jumpTo({center,zoom})",[center,zoom])
                await page.wait_for_function("map.loaded() && map.areTilesLoaded()",timeout=60000)
                result=await page.evaluate("""()=>({
                    lines:map.queryRenderedFeatures({layers:['lines-color']}).length,
                    track:map.queryRenderedFeatures({layers:['nsw-rail-infrastructure']}).length,
                    offset:map.getPaintProperty('lines-color','line-offset')
                })""")
                assert result["track"]>0 and isinstance(result["offset"],list),(area,zoom,result)
                if area in ("Granville","Hornsby","Sutherland"):assert result["lines"]>0,(area,zoom,result)
                print(area,zoom,{**result,"offset":"zoom-scaled lanes"},flush=True)
        # Exact shared T2/T5 western section: both independent strokes
        # must be visible at the same location, in blue and magenta.
        for zoom in (10,16,19):
            await page.evaluate("zoom=>{state.lines=new Set(['T2','T5']);map.jumpTo({center:[150.8082665,-33.9544405],zoom});applyMap();}",zoom)
            await page.wait_for_function("map.loaded() && map.areTilesLoaded()",timeout=60000)
            result=await page.evaluate("""()=>{const p=map.project([150.8082665,-33.9544405]);
                const hits=map.queryRenderedFeatures([[p.x-18,p.y-18],[p.x+18,p.y+18]],{layers:['lines-color']});
                return Object.fromEntries(hits.map(f=>[f.properties.line,{color:f.properties.color,slot:f.properties.slot}]))}""")
            assert result.get("T2",{}).get("color")=="#0098CD" and result.get("T5",{}).get("color")=="#C42490",result
            assert result["T2"]["slot"]!=result["T5"]["slot"],result
            # Check actual painted pixels in the real WebGL canvas.
            import io
            from PIL import Image
            rect=await page.evaluate("()=>{const r=map.getCanvas().getBoundingClientRect(),p=map.project([150.8082665,-33.9544405]);return {x:r.x+p.x,y:r.y+p.y}}")
            image=Image.open(io.BytesIO(await page.screenshot())).convert("RGB")
            x,y=round(rect["x"]),round(rect["y"])
            pixels=list(image.crop((x-18,y-18,x+19,y+19)).getdata())
            for rgb in ((0,152,205),(196,36,144)):
                assert any(sum(abs(a-b) for a,b in zip(pixel,rgb))<30 for pixel in pixels),(zoom,rgb)
            print("T2/T5 shared corridor",zoom,result,flush=True)
        await page.evaluate("""()=>{map.jumpTo({center:[151.0093,-33.8305],zoom:16});
            state.lines=new Set(['BMT']); applyMap();}""")
        await page.wait_for_function("map.loaded() && map.areTilesLoaded()",timeout=60000)
        result=await page.evaluate("""()=>({
          records:lineFeatures.filter(f=>f.properties.visible_name==='BMT').length,
          rendered:map.queryRenderedFeatures({layers:['lines-color']}).some(f=>f.properties.routes.includes('T1,BMT') || f.properties.routes.includes('T1,T')),
          gold:catalog.find(l=>l.code==='BMT').color
        })""")
        assert result["records"]>0 and result["rendered"] and result["gold"]=="#F99D1C",result
        await page.evaluate("""()=>{state.lines=new Set(['T1']);
            let t={line:'T1',name:'T1',lon:151.0093,lat:-33.8305,timestamp:Math.floor(Date.now()/1000),run:'123A'};
            state.vehicles=[{...t,id:'one',bearing:90},{...t,id:'one',bearing:270,timestamp:t.timestamp-1},
              {...t,id:'two',run:'123B',bearing:270},{...t,id:'unknown',run:'123C',bearing:null}];applyMap();}""")
        await page.wait_for_function("map.loaded() && map.areTilesLoaded()",timeout=60000)
        result=await page.evaluate("""()=>Object.fromEntries(map.queryRenderedFeatures({layers:['trains-arrow']}).map(f=>[f.properties.id,f.properties.bearing]))""")
        assert result=={"one":90,"two":270},result
        await page.evaluate("""()=>{state.vehicles=[{...state.vehicles[0],bearing:270}];applyMap();}""")
        await page.wait_for_function("map.loaded() && map.areTilesLoaded()",timeout=60000)
        result=await page.evaluate("""()=>map.queryRenderedFeatures({layers:['trains-arrow']}).map(f=>[f.properties.id,f.properties.bearing])""")
        assert result and all(row==["one",270] for row in result),result
        assert not errors,errors
        await browser.close()
        print(f"PASS: {1 if args.quick else 12} view/zoom scenarios, 3 T2/T5 actual colour pixel checks, BMT-only selection, overlapping opposite trains, refreshed single arrow")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:18795/")
    parser.add_argument("--chromium")
    parser.add_argument("--quick",action="store_true")
    asyncio.run(main(parser.parse_args()))
