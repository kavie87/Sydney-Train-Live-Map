# NSW railway infrastructure

## Statewide operational railway display (current)

- Source: [Railway – NSW Transport Theme – GDA2020 Service](https://www.data.nsw.gov.au/data/dataset/1-4fcf7db1846747db854670ced8765381); [layer 7](https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Transport_Theme_multiCRS/FeatureServer/7). © DCS Spatial Services, extracted 29 December 2026. The dataset metadata lists open access and Creative Commons terms; see the linked dataset and the [NSW Foundation Spatial Data Framework](https://www.spatial.nsw.gov.au/__data/assets/pdf_file/0004/232726/37824_NSW_Foundation_Spatial_Data_Framework_July24.pdf) for source conditions.
- Query: `where=1=1`, `returnIdsOnly=true` to verify the complete ID list; paginated `f=geojson`, `orderByFields=OBJECTID ASC`, `resultRecordCount=1000`, offsets 0–13000, `outSR=4326`, `geometryPrecision=6`, `returnGeometry=true`, `outFields=OBJECTID,classsubtype,operationalstatus,railwayname,railontype`. All 13,327 IDs matched the returned line features exactly. Extract SHA-256 (compact JSON FeatureCollection assembled in ID order): `042434bd58453ffddf71c4b6f95511712d67d400e17d9885a6d4df5d73681e6c`.
- Map display selects status code 1 (Operational), verified against the coded value domain in the [original NSW Transport Theme railway layer](https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Transport_Theme/MapServer/7). 11,855 operational features, including 885 heavy rail siding features, are represented. Excludes 44 UnderConstruction, 1,326 Disused and 102 Dismantled features. Other basemap sources may include separate features.
- The map display cache is `data/railways.mbtiles` (GDAL MVT, gzip-compressed; 0–14 native zooms, extent 8192, 128-unit buffer, simplification factors 0.5/0.1 at maximum native zoom). Higher zooms reuse high-detail tiles. Display tiling necessarily projects, clips, quantises and generalises source geometry; it is not a new surveyed dataset. The source extract is unchanged; no new rail connections are fabricated. The display database carries original object identifiers, feature types, statuses and on-type attributes.
- MBTiles SHA-256: `05bb9f2b5cf4b67211c6ec288dcac415295d39a3d836be8cbe54fe214fe2efa3`. Rebuild procedure: `python tools/build_railway_tiles.py --date YYYY-MM-DD --output data/railways.mbtiles --source /path/to/extract.geojson` (requires GDAL ogr2ogr; omit --source to query a new extract). When refreshing data, update the versioned tile URL, attribution, source counts/checksums and tests together. Do not overwrite a versioned URL with different content.

The NSW layer supplies infrastructure independently of native basemap tiles at all supported zooms. It is not an individual-track positioning service and must not be used to alter train coordinates.

## Rossmore / Leppington (historical RC4 extract, retained for provenance)

- Source: [Railway – NSW Transport Theme – GDA2020 Service](https://data.nsw.gov.au/data/dataset/1-4fcf7db1846747db854670ced8765381)
- Feature service: [NSW Transport Theme, Railway, layer 7](https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Transport_Theme_multiCRS/FeatureServer/7)
- Attribution: © State of New South Wales (DCS Spatial Services), extracted 29 December 2026. Source metadata identifies Creative Commons terms; the extract preserves the source feature geometries and attributes. See the linked dataset terms.
- Query: envelope `150.78,-33.96,150.81,-33.94`, input/output SR 4326, spatial relationship Intersects, where `1=1`, output fields `OBJECTID,classsubtype,operationalstatus,railwayname,railontype`, return geometry, geometry precision 6, GeoJSON.
- Retrieved 56 features, 495 coordinates, all in the returned LineString format. No new line segments or service routes created.
- The API can return the full length of intersecting features; those features are retained as returned rather than redrawing them or clipping the data.
- The data are displayed independently of the OSM basemap at overview and intermediate scales. This overlay is not a network-wide physical-track inventory and does not establish an individual vehicle's exact track or current operational status.

This data is separate from the application's software licence.
