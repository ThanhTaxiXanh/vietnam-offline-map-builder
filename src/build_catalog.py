"""Tạo catalog.json từ object thực tế trong R2.

Kích thước và sự tồn tại lấy bằng head-object, không lấy từ thư mục build, nên
catalog không bao giờ khai báo một tệp chưa có hoặc chưa kiểm tra trên R2.
Dùng chung cho workflow build và workflow repair catalog.
"""
import argparse
import datetime
import json
import pathlib

import r2

NATIONAL_KEY = "v1/national/vietnam.pmtiles"
ROUTING_KEY = "v1/routing/valhalla-tiles.tar.gz"
PROVINCE_COUNT = 34


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="build/catalog.json")
    parser.add_argument("--report", help="build-report.json: chỉ dùng cho tiles/bbox, không dùng cho kích thước")
    args = parser.parse_args()

    endpoint, bucket = r2.configuration()

    report = {}
    if args.report and pathlib.Path(args.report).exists():
        report = json.loads(pathlib.Path(args.report).read_text(encoding="utf-8"))
    built = {p["slug"]: p for p in report.get("provinces") or []}

    national = r2.head(endpoint, bucket, NATIONAL_KEY)
    if not national or national["bytes"] <= 0:
        raise SystemExit(f"R2 không có {NATIONAL_KEY}: chưa tạo catalog khi dữ liệu toàn quốc chưa xác minh")

    config = json.loads(pathlib.Path("config/provinces.json").read_text(encoding="utf-8"))
    if len(config) != PROVINCE_COUNT:
        raise SystemExit(f"config/provinces.json phải có {PROVINCE_COUNT} tỉnh/thành, đang có {len(config)}")

    provinces, missing = [], []
    for item in config:
        key = f"v1/provinces/{item['slug']}/{item['slug']}.pmtiles"
        found = r2.head(endpoint, bucket, key)
        if not found or found["bytes"] <= 0:
            missing.append(key)
            continue
        province = {"slug": item["slug"], "name": item["name"], "file": key, "bytes": found["bytes"]}
        bbox = (built.get(item["slug"]) or {}).get("bbox")
        if bbox:
            province["bbox"] = bbox
        provinces.append(province)
    if missing:
        raise SystemExit("Thiếu object tỉnh/thành trên R2:\n" + "\n".join(missing))

    routing = r2.head(endpoint, bucket, ROUTING_KEY)

    # Repair catalog không phải lần build mới: giữ nguyên built_at_utc đã công bố.
    built_at = utc_now()
    previous = r2.read_text(endpoint, bucket, "catalog.json")
    if previous:
        try:
            built_at = json.loads(previous).get("built_at_utc") or built_at
        except json.JSONDecodeError:
            pass

    catalog = {
        "schema_version": 2,
        "source": "Geofabrik / OpenStreetMap",
        "bucket": bucket,
        "access": "private",
        "national": {
            "file": NATIONAL_KEY,
            "bytes": national["bytes"],
            "last_modified": national["last_modified"],
        },
        "provinces": provinces,
        "routing": None,
        "routing_uploaded": False,
        "routing_checked": "absent",
        "built_at_utc": built_at,
        "verified_at_utc": utc_now(),
        "verified_by": "r2-head-object",
    }
    national_tiles = (report.get("national") or {}).get("tiles")
    if national_tiles:
        catalog["national"]["tiles"] = national_tiles

    if routing:
        catalog["routing"] = {
            "file": ROUTING_KEY,
            "format": "valhalla",
            "archive": "tar.gz",
            "bytes": routing["bytes"],
            "last_modified": routing["last_modified"],
            "uploaded": True,
        }
        catalog["routing_uploaded"] = True
        catalog["routing_checked"] = "present"

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(catalog, ensure_ascii=False, indent=2)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(
        f"CATALOG bucket={bucket} national_bytes={catalog['national']['bytes']} "
        f"provinces={len(provinces)} routing={catalog['routing_checked']}"
    )


if __name__ == "__main__":
    main()
