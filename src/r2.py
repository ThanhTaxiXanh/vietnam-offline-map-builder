"""Truy cập bucket R2 qua awscli, dùng biến môi trường của GitHub Actions.

Không có token trong mã nguồn. Lỗi thật (endpoint sai, thiếu quyền) phải được ném
ra, không được ghi thành "object không tồn tại" như bản sửa trước đây.
"""
import json
import os
import subprocess
import tempfile


def configuration():
    account = os.environ.get("CF_ACCOUNT_ID", "").strip()
    bucket = os.environ.get("R2_BUCKET", "").strip()
    for name, value in (("CF_ACCOUNT_ID", account), ("R2_BUCKET", bucket)):
        # Giá trị còn chứa "${...}" nghĩa là shell chưa mở rộng biến; dừng ngay.
        if not value or "${" in value:
            raise SystemExit(f"{name} chưa có giá trị thật: {value!r}")
    return f"https://{account}.r2.cloudflarestorage.com", bucket


def aws(endpoint, *args):
    return subprocess.run(
        ["aws", "--endpoint-url", endpoint] + [str(a) for a in args],
        capture_output=True, text=True,
    )


def _missing(err):
    return "404" in err or "Not Found" in err or "NoSuchKey" in err


def head(endpoint, bucket, key):
    """{'bytes', 'last_modified'} của object, hoặc None khi R2 không có object."""
    p = aws(endpoint, "s3api", "head-object", "--bucket", bucket, "--key", key, "--output", "json")
    if p.returncode != 0:
        err = (p.stderr or "").strip()
        if _missing(err):
            return None
        raise SystemExit(f"Không kiểm tra được {key}: {err}")
    data = json.loads(p.stdout or "{}")
    return {"bytes": int(data["ContentLength"]), "last_modified": data.get("LastModified")}


def list_objects(endpoint, bucket, prefix=""):
    """Danh sách object, hoặc None khi credentials không có quyền ListBucket."""
    items, token = [], None
    while True:
        args = ["s3api", "list-objects-v2", "--bucket", bucket, "--output", "json"]
        if prefix:
            args += ["--prefix", prefix]
        if token:
            args += ["--continuation-token", token]
        p = aws(endpoint, *args)
        if p.returncode != 0:
            err = (p.stderr or "").strip()
            if "AccessDenied" in err or "403" in err:
                return None
            raise SystemExit(f"Không liệt kê được prefix {prefix or '/'}: {err}")
        data = json.loads(p.stdout or "{}")
        for item in data.get("Contents") or []:
            items.append({
                "key": item["Key"],
                "bytes": int(item["Size"]),
                "last_modified": item.get("LastModified"),
            })
        token = data.get("NextContinuationToken")
        if not data.get("IsTruncated") or not token:
            return items


def read_text(endpoint, bucket, key):
    """Nội dung object nhỏ (catalog hiện có), hoặc None nếu không có."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "object")
        p = aws(endpoint, "s3api", "get-object", "--bucket", bucket, "--key", key, path)
        if p.returncode != 0:
            err = (p.stderr or "").strip()
            if _missing(err):
                return None
            raise SystemExit(f"Không đọc được {key}: {err}")
        with open(path, encoding="utf-8") as handle:
            return handle.read()


def download(endpoint, bucket, key, path):
    """Tải object về đĩa; trả về số byte đã tải."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    p = aws(endpoint, "s3", "cp", f"s3://{bucket}/{key}", path)
    if p.returncode != 0:
        raise SystemExit(f"Không tải được {key}: {(p.stderr or '').strip()}")
    return os.path.getsize(path)
