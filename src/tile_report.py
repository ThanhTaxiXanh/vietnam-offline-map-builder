"""Đọc thử vài tile của gói PMTiles và in ra lớp, class, tên có trong tile.

Dùng để biết dữ liệu có tên đường và tên địa giới hành chính hay không, và ở mức
zoom nào, thay vì đoán rồi sửa kiểu hiển thị sai. Chỉ đọc.
"""
import argparse
import collections
import gzip
import math
import pathlib
import subprocess
import tempfile

import mapbox_vector_tile

import r2


def lonlat_to_tile(lon, lat, zoom):
    count = 2 ** zoom
    x = int((lon + 180.0) / 360.0 * count)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * count)
    return x, y


def fetch_tile(endpoint, bucket, key, zoom, x, y):
    url = f"s3://{bucket}?endpoint={endpoint}&region=auto"
    result = subprocess.run(
        ["pmtiles", "tile", key, str(zoom), str(x), str(y), f"--bucket={url}"],
        capture_output=True,
    )
    if result.returncode != 0 or not result.stdout:
        error = (result.stderr or b"").decode("utf-8", "replace").strip()
        return None, error[:400]
    return result.stdout, ""


def report(data):
    decoded = mapbox_vector_tile.decode(data)
    for layer, content in sorted(decoded.items()):
        features = content.get("features") or []
        classes = collections.Counter(
            str((feature.get("properties") or {}).get("class")) for feature in features
        )
        named = [feature for feature in features if (feature.get("properties") or {}).get("name")]
        vi = [feature for feature in features if (feature.get("properties") or {}).get("name:vi")]
        refs = [feature for feature in features if (feature.get("properties") or {}).get("ref")]
        print(
            f"LAYER {layer} features={len(features)} named={len(named)} "
            f"name_vi={len(vi)} refs={len(refs)} "
            f"classes={dict(classes.most_common(8))}"
        )
        for feature in named[:4]:
            properties = feature.get("properties") or {}
            sample = {
                key: properties[key]
                for key in ("class", "name", "name:vi", "ref", "admin_level")
                if key in properties
            }
            print(f"  SAMPLE {layer} {sample}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", default="v1/national/vietnam.pmtiles")
    parser.add_argument("--zooms", default="6,10,13")
    parser.add_argument("--lon", type=float, default=105.85)
    parser.add_argument("--lat", type=float, default=21.03)
    args = parser.parse_args()

    endpoint, bucket = r2.configuration()
    print(f"PACKAGE key={args.key} lon={args.lon} lat={args.lat} zooms={args.zooms}")

    for zoom in [int(value) for value in args.zooms.split(",")]:
        x, y = lonlat_to_tile(args.lon, args.lat, zoom)
        data, error = fetch_tile(endpoint, bucket, args.key, zoom, x, y)
        if not data:
            print(f"TILE zoom={zoom} x={x} y={y} EMPTY {error}")
            continue
        print(f"TILE zoom={zoom} x={x} y={y} bytes={len(data)}")
        if data[0] == 0x1F and data[1] == 0x8B:
            # Tile trong gói nén gzip; giải nén trước khi đọc.
            data = gzip.decompress(data)
        try:
            report(data)
        except Exception as exception:  # noqa: BLE001 - in lỗi để đọc trong log
            print(f"TILE zoom={zoom} không giải mã được: {exception}")


if __name__ == "__main__":
    main()
