"""Kiểm kê object thực tế trên R2 và xác định chính xác trạng thái gói routing.

Chỉ đọc: không tải lên, không ghi đè, không xóa object nào. Kết quả in ra log
của GitHub Actions và lưu thành JSON để đối chiếu với báo cáo bàn giao.
"""
import argparse
import json
import os
import pathlib
import sys
import tarfile

import r2

NATIONAL_KEY = "v1/national/vietnam.pmtiles"
ROUTING_KEY = "v1/routing/valhalla-tiles.tar.gz"
BOUNDARIES_KEY = "source/vnm_admin_boundaries.geojson.zip"
GROUPS = ("source/", "v1/national/", "v1/provinces/", "v1/routing/")


def group_of(key):
    for group in GROUPS:
        if key.startswith(group):
            return group
    return "other"


def inspect_archive(path, install_dir=None):
    """Cấu trúc archive Valhalla: số entry, tile, admin/timezone, tile extract, config."""
    summary = {"bytes": os.path.getsize(path)}
    top, entries, tiles = set(), 0, 0
    admin = timezone = extract = config = None
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            entries += 1
            name = member.name
            while name.startswith("./"):
                name = name[2:]
            top.add(name.split("/")[0])
            if name.endswith(".gph"):
                tiles += 1
            elif name.endswith(("admin.sqlite", "admins.sqlite")):
                admin = name
            elif name.endswith(("tz_world.sqlite", "timezones.sqlite")):
                timezone = name
            elif name.endswith("valhalla_tiles.tar"):
                extract = {"name": name, "bytes": member.size}
            elif name.endswith("valhalla.json") and config is None:
                handle = archive.extractfile(member)
                try:
                    config = json.loads(handle.read().decode("utf-8"))
                except (AttributeError, ValueError):
                    config = None
    summary.update({
        "entries": entries,
        "tiles": tiles,
        "top_level": sorted(top),
        "admin_sqlite": admin,
        "timezone_sqlite": timezone,
        "tile_extract": extract,
    })
    mjolnir = (config or {}).get("mjolnir") or {}
    if mjolnir:
        summary["config_paths"] = {
            key: mjolnir.get(key)
            for key in ("tile_dir", "tile_extract", "admin", "timezone", "concurrency")
        }
    summary["problems"] = archive_problems(summary, install_dir)
    return summary


