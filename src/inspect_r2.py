"""Kiểm kê object thực tế trên R2 và xác định chính xác trạng thái gói routing.

Chỉ đọc: không tải lên, không ghi đè, không xóa object nào. Kết quả in ra log
của GitHub Actions và lưu thành JSON để đối chiếu với báo cáo bàn giao.
"""
import argparse
import json
import os
import pathlib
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


def inspect_archive(path):
    """Cấu trúc archive Valhalla: số entry, thư mục gốc, admin/timezone, tile extract."""
    summary = {"bytes": os.path.getsize(path)}
    top, entries = set(), 0
    admin = tz_world = extract = config = None
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            entries += 1
            name = member.name
            while name.startswith("./"):
                name = name[2:]
            top.add(name.split("/")[0])
            if name.endswith("admin.sqlite"):
                admin = name
            elif name.endswith("tz_world.sqlite"):
                tz_world = name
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
        "top_level": sorted(top),
        "admin_sqlite": admin,
        "tz_world_sqlite": tz_world,
        "tile_extract": extract,
    })
    mjolnir = (config or {}).get("mjolnir") or {}
    if mjolnir:
        summary["config_paths"] = {
            key: mjolnir.get(key)
            for key in ("tile_dir", "tile_extract", "admin", "timezone", "concurrency")
        }
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="build/r2-inventory.json")
    parser.add_argument("--download", help="tải archive routing về đây để kiểm tra cấu trúc bên trong")
    args = parser.parse_args()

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
            archive = inspect_archive(args.download)
            inventory["routing"]["archive"] = archive
            print(
                f"ROUTING_ARCHIVE entries={archive['entries']} top_level={archive['top_level']} "
                f"admin_sqlite={archive['admin_sqlite']} tz_world_sqlite={archive['tz_world_sqlite']} "
                f"tile_extract={'yes' if archive['tile_extract'] else 'no'}"
            )
            if archive.get("config_paths"):
                print(f"ROUTING_CONFIG {json.dumps(archive['config_paths'], ensure_ascii=False)}")
        else:
            print("ROUTING_DOWNLOAD skipped: object không tồn tại trên R2")
            inventory["routing"]["archive"] = None

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"INVENTORY_WRITTEN {out}")


if __name__ == "__main__":
    main()
