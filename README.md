# Vietnam Offline Map Builder

Tạo PMTiles toàn quốc, 34 gói tỉnh/thành cắt theo polygon ADM1 và một bộ định tuyến Valhalla toàn quốc. GitHub Actions làm máy build; Cloudflare R2 lưu dữ liệu riêng tư.

## Thiết lập
Cloudflare bucket đã tạo: `vietnam-offline-maps` (APAC, private; r2.dev tắt).
GitHub Settings → Secrets and variables → Actions:
Secrets: `CF_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`.
Variable: `ADMIN_BOUNDARIES_URL` — URL GeoJSON hoặc ZIP gồm đúng 34 polygon ADM1 theo địa giới sau sắp xếp 2025, tên phải khớp `config/provinces.json`.

Tạo R2 S3 credentials chỉ có quyền object read/write trên bucket này. Không commit credentials, không bật public bucket/r2.dev.

## Chạy
Actions → Build Vietnam offline maps → Run workflow. Chạy `national` trước, sau đó `all`. `routing` chỉ dựng lại bộ định tuyến, không dựng lại bản đồ. Chạy do push chỉ làm mới catalog: không tải PBF, không build lại bản đồ.

Dựng lại bộ định tuyến không cần bấm Run workflow: sửa `config/routing-build.trigger` rồi commit, workflow `Build Valhalla routing package` tự chạy và tự nghiệm thu trước khi tải lên.

Build toàn bộ cũng chạy được theo cách đó: tạo hoặc sửa `config/maps-build.trigger` (workflow chạy với `build_scope=all`, gồm cả routing). Sửa `.github/workflows/build.yml` không tự kích hoạt build.

## Xác minh gói bản đồ

`config/maps-verify.trigger` chạy `Verify Vietnam map packages`: tải lần lượt bản đồ toàn quốc và 34 gói tỉnh/thành từ R2, chạy `pmtiles verify`, đọc header (zoom, tile, bounds) và tính SHA-256. Kết quả in ra log, lưu thành artifact và ghi lên R2 ở `v1/report/map-verification.json`. Workflow chỉ xanh khi cả 35 gói hợp lệ, đúng khung Việt Nam và là vector tile `mvt`.

## Ứng dụng

Ứng dụng là một trang tĩnh `app/index.html`, do chính Worker phục vụ tại `/` nên cùng origin với API (không cần CORS, không cần thêm dịch vụ). `config/app-publish.trigger` tải trang lên R2 ở khóa `app/index.html`.

- **Online mặc định**: xem bản đồ toàn quốc qua PMTiles, Worker trả range request nên trình duyệt chỉ tải phần cần xem.
- **Token**: nhập một lần trong trang, lưu trong localStorage của máy. Không có token trong mã nguồn, không commit.
- **Offline là tùy chọn**: tải gói tỉnh/thành vào IndexedDB của trình duyệt, hiện dung lượng từng gói và tổng, xóa gói khi không dùng, xem lại khi mất mạng.

Cần **một lần cập nhật Worker** chỉ cho trang web mở bằng trình duyệt tại `/`: dán `cloudflare/worker.js` vào Cloudflare Dashboard → Worker `vietnam-offline-map-api` → Deploy. Bản đang chạy trả `{"error":"unauthorized"}` cho chính request mở trang, nên trang không hiện được. Ứng dụng Android không phụ thuộc bước này vì tự phục vụ trang trên máy. Không cần đổi Secret hay quyền bucket.

## Ứng dụng Android (Dart / Flutter)

Mã nguồn Dart nằm trong `mobile/`, dùng Flutter nên **cùng mã này build được cho iOS** sau, không phải viết lại.

- **Cài đặt**: địa chỉ API và `MAP_API_TOKEN`. Token ghi vào thư mục riêng của ứng dụng, không nằm trong mã nguồn, không commit.
- **Bản đồ**: ứng dụng tự mở một máy chủ nhỏ trên `127.0.0.1` phục vụ trang bản đồ và các gói `.pmtiles` đã tải, có hỗ trợ `Range`. Bản đồ hiện ngay trên máy và token không đi đâu cả; gói cần tải trước trong tab Gói bản đồ.
- **Gói bản đồ**: danh sách toàn quốc + 34 tỉnh/thành kèm dung lượng, tải về máy có thanh tiến trình, xóa từng gói, hiện tổng dung lượng đã dùng.

Build APK: sửa `config/android-build.trigger` rồi commit; workflow `Build Android app` tự sinh thư mục Android bằng Flutter của runner, chạy `flutter analyze`, build APK và để tệp `app-debug.apk` trong artifact `vietnam-map-android-debug` của lần chạy. Tải artifact đó trên điện thoại Android để cài (bản debug ký bằng khóa debug, chỉ để chạy thử; bản phát hành cần khóa ký riêng của bạn).

Vì chưa có thư mục cài đặt cố định, ứng dụng tự sửa bốn đường dẫn `mjolnir` trong `valhalla.json` sau khi giải nén gói routing về thư mục dữ liệu của ứng dụng; repo không phụ thuộc một đường dẫn cố định trên thiết bị.

## Kiểm tra và sửa catalog