def archive_problems(summary, install_dir=None):
    """Lỗi khiến gói routing không dùng được trên thiết bị."""
    problems = []
    if summary["entries"] == 0:
        problems.append("archive rỗng")
    if not summary["tiles"]:
        problems.append("không có tile .gph nào")
    if not summary["tile_extract"]:
        problems.append("thiếu valhalla_tiles.tar (Valhalla nạp tile chậm hoặc không nạp)")
    if not summary["admin_sqlite"]:
        problems.append("thiếu admin.sqlite (mất thuộc tính ranh giới hành chính)")
    if not summary["timezone_sqlite"]:
        problems.append("thiếu timezones.sqlite (mất thuộc tính theo giờ)")
    paths = summary.get("config_paths") or {}
    if not paths:
        problems.append("không đọc được mjolnir trong valhalla.json")
    # concurrency chỉ ảnh hưởng tốc độ build, không cần cho lúc chạy.
    for key in ("tile_dir", "tile_extract", "admin", "timezone"):
        value = paths.get(key)
        if not value:
            problems.append(f"valhalla.json thiếu mjolnir.{key}")
        elif str(value).startswith("/work"):
            problems.append(f"mjolnir.{key} còn trỏ đường dẫn build: {value}")
        elif install_dir and not str(value).startswith(install_dir.rstrip("/") + "/"):
            problems.append(f"mjolnir.{key} không nằm trong {install_dir}: {value}")
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="build/r2-inventory.json")
    parser.add_argument("--download", help="tải archive routing về đây để kiểm tra cấu trúc bên trong")
    parser.add_argument("--archive", help="kiểm tra một archive có sẵn trên đĩa, không đọc R2")
    parser.add_argument("--install-dir", default=os.environ.get("VALHALLA_INSTALL_DIR", "/data/valhalla"))
    parser.add_argument("--require-complete", action="store_true",
                        help="thất bại nếu gói routing thiếu tệp bắt buộc hoặc sai đường dẫn")
    args = parser.parse_args()

    if args.archive:
        # Kiểm tra gói vừa build trước khi tải lên: không đụng tới R2.
        archive = inspect_archive(args.archive, args.install_dir)
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"archive": archive}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"ROUTING_ARCHIVE_LOCAL entries={archive['entries']} tiles={archive['tiles']} "
            f"admin_sqlite={archive['admin_sqlite']} timezone_sqlite={archive['timezone_sqlite']} "
            f"tile_extract={'yes' if archive['tile_extract'] else 'no'} bytes={archive['bytes']}"
        )
        for problem in archive["problems"]:
            print(f"ROUTING_PROBLEM {problem}")
        if args.require_complete and archive["problems"]:
            return 1
        return 0

    endpoint, bucket = r2.configuration()

    objects = r2.list_objects(endpoint, bucket, "")
    listing_allowed = objects is not None
    if objects is None:
        # R2 S3 credentials "Object Read & Write" có thể không kèm ListBucket:
        # kiểm tra từng key đã biết bằng head-object thay vì bỏ qua bước kiểm kê.
        config = json.loads(pathlib.Path("config/provinces.json").read_text(encoding="utf-8"))
        keys = ["catalog.json", NATIONAL_KEY, ROUTING_KEY, BOUNDARIES_KEY]
        keys += [f"v1/provinces/{p['slug']}/{p['slug']}.pmtiles" for p in config]
        objects = []
        for key in keys:
            found = r2.head(endpoint, bucket, key)
            if found:
                objects.append({"key": key, "bytes": found["bytes"], "last_modified": found["last_modified"]})
    objects.sort(key=lambda item: item["key"])

    for item in objects:
        print(f"{item['bytes']:>12}  {item.get('last_modified')}  {item['key']}")

    groups = {}
    for group in GROUPS + ("other",):
        members = [item for item in objects if group_of(item["key"]) == group]
        groups[group] = {
            "count": len(members),
            "bytes": sum(item["bytes"] for item in members),
            "keys": [item["key"] for item in members],
        }

    routing = [item for item in objects if item["key"] == ROUTING_KEY]
    inventory = {
        "bucket": bucket,
        "listing_allowed": listing_allowed,
        "objects": objects,
        "groups": groups,
        "routing": {
            "key": ROUTING_KEY,
            "object": routing[0] if routing else None,
            "status": "present" if routing else "absent",
            "other_routing_keys": [
                item["key"] for item in objects
                if item["key"].startswith("v1/routing/") and item["key"] != ROUTING_KEY
            ],
        },
    }
    print(f"INVENTORY bucket={bucket} objects={len(objects)} list_allowed={listing_allowed}")
    print(
        f"ROUTING key={ROUTING_KEY} status={inventory['routing']['status']} "
        f"bytes={routing[0]['bytes'] if routing else 0} "
        f"other_keys={len(inventory['routing']['other_routing_keys'])}"
    )

    if args.download:
        if routing:
            size = r2.download(endpoint, bucket, ROUTING_KEY, args.download)
            print(f"ROUTING_DOWNLOAD bytes={size} path={args.download}")
            archive = inspect_archive(args.download, args.install_dir)
            inventory["routing"]["archive"] = archive
            print(
                f"ROUTING_ARCHIVE entries={archive['entries']} tiles={archive['tiles']} "
                f"top_level={archive['top_level']} admin_sqlite={archive['admin_sqlite']} "
                f"timezone_sqlite={archive['timezone_sqlite']} "
                f"tile_extract={'yes' if archive['tile_extract'] else 'no'}"
            )
            if archive.get("config_paths"):
                print(f"ROUTING_CONFIG {json.dumps(archive['config_paths'], ensure_ascii=False)}")
            if archive["problems"]:
                for problem in archive["problems"]:
                    print(f"ROUTING_PROBLEM {problem}")
            else:
                print(f"ROUTING_ARCHIVE_COMPLETE install_dir={args.install_dir}")
        else:
            print("ROUTING_DOWNLOAD skipped: object không tồn tại trên R2")
            inventory["routing"]["archive"] = None

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"INVENTORY_WRITTEN {out}")

    if args.require_complete:
        if not routing:
            print("ROUTING_INCOMPLETE không có object routing trên R2")
            return 1
        problems = (inventory["routing"].get("archive") or {}).get("problems") or []
        if not inventory["routing"].get("archive"):
            print("ROUTING_INCOMPLETE chưa kiểm tra archive (thiếu --download)")
            return 1
        if problems:
            print(f"ROUTING_INCOMPLETE {len(problems)} lỗi")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
