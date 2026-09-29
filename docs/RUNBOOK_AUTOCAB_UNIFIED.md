# SỔ TAY VẬN HÀNH HỆ THỐNG HỢP NHẤT AUTOCAB (RUNBOOK)

Ngày ban hành: 30/09/2026. Phiên bản: 1.0.0 Unified.

---

## 1. Tổng quan kiến trúc hợp nhất

Hệ thống AutoCAB sau khi hợp nhất theo kế hoạch `PLAN_MERGE_HE_THONG_2026-09-29.md` gom toàn bộ năng lực từ **CAB Studio** (Giao diện rà soát hồ sơ, MOP bundle, review revision, frozen export) và **AutoCAB Core** (FastAPI backend, deterministic CAB rule engine, MOP linter, impact propagation, conflict detector, LLM advisor).

### Điểm truy cập và địa chỉ duy nhất
- **Giao diện chính (CAB Studio Shell)**: `http://127.0.0.1:8000/cab/` hoặc `http://127.0.0.1:8000/`
- **Dashboard DCIM & Topology nâng cao**: `http://127.0.0.1:8000/dcim`
- **Tài liệu API Swagger**: `http://127.0.0.1:8000/docs`
- **Endpoint kiểm tra sức khỏe (Health)**:
  - `GET /api/health`: Thông tin tổng thể app, chế độ hợp nhất, trạng thái advisor và graph.
  - `GET /api/health/live`: Liveness probe (Kubernetes/container).
  - `GET /api/health/ready`: Readiness probe (Advisor và CR repository sẵn sàng).
  - `GET /api/health/graph`: Trạng thái kết nối Neo4j (trả về 503 nếu graph offline).

---

## 2. Vận hành khởi động và dừng hệ thống

Hệ thống hỗ trợ 1 lệnh duy nhất để khởi động và 1 lệnh duy nhất để dừng.

### 2.1 Khởi động chế độ mặc định (Always-on / Pilot)
Không cần cài đặt hoặc khởi động Neo4j trước. Toàn bộ tính năng hồ sơ, lint, luật CAB, review và topology offline đều hoạt động bình thường:
```bash
cd /home/tu/Documents/AutoCAB/cloud-impact-lab
./scripts/start_autocab.sh
```

### 2.2 Khởi động chế độ có Graph Topology (Neo4j)
Khi cần kích hoạt engine lan truyền tác động toàn mạng và đối soát NetBox qua Neo4j:
```bash
cd /home/tu/Documents/AutoCAB/cloud-impact-lab
./scripts/start_autocab.sh --with-graph
```

### 2.3 Dừng hệ thống
Dừng tiến trình nhẹ nhàng và giải phóng tài nguyên:
```bash
cd /home/tu/Documents/AutoCAB/cloud-impact-lab
./scripts/stop_autocab.sh
```

---

## 3. Khởi động bằng Docker Compose

File `docker-compose.yml` đã được cấu hình các profile vận hành:

- **Chạy dịch vụ cơ bản (API + Advisor + Storage)**:
  ```bash
  docker compose up -d
  ```
- **Chạy đầy đủ kèm cụm Neo4j Graph**:
  ```bash
  docker compose --profile graph up -d
  ```

---

## 4. Dữ liệu và Lưu trữ

- **Cơ sở dữ liệu nghiệp vụ chính**: `data/autocab.db` (SQLite với WAL mode, foreign keys và schema migrations).
- **Kho file đính kèm / MOP gốc**: `data/artifacts/` (Lưu trữ theo mã băm nội dung SHA-256).
- **Hàng đợi tác vụ phân tích**: `data/advisor.db` (SQLite jobs queue với lease time và retry).
- **Cơ sở dữ liệu tương thích CAB Studio**: `data/cab/cab.sqlite3`.

### Di chuyển dữ liệu cũ (Data Migration)
Khi cần nạp dữ liệu lịch sử từ các phiên bản pilot cũ:
```bash
# Kiểm tra thử (Dry-run)
.venv/bin/python scripts/migrate_legacy_data.py --dry-run

# Thực hiện nạp chính thức (Idempotent)
.venv/bin/python scripts/migrate_legacy_data.py
```

### Sao lưu và Khôi phục (Backup & Restore Rehearsal)
```bash
# Diễn tập tạo bản sao lưu và kiểm tra tính toàn vẹn (PRAGMA integrity_check + SHA-256)
.venv/bin/python scripts/backup_restore.py rehearse

# Tạo bản sao lưu thủ công
.venv/bin/python scripts/backup_restore.py backup --output-dir data/backups

# Kiểm tra tính toàn vẹn của một file sao lưu bất kỳ
.venv/bin/python scripts/backup_restore.py verify data/backups/autocab_backup_YYYYMMDD_HHMMSS.tar.gz
```

---

## 5. Danh mục API chính sau hợp nhất

| Endpoint | Method | Chức năng | Nguồn gốc |
|---|---|---|---|
| `/api/crs` | GET | Lấy danh sách toàn bộ CR (đối soát từ tất cả nguồn) | CAB Studio |
| `/api/sync` | POST | Đồng bộ và quét tự động các thư mục hồ sơ CR | CAB Studio |
| `/api/import` | POST | Tải lên file MOP `.xlsx` đơn lẻ | CAB Studio |
| `/api/crs/{id}` | GET | Chi tiết hồ sơ CR, snapshot, MOP, review, advisory | CAB Studio |
| `/api/crs/{id}/simulate` | POST | Chạy kịch bản mô phỏng VIPA / IPMS | CAB Studio |
| `/api/crs/{id}/review` | POST | Ghi nhận đánh giá, phê duyệt, ý kiến rà soát | CAB Studio |
| `/api/crs/{id}/report` | GET | Xuất báo cáo Markdown thử nghiệm CAB | CAB Studio |
| `/api/workflow/snapshots` | POST | Nạp snapshot trực tiếp (In-process, không HTTP hop) | AutoCAB Pipeline |
| `/api/workflow/jobs` | POST | Đẩy job phân tích vào hàng đợi xử lý | AutoCAB Pipeline |
| `/api/impact/analyze` | POST | Phân tích lan truyền tác động trên đồ thị mạng | AutoCAB Core |
| `/api/impact/conflict-detection` | POST | Rà soát xung đột giữa nhiều CR đồng thời | AutoCAB Core |