`catalog.json` chỉ được tạo từ object đã kiểm tra thật trên R2 bằng `head-object` (`src/build_catalog.py`); script đọc `R2_BUCKET` và `CF_ACCOUNT_ID` từ biến môi trường. Thiếu một object bắt buộc thì bước catalog thất bại thay vì ghi số liệu sai, và lỗi kiểm tra object không bị coi là "routing không tồn tại".

- `Repair Vietnam map catalog`: kiểm kê R2 (`src/inspect_r2.py`) rồi tạo lại catalog, không build lại bản đồ.
- `Inspect Valhalla routing package`: tải gói routing đã publish và kiểm tra đủ `valhalla_tiles.tar`, `admins.sqlite`, `timezones.sqlite` cùng đường dẫn trong `valhalla.json`, rồi **chạy Valhalla từ chính gói đó** và yêu cầu một hành trình Hà Nội → TP. Hồ Chí Minh. Workflow chỉ xanh khi gói thật sự trả lời được yêu cầu định tuyến, không chỉ khi tệp tồn tại.

Cả hai workflow chỉ đọc dữ liệu bản đồ. Danh sách object và trạng thái routing nằm trong artifact `vietnam-offline-map-inventory` và `vietnam-offline-map-routing-inventory`.

## Đầu ra
- `v1/national/vietnam.pmtiles`
- `v1/provinces/<slug>/<slug>.pmtiles`
- `v1/routing/valhalla-tiles.tar.gz` — gồm `valhalla.json`, `valhalla_tiles/` (tiles, `admins.sqlite`, `timezones.sqlite`) và `valhalla_tiles.tar` cho Valhalla nạp nhanh.
- `catalog.json`

`valhalla.json` trong archive trỏ tới `/data/valhalla` (mặc định, đổi bằng biến `VALHALLA_INSTALL_DIR` khi build). Đây chỉ là đường dẫn dùng lúc kiểm tra; ứng dụng sửa lại bốn đường dẫn `mjolnir` cho khớp thư mục dữ liệu của mình khi giải nén.

Gói PMTiles dùng **schema OpenMapTiles** (Planetiler mặc định), không phải schema protomaps. Metadata của gói toàn quốc liệt kê 16 lớp: `water`, `waterway`, `landcover`, `landuse`, `park`, `building`, `transportation` (đường), `transportation_name` (tên đường, `ref`), `boundary` (ranh giới theo `admin_level`), `place` (tên quốc gia/đô thị), `water_name`, `poi`, `aeroway`, `aerodrome_label`, `mountain_peak`, `housenumber`. Kiểu hiển thị trong `app/index.html` vẽ theo đúng các lớp này.

Đã đọc tile thật để kiểm tra: `transportation_name` có tên đường tiếng Việt (ví dụ "Phố Xã Đàn", "Đường Hồng Hà") và số hiệu (CT.03) từ zoom 10–12, nhưng `place` **chỉ có** `country`, `city`, `town`, `village` và lớp `boundary` không có tên — nên tên tỉnh/thành không nằm trong gói. Vì vậy `config/labels-build.trigger` chạy `Build province labels`: sinh 34 điểm nhãn từ polygon ADM1 và tải lên `v1/labels/provinces.geojson`; ứng dụng đọc tệp này để hiện tên tỉnh/thành, giữ lại trên máy sau lần đầu.

Gói tỉnh được cắt từ bản đồ toàn quốc theo polygon ADM1 (`pmtiles extract --region`), không theo hình chữ nhật bao quanh. Tile nằm trên đường biên vẫn có thể chứa dữ liệu của tỉnh lân cận, vì PMTiles chọn tile theo polygon nhưng không cắt hình học bên trong từng tile. Dùng routing quốc gia cho hành trình xuyên tỉnh.

Cắt lại 34 gói tỉnh không cần dựng lại bản đồ toàn quốc: sửa `config/provinces-build.trigger`, workflow `Rebuild province packages by polygon` tải bản đồ toàn quốc từ R2, cắt từng tỉnh, chạy `pmtiles verify` và chỉ tải lên khi cả 34 gói hợp lệ. Gói bị coi là cắt sai và dừng lại nếu bounds của gói lệch khung polygon của chính tỉnh đó (quá 0,75°) hoặc gói nhỏ hơn 100 KB.

## Giới hạn và giấy phép
Runner tiêu chuẩn có giới hạn RAM/ổ đĩa/thời gian; build toàn quốc có thể vượt giới hạn. 10 GB R2 Free không đảm bảo chứa hết dữ liệu. Workflow không tự xóa dữ liệu cũ hoặc nâng cấp dịch vụ trả phí. Chạy thử và xem báo cáo trước khi build toàn bộ.
Không tải hàng loạt tile từ máy chủ tile công cộng OSM. OSM theo ODbL, cần attribution: https://www.openstreetmap.org/copyright. Ranh giới hành chính có giấy phép riêng, kiểm tra trước khi phân phối.

Nguồn: Geofabrik https://download.geofabrik.de/asia/vietnam.html ; OCHA COD-AB https://data.humdata.org/dataset/cod-ab-vnm ; Planetiler https://github.com/onthegomap/planetiler ; PMTiles https://docs.protomaps.com/pmtiles/ ; Valhalla https://valhalla.github.io/valhalla/ .
