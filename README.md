# Sydney Rail Map

A self-hosted map of the Sydney rail network, plus the NSW TrainLink country lines beyond the intercity terminals. Suburban, intercity, metro, and light rail lines use the Transport for NSW colours. The country lines are one indigo. Live trains appear when you add your own API key.

The coloured lines work with no key. The key is only used by your copy of this server to ask Transport for NSW for positions. It is not stored in this repository.

Route shapes and colours are © Transport for NSW, CC BY 4.0. Map tiles are © OpenStreetMap contributors, via OpenFreeMap. This project is not endorsed by Transport for NSW.

## Use your own key

1. Create a free application at https://opendata.transport.nsw.gov.au/
2. Copy the API key.
3. Put it in the config folder on the server, in a file named `.env`. The map page has no key field.

On the host that file is `/docker/rail-config/.env`:

```text
TFNSW_API_KEY=your-token-here
```

Create the folder first if it is not there. The key is not written into the image and it is not in this repository.

Pulling a new image replaces the program only. It does not replace `/docker/rail-config`. Leave the key out of the Portainer stack environment. Portainer clears stack environment variables when the stack is updated, and that was wiping the key. An empty stack variable does not erase the file.

If the stack environment still has a key the first time this version starts, the server copies it into `/docker/rail-config/.env` and keeps that copy. Later updates can clear the stack variable and the file stays.

## Run with Docker

```bash
docker compose up -d
```

Open http://127.0.0.1:8787

`compose.yaml` is:

```yaml
services:
  rail-map:
    image: ghcr.io/kavie87/rail-map:latest
    container_name: Rail-Map
    ports:
      - "8787:8787"
    environment:
      CONFIG_PATH: /app/config/config.json
    volumes:
      - /docker/rail-config:/app/config
    restart: unless-stopped
```

The first start downloads the timetables and builds a local index. That takes about a minute.

The map page cannot show, add, or remove the key. Visitors only see the trains.

In Portainer, add a stack with the web editor and paste that compose file. Put the key in `/docker/rail-config/.env`, not in the stack environment. If the image is private to the registry, use **Build** from this repository instead of pulling it.

## Run without Docker

```bash
python -m pip install -r requirements.txt
python server.py
```

Open http://127.0.0.1:8787

## Map geometry and train positions

Coloured service routes describe the network's scheduled routes, not individual track centre lines. Grey rail infrastructure combines the available OpenFreeMap/OpenStreetMap basemap with a locally served map layer of official NSW railway data. Train markers and reported positions still use the feed coordinates without moving trains to the nearest route.

Shared scheduled corridors use a single stroke **per colour family**, not per railway section. Different colours remain in separate parallel lanes, while same-family services share one stroke where their alignments coincide. Labels and line popups retain the associated service identities, and filtering an individual service keeps its shared sections visible. T1 and BMT use the same default gold, as T4/SCO and T9/CCN already share blue and red. The original surveyed service geometry remains available for direction inference. See the [colour-family corridor audit](docs/v1.2.1-rc.3-audit.md).

The local infrastructure layer covers operational railway features throughout NSW, including stabling yards, sidings and freight corridors such as Rossmore, Chullora, Eveleigh and regional locations. The map display uses 11,855 operational features from the [NSW Transport Theme – Railway (GDA2020) service](https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Transport_Theme_multiCRS/FeatureServer/7). © DCS Spatial Services, extracted 29 December 2026. Source details and attribution are recorded in [the infrastructure source notes](public/infrastructure/SOURCES.md).

The bundled vector tiles are served on demand, independently of the basemap, at native zooms 0–14 and overzoomed above 14. Infrastructure remains visible at all supported map zoom levels; at broad scales parallel tracks naturally merge visually. Generalisation, dataset currency, GPS accuracy and differences between mapping sources still limit individual-track identification. The official layer excludes records marked disused, dismantled or under construction; native basemap content may still contain such features. No invented track connections, coloured service extensions, or train snapping are introduced.

## Help wanted

I built this for myself and I would like people to collaborate on it. The line colours, the way shared tracks are drawn, and the split between heritage trains and other workings are all still rough. If you know the Sydney network, or you just want to make the map better, please open an issue or a pull request. Tell me what looks wrong and, if you can, what it should do instead.

## Contributors

Thank you to everyone who helps improve Sydney Rail Map.

- [LeeS773-prog](https://github.com/LeeS773-prog) — heritage and freight train classification, stale train handling, map line labels and spacing, and frontend regression tests (PRs [#4](https://github.com/kavie87/Sydney-Train-Live-Map/pull/4), [#5](https://github.com/kavie87/Sydney-Train-Live-Map/pull/5), [#6](https://github.com/kavie87/Sydney-Train-Live-Map/pull/6), and [#7](https://github.com/kavie87/Sydney-Train-Live-Map/pull/7)).
