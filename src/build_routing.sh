#!/usr/bin/env bash
set -euo pipefail
PBF="${1:-build/vietnam-latest.osm.pbf}"
mkdir -p build/routing build/valhalla_tiles
docker pull ghcr.io/valhalla/valhalla:latest
docker run --rm -v "$PWD:/work" -w /work ghcr.io/valhalla/valhalla:latest valhalla_build_config --mjolnir-tile-dir /work/build/valhalla_tiles > build/valhalla.json
docker run --rm -v "$PWD:/work" -w /work ghcr.io/valhalla/valhalla:latest valhalla_build_tiles -c /work/build/valhalla.json /work/"$PBF"
docker run --rm -v "$PWD:/work" -w /work ghcr.io/valhalla/valhalla:latest valhalla_build_extract -c /work/build/valhalla.json
tar -czf build/routing/valhalla-tiles.tar.gz -C build valhalla_tiles valhalla.json
test -s build/routing/valhalla-tiles.tar.gz
