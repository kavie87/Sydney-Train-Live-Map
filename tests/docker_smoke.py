"""Verify the packaged map and its map-only API before publishing an image."""

import gzip
import json
import os
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def get(path):
    with urlopen(f"http://127.0.0.1:18793{path}", timeout=3) as response:
        return response.read()


def main():
    env = {**os.environ, "HOST": "127.0.0.1", "PORT": "18793", "TFNSW_API_KEY": "",
           "CONFIG_PATH": "/tmp/no-rail-map-smoke-config.json"}
    server = subprocess.Popen([sys.executable, "-u", "server.py"], env=env)
    try:
        for _ in range(40):
            if server.poll() is not None:
                raise RuntimeError("The packaged map server exited on startup")
            try:
                status = json.loads(get("/api/status"))
                break
            except URLError:
                time.sleep(0.25)
        else:
            raise RuntimeError("The packaged map server did not answer")
        assert status["ok"] and status["lines"] > 0
        assert b"Sydney Rail" in get("/")
        assert json.loads(get("/lines.geojson"))["features"]
        overlay = json.loads(get("/service-corridors.geojson"))["features"]
        assert any(f["properties"].get("service_ids") == ["T9", "CCN"] for f in overlay)
        single = json.loads(get("/single-corridors.geojson"))["features"]
        assert any(set(f["properties"]["service_ids"]) >= {"T1", "BMT"} for f in single)
        assert all(f["properties"]["slot"] == 0 for f in single)
        family = json.loads(get("/family-corridors.geojson"))["features"]
        assert any(f["properties"]["service_ids"] == ["T1", "BMT"] for f in family)
        assert any(f["properties"]["line"] == "T5" and f["properties"]["display_slot"] != 0 for f in family)
        yard = json.loads(get("/infrastructure/rossmore.geojson"))["features"]
        assert len(yard) == 56
        # XYZ zoom zero covers NSW; the served tile is independent of OpenFreeMap.
        tile = "/infrastructure/railways/20261229-v1/0/0/0.pbf"
        raw = get(tile)
        assert raw and not raw.startswith(b"\x1f\x8b")
        with urlopen(Request("http://127.0.0.1:18793" + tile, headers={"Accept-Encoding": "gzip"})) as response:
            assert response.headers["Content-Encoding"] == "gzip"
            assert response.headers["Vary"] == "Accept-Encoding"
            assert gzip.decompress(response.read()) == raw
        assert get("/infrastructure/railways/20261229-v1/14/0/0.pbf") == b""
        try:
            get("/infrastructure/railways/20261229-v1/15/0/0.pbf")
        except HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError("out-of-range tile should return 404")
        assert json.loads(get("/api/vehicles"))["vehicles"] == []
        print("Packaged map smoke test passed")
    finally:
        server.terminate()
        server.wait(timeout=5)


if __name__ == "__main__":
    main()
