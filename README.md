# Vietnam Offline Map Builder

Tạo PMTiles toàn quốc, 34 gói tỉnh/thành theo bounding box và một bộ định tuyến Valhalla toàn quốc. GitHub Actions làm máy build; Cloudflare R2 lưu dữ liệu riêng tư.

## Thiết lập
Cloudflare bucket đã tạo: `vietnam-offline-maps` (APAC, private; r2.dev tắt).
GitHub Settings → Secrets and variables → Actions:
Secrets: `CF_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`.
Variable: `ADMIN_BOUNDARIES_URL` — URL GeoJSON hoặc ZIP gồm đúng 34 polygon ADM1 theo địa giới sau sắp xếp 2025, tên phải khớp `config/provinces.json`.

Tạo R2 S3 credentials chỉ có quyền object read/write trên bucket này. Không commit credentials, không bật public bucket/r2.dev.

## Chạy
Actions → Build Vietnam offline maps → Run workflow. Chạy `national` trước, sau đó `all`. Có thể bật `include_routing` để tạo một gói routing toàn quốc.

## Đầu ra
- `v1/national/vietnam.pmtiles`
- `v1/provinces/<slug>/<slug>.pmtiles`
- `v1/routing/valhalla-tiles.tar.gz`
- `catalog.json`

Gói tỉnh dùng bounding box, không clip polygon chính xác; có thể chứa dữ liệu vùng lân cận. Dùng routing quốc gia cho hành trình xuyên tỉnh.

## Giới hạn và giấy phép
Runner tiêu chuẩn có giới hạn RAM/ổ đĩa/thời gian; build toàn quốc có thể vượt giới hạn. 10 GB R2 Free không đảm bảo chứa hết dữ liệu. Workflow không tự xóa dữ liệu cũ hoặc nâng cấp dịch vụ trả phí. Chạy thử và xem báo cáo trước khi build toàn bộ.
Không tải hàng loạt tile từ máy chủ tile công cộng OSM. OSM theo ODbL, cần attribution: https://www.openstreetmap.org/copyright. Ranh giới hành chính có giấy phép riêng, kiểm tra trước khi phân phối.

Nguồn: Geofabrik https://download.geofabrik.de/asia/vietnam.html ; OCHA COD-AB https://data.humdata.org/dataset/cod-ab-vnm ; Planetiler https://github.com/onthegomap/planetiler ; PMTiles https://docs.protomaps.com/pmtiles/ ; Valhalla https://valhalla.github.io/valhalla/ .
