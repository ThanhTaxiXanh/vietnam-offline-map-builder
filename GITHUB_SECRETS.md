Secrets: CF_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY.
Variable: ADMIN_BOUNDARIES_URL (chỉ cần khi build_scope=all), URL GeoJSON/ZIP gồm 34 polygon; tên feature phải khớp config/provinces.json.

Tạo R2 S3 credentials giới hạn bucket vietnam-offline-maps, quyền object read/write. Không commit credentials. Worker API là tùy chọn: bind bucket là MAPS và đặt Worker secret MAP_API_TOKEN. Không bật r2.dev hoặc public bucket.
