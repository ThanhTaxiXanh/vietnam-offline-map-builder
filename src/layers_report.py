"""In các lớp và trường có trong metadata của một gói PMTiles trên R2.

Chỉ đọc phần đầu và phần metadata (hai range request nhỏ), không tải cả gói.
Dùng để biết chắc tên lớp và tên trường trước khi viết kiểu hiển thị, thay vì đoán.
"""
import argparse
import gzip
import json
import pathlib
import struct
import tempfile

import r2

NATIONAL_KEY = "v1/national/vietnam.pmtiles"


def range_bytes(endpoint, bucket, key, start, length):
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "chunk"
        result = r2.aws(
            endpoint, "s3api", "get-object",
            "--bucket", bucket,
            "--key", key,
            "--range", f"bytes={start}-{start + length - 1}",
            str(path),
        )
        if result.returncode != 0:
            raise SystemExit(f"Không đọc được {key}: {(result.stderr or '').strip()}")
        return path.read_bytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", default=NATIONAL_KEY)
    args = parser.parse_args()

    endpoint, bucket = r2.configuration()
    head = range_bytes(endpoint, bucket, args.key, 0, 16384)
    if head[0:2] != b"PM":
        raise SystemExit("Tệp không phải PMTiles (thiếu magic number)")

    version = head[7]
    metadata_offset, metadata_length = struct.unpack_from("<QQ", head, 24)
    internal_compression = head[97]
    tile_type = head[99]
    minzoom, maxzoom = head[100], head[101]

    print(f"PACKAGE key={args.key}")
    print(
        f"HEADER spec={version} tile_type={tile_type} "
        f"internal_compression={internal_compression} zoom={minzoom}-{maxzoom}"
    )
    print(f"METADATA offset={metadata_offset} length={metadata_length}")

    raw = range_bytes(endpoint, bucket, args.key, metadata_offset, metadata_length)
    if internal_compression == 2:
        raw = gzip.decompress(raw)
    metadata = json.loads(raw.decode("utf-8"))

    layers = metadata.get("vector_layers") or []
    print(f"LAYERS count={len(layers)}")
    for layer in layers:
        fields = layer.get("fields") or {}
        print(
            f"LAYER {layer.get('id')} "
            f"minzoom={layer.get('minzoom')} maxzoom={layer.get('maxzoom')} "
            f"fields={','.join(sorted(fields))}"
        )
    print(f"ATTRIBUTION {metadata.get('attribution')}")
    print(f"DESCRIPTION {metadata.get('description')}")
    print(f"NAMES {metadata.get('name')}")


if __name__ == "__main__":
    main()
