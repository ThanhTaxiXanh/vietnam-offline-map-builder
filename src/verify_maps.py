"""Xác minh từng gói PMTiles trên R2: tệp hợp lệ, header đúng, checksum.

Chỉ đọc dữ liệu bản đồ. Kích thước và checksum được tính trên tệp tải về từ R2,
nên báo cáo phản ánh đúng thứ ứng dụng sẽ tải.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys

import r2

NATIONAL_KEY = "v1/national/vietnam.pmtiles"
REPORT_KEY = "v1/report/map-verification.json"
PROVINCE_COUNT = 34
HEADER_KEYS = (
    "min_zoom", "max_zoom", "min_lon", "min_lat", "max_lon", "max_lat",
    "tile_type", "tile_compression", "addressed_tiles_count",
    "tile_entries_count", "tile_contents_count", "clustered",
)
# Khung bao Việt Nam, rộng hơn ranh giới thật để không phụ thuộc dữ liệu biên.
VN_BOUNDS = (102.0, 8.0, 111.0, 24.5)
TOLERANCE = 1.0


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pmtiles(*args):
    return subprocess.run(["pmtiles", *args], capture_output=True, text=True)


def bounds_ok(header):
    try:
        west, south = float(header["min_lon"]), float(header["min_lat"])
        east, north = float(header["max_lon"]), float(header["max_lat"])
    except (KeyError, TypeError, ValueError):
        return False, "header không có bounds"
    low_lon, low_lat, high_lon, high_lat = VN_BOUNDS
    if west < low_lon - TOLERANCE or south < low_lat - TOLERANCE:
        return False, f"bounds ngoài Việt Nam: {west},{south}"
    if east > high_lon + TOLERANCE or north > high_lat + TOLERANCE:
        return False, f"bounds ngoài Việt Nam: {east},{north}"
    if west >= east or south >= north:
        return False, f"bounds rỗng: {west},{south},{east},{north}"
    return True, ""


def inspect(path):
    """Kết quả kiểm tra một tệp PMTiles: verify, header, checksum."""
    result = {"bytes": path.stat().st_size, "sha256": sha256(path), "problems": []}

    verify = pmtiles("verify", str(path))
    result["verified"] = verify.returncode == 0
    if verify.returncode != 0:
        result["problems"].append("pmtiles verify thất bại: " + (verify.stderr or verify.stdout).strip()[:500])

    show = pmtiles("show", str(path), "--header-json")
    if show.returncode != 0:
        result["problems"].append("không đọc được header: " + (show.stderr or "").strip()[:500])
        return result
    try:
        header = json.loads(show.stdout)
    except json.JSONDecodeError as error:
        result["problems"].append(f"header không phải JSON: {error}")
        return result

    result["header"] = {key: header.get(key) for key in HEADER_KEYS}
    if header.get("tile_type") != "mvt":
        result["problems"].append(f"tile_type không phải mvt: {header.get('tile_type')!r}")
    if not header.get("addressed_tiles_count"):
        result["problems"].append("addressed_tiles_count = 0")
    ok, reason = bounds_ok(header)
    if not ok:
        result["problems"].append(reason)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="build/map-verification.json")
    parser.add_argument("--publish", action="store_true", help="tải báo cáo lên R2")
    parser.add_argument("--keep", action="store_true", help="giữ tệp đã tải để kiểm tra lại")
    args = parser.parse_args()

    endpoint, bucket = r2.configuration()

    config = json.loads(pathlib.Path("config/provinces.json").read_text(encoding="utf-8"))
    if len(config) != PROVINCE_COUNT:
        raise SystemExit(f"config/provinces.json phải có {PROVINCE_COUNT} tỉnh/thành, đang có {len(config)}")

    targets = [("national", "Toàn quốc", NATIONAL_KEY)]
    targets += [(p["slug"], p["name"], f"v1/provinces/{p['slug']}/{p['slug']}.pmtiles") for p in config]

    workdir = pathlib.Path("build/maps")
    workdir.mkdir(parents=True, exist_ok=True)

    items, failures, total = [], 0, 0
    for slug, name, key in targets:
        local = workdir / f"{slug}.pmtiles"
        r2.download(endpoint, bucket, key, str(local))
        result = inspect(local)
        item = {"slug": slug, "name": name, "file": key, **result}
        items.append(item)
        total += result["bytes"]
        if result["problems"] or not result.get("verified"):
            failures += 1
            print(f"FAIL {key} bytes={result['bytes']} problems={result['problems']}")
        else:
            header = result["header"]
            print(
                f"PASS {key} bytes={result['bytes']} sha256={result['sha256']} "
                f"zoom={header['min_zoom']}-{header['max_zoom']} "
                f"tiles={header['addressed_tiles_count']} "
                f"bounds={header['min_lon']},{header['min_lat']},{header['max_lon']},{header['max_lat']}"
            )
        if not args.keep:
            local.unlink()

    report = {
        "bucket": bucket,
        "generated_at_utc": utc_now(),
        "count": len(items),
        "failures": failures,
        "total_bytes": total,
        "items": items,
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"MAPS_VERIFIED count={len(items)} failures={failures} total_bytes={total}")

    if args.publish:
        upload = subprocess.run(
            ["aws", "--endpoint-url", endpoint, "s3", "cp", str(out), f"s3://{bucket}/{REPORT_KEY}",
             "--content-type", "application/json"],
            capture_output=True, text=True,
        )
        if upload.returncode != 0:
            raise SystemExit("Không tải được báo cáo lên R2: " + (upload.stderr or "").strip())
        head = r2.head(endpoint, bucket, REPORT_KEY)
        print(f"MAPS_REPORT key={REPORT_KEY} bytes={head['bytes'] if head else 0}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
