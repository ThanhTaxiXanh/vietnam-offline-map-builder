"""Tạo điểm nhãn cho 34 tỉnh/thành từ polygon ADM1 và tải lên R2.

Gói PMTiles dùng schema OpenMapTiles: lớp `boundary` không có tên và lớp `place`
chỉ có country/city/town/village, không có `state`. Vì vậy tên tỉnh/thành phải
đến từ một lớp nhãn riêng, sinh từ chính ranh giới ADM1 của dự án.
"""
import json
import pathlib

import r2
from build_maps import matched, walk

BOUNDARIES_KEY = "source/vnm_admin_boundaries.geojson.zip"
LABELS_KEY = "v1/labels/provinces.geojson"
PROVINCE_COUNT = 34


def main():
    endpoint, bucket = r2.configuration()

    zip_path = pathlib.Path("build/boundaries.zip")
    r2.download(endpoint, bucket, BOUNDARIES_KEY, str(zip_path))

    pairs = matched(zip_path)
    if len(pairs) != PROVINCE_COUNT:
        raise SystemExit(f"Cần {PROVINCE_COUNT} tỉnh/thành, nhận {len(pairs)}")

    features = []
    for item, feature in pairs:
        bbox = [float("inf"), float("inf"), float("-inf"), float("-inf")]
        walk((feature.get("geometry") or {}).get("coordinates"), bbox)
        if bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
            raise SystemExit("Khung polygon lỗi: " + item["name"])
        # Tâm khung của polygon: đủ tốt cho một điểm nhãn, và luôn nằm trong
        # khung bao của tỉnh nên nhãn không rơi ra ngoài bản đồ.
        lon = round((bbox[0] + bbox[2]) / 2, 5)
        lat = round((bbox[1] + bbox[3]) / 2, 5)
        features.append({
            "type": "Feature",
            "properties": {"slug": item["slug"], "name": item["name"]},
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
        })

    collection = {"type": "FeatureCollection", "features": features}
    out = pathlib.Path("build/provinces-labels.geojson")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(collection, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"LABELS count={len(features)}")
    for feature in features:
        print(f"LABEL {feature['properties']['slug']} {feature['properties']['name']} "
              f"{feature['geometry']['coordinates']}")

    upload = r2.aws(endpoint, "s3", "cp", str(out), f"s3://{bucket}/{LABELS_KEY}",
                    "--content-type", "application/geo+json")
    if upload.returncode != 0:
        raise SystemExit("Không tải được nhãn tỉnh lên R2: " + (upload.stderr or "").strip())
    head = r2.head(endpoint, bucket, LABELS_KEY)
    print(f"LABELS_UPLOADED key={LABELS_KEY} bytes={head['bytes'] if head else 0}")


if __name__ == "__main__":
    main()
