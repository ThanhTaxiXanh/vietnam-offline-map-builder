# Hợp đồng dữ liệu cho ứng dụng

Tài liệu này mô tả thứ ứng dụng sẽ đọc từ hệ thống bản đồ hiện có. Không có mật khẩu
hoặc token nào trong tài liệu; token là của người dùng, nhập một lần trong Cài đặt và
lưu trong Keychain, không đưa vào mã nguồn hay commit.

## API (Cloudflare Worker, bucket để riêng tư)

| Đường dẫn | Quyền | Trả về |
|---|---|---|
| `GET /health` | công khai | `{"ok":true,"service":"vietnam-offline-map-api","authConfigured":true}` |
| `GET /catalog` | `Authorization: Bearer <token>` | `catalog.json` |
| `GET /objects/<key>` | `Authorization: Bearer <token>` | nội dung object, ví dụ `v1/provinces/ha-noi/ha-noi.pmtiles` |

Worker hiện trả toàn bộ object trong một lần. PMTiles chỉ cần một phần tệp khi xem,
nên bản online tải từng gói một lần rồi dùng lại; nếu sau này cần xem nhanh hơn thì
thêm hỗ trợ `Range` (206) cho Worker, không đổi key hay quyền.

## catalog.json (schema_version 2)

```json
{
  "schema_version": 2,
  "bucket": "vietnam-offline-maps",
  "access": "private",
  "national": {"file": "v1/national/vietnam.pmtiles", "bytes": 331310267,
               "last_modified": "2026-12-11T06:18:35+00:00"},
  "provinces": [{"slug": "ha-noi", "name": "Hà Nội",
                 "file": "v1/provinces/ha-noi/ha-noi.pmtiles", "bytes": 30809876}],
  "routing": {"file": "v1/routing/valhalla-tiles.tar.gz", "format": "valhalla",
              "archive": "tar.gz", "bytes": 0, "uploaded": true},
  "routing_uploaded": true,
  "routing_checked": "present",
  "built_at_utc": "...", "verified_at_utc": "...", "verified_by": "r2-head-object"
}
```

`slug` khớp `config/provinces.json`. `routing_checked` là `present` hoặc `absent`, và
được xác định bằng `head-object` trên R2, không dựa vào kết quả workflow.

## Kiểm tra toàn vẹn

`v1/report/map-verification.json` (do workflow `Verify Vietnam map packages` ghi) chứa,
cho từng gói: `file`, `bytes`, `sha256`, `verified`, `header` (zoom, tile, bounds).
Ứng dụng nên so `sha256` của tệp đã tải với giá trị này trước khi dùng.

## Chế độ online và offline

- Online (mặc định): đọc `catalog.json`, tải gói cần xem qua `/objects/<key>`, hiển thị
  bằng MapLibre từ tệp PMTiles đã tải hoặc đang tải dở.
- Offline (tùy chọn trong Cài đặt): tải sẵn một tỉnh/thành hoặc toàn quốc, hiển thị
  dung lượng mỗi gói và tổng dung lượng đã dùng, cho phép xóa từng gói.
- Kiểm tra phiên bản: so `verified_at_utc` của catalog với lần tải cuối; báo khi có bản mới.

## Định tuyến

Gói `v1/routing/valhalla-tiles.tar.gz` gồm `valhalla.json`, `valhalla_tiles/`
(tiles, `admins.sqlite`, `timezones.sqlite`) và `valhalla_tiles.tar`. Khi giải nén, ứng
dụng sửa bốn đường dẫn trong `valhalla.json` (`tile_dir`, `tile_extract`, `admin`,
`timezone`) cho khớp thư mục dữ liệu của mình.

Chạy Valhalla trong ứng dụng iOS là hạng mục riêng chưa làm: cần engine Valhalla dạng
thư viện cho iOS. Trước khi có nó, ứng dụng chỉ hiển thị bản đồ; định tuyến online có
thể dùng sau khi có dịch vụ phù hợp.


## Trạng thái dữ liệu đã xác minh

`Verify Vietnam map packages` chạy `pmtiles verify` trên từng gói tải từ R2 và ghi
`v1/report/map-verification.json`. Lần chạy ngày 11/12/2026: **35/35 gói hợp lệ**,
vector `mvt`, zoom 0–14, tổng 715.255.510 B (toàn quốc 331.310.267 B + 34 gói tỉnh
383.945.243 B; gói tỉnh đã giảm khoảng 41% so với bản cắt theo bounding box).

Ví dụ vài gói để đối chiếu khi ứng dụng tải về:

| Gói | Bytes | Tile |
|---|---|---|
| `v1/national/vietnam.pmtiles` | 331.310.267 | 415.793 |
| `v1/provinces/ha-noi/ha-noi.pmtiles` | 23.074.082 | 1.083 |
| `v1/provinces/ho-chi-minh/ho-chi-minh.pmtiles` | 25.102.808 | 2.008 |
| `v1/provinces/ca-mau/ca-mau.pmtiles` | 5.582.531 | 2.046 |

Gói tỉnh cắt theo polygon nên nhỏ hơn bản theo bounding box trước đây; dùng
`sha256` trong báo cáo làm căn cứ kiểm tra sau khi tải, không dùng kích thước cũ.


## Trang ứng dụng

Worker phục vụ `app/index.html` tại `/` và `/index.html`. Trang này công khai vì chỉ là
giao diện; mọi dữ liệu vẫn cần token.

`/objects/<key>` trả `206` kèm `content-range` khi có `Range`, nên PMTiles chỉ tải phần
cần xem thay vì cả tệp. `/catalog` và `/objects/` vẫn yêu cầu `Authorization: Bearer`.

Trong trình duyệt, pmtiles đọc tệp bằng `fetch`; trang thêm header Authorization cho
mọi request cùng origin tới `/objects/`, nên không phải sửa thư viện và token không
xuất hiện trong URL hay log.
