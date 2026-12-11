#!/usr/bin/env bash
set -euo pipefail
PBF="${1:-build/vietnam-latest.osm.pbf}"
# Archive được giải nén vào thư mục này trên thiết bị, nên valhalla.json phát hành
# phải trỏ tới đây, không phải /work của container build.
INSTALL_DIR="${VALHALLA_INSTALL_DIR:-/data/valhalla}"
IMAGE="ghcr.io/valhalla/valhalla:latest"
mkdir -p build/routing build/valhalla_tiles
docker pull "$IMAGE"

# 1. Cấu hình cho lúc build (đường dẫn nằm trong /work).
docker run --rm -v "$PWD:/work" -w /work "$IMAGE" \
  valhalla_build_config \
  --mjolnir-tile-dir /work/build/valhalla_tiles \
  --mjolnir-tile-extract /work/build/valhalla_tiles.tar \
  --mjolnir-timezone /work/build/valhalla_tiles/timezones.sqlite \
  --mjolnir-admin /work/build/valhalla_tiles/admins.sqlite > build/valhalla-build.json

# 2. timezones và admins: thiếu hai tệp này Valhalla vẫn dựng tile nhưng cảnh báo
#    và mất thuộc tính theo giờ/ranh giới hành chính. Image có thể không kèm công cụ,
#    nên chỉ cảnh báo thay vì làm hỏng cả lần build.
if docker run --rm -v "$PWD:/work" -w /work "$IMAGE" sh -c 'command -v valhalla_build_timezones' > /dev/null; then
  docker run --rm -v "$PWD:/work" -w /work "$IMAGE" valhalla_build_timezones > build/valhalla_tiles/timezones.sqlite
else
  echo "warning: image không có valhalla_build_timezones"
fi
if docker run --rm -v "$PWD:/work" -w /work "$IMAGE" sh -c 'command -v valhalla_build_admins' > /dev/null; then
  docker run --rm -v "$PWD:/work" -w /work "$IMAGE" valhalla_build_admins \
    -c /work/build/valhalla-build.json "/work/$PBF"
else
  echo "warning: image không có valhalla_build_admins"
fi

# 3. Tile định tuyến và tile extract. valhalla_build_extract ghi vào
#    mjolnir.tile_extract ở trên, tức trong /work, nên tệp này được đóng vào archive.
docker run --rm -v "$PWD:/work" -w /work "$IMAGE" valhalla_build_tiles -c /work/build/valhalla-build.json "/work/$PBF"
docker run --rm -v "$PWD:/work" -w /work "$IMAGE" valhalla_build_extract -c /work/build/valhalla-build.json -v

# 4. valhalla.json phát hành: cùng dữ liệu, đường dẫn theo thư mục giải nén trên thiết bị.
docker run --rm -v "$PWD:/work" -w /work "$IMAGE" \
  valhalla_build_config \
  --mjolnir-tile-dir "$INSTALL_DIR/valhalla_tiles" \
  --mjolnir-tile-extract "$INSTALL_DIR/valhalla_tiles.tar" \
  --mjolnir-timezone "$INSTALL_DIR/valhalla_tiles/timezones.sqlite" \
  --mjolnir-admin "$INSTALL_DIR/valhalla_tiles/admins.sqlite" > build/valhalla.json

# 5. Archive: valhalla.json, thư mục tile (admins/timezones nằm trong đó) và tile extract.
tar -czf build/routing/valhalla-tiles.tar.gz -C build valhalla_tiles valhalla_tiles.tar valhalla.json
test -s build/routing/valhalla-tiles.tar.gz
