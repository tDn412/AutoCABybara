# AutoCAB workspace

Repository này chứa hai thành phần chạy độc lập và vùng tài liệu dùng chung:

- `cloud-impact-lab/`: ứng dụng AutoCAB chính (FastAPI, Neo4j và giao diện tĩnh).
- `cab-assistant/cab_mock/`: CAB Studio chạy cục bộ với SQLite và dữ liệu mô phỏng.
- `cab-assistant/CR_NORMAL_IP_*`: corpus hồ sơ CR dùng cho CAB Studio.
- `analysis/`: kế hoạch hợp nhất hệ thống.
- `cloud-impact-lab/docs/`: quy định CAB, tài liệu kiến trúc và hướng dẫn kỹ thuật.
- `scripts/`: công cụ sinh tài liệu ở cấp workspace.

## Kiểm thử nhanh

```bash
cd cloud-impact-lab
.venv/bin/pytest tests -q

cd ../cab-assistant/cab_mock
../../cloud-impact-lab/.venv/bin/python -m unittest discover -s tests -v
```

Hai ứng dụng có entrypoint và vòng đời chạy riêng. Không đặt output runtime, cache, lockfile Office hoặc dự án không liên quan vào workspace này.

## Chạy và dừng

Từ thư mục repository, chạy AutoCAB Core và Neo4j:

```bash
cd cloud-impact-lab
cp .env.example .env  # chỉ lần đầu; chỉnh cấu hình local trước khi chạy
docker compose up -d --build neo4j cab-impact-api
# Dừng, giữ volume dữ liệu:
docker compose down
```

Giao diện Core: http://127.0.0.1:8000. CAB Studio chạy ở terminal riêng:

```bash
cd cab-assistant/cab_mock  # từ thư mục gốc repository
../../cloud-impact-lab/.venv/bin/python server.py --port 8765
```

Giao diện Studio: http://127.0.0.1:8765; dừng bằng Ctrl+C. Cần tạo `.venv` và cài requirements của cả hai app khi clone mới. Cách nối Advisor ở [README CAB Studio](cab-assistant/cab_mock/README.md).

## Phạm vi bản đưa lên Git

Hai app được lưu bằng file thông thường trong cùng repository, không cần clone submodule. Cấu hình và dữ liệu runtime được tạo ở máy chạy. Giữ corpus MOP/Guide/test vì ứng dụng và kiểm thử dùng chúng; loại báo cáo xuất Word/PDF trùng, bản scan tham khảo, ảnh render báo cáo và lịch sử nghiên cứu dư khỏi bản phát hành source này. Các bản local vẫn được giữ ở workspace gốc.

[Kế hoạch merge hệ thống](analysis/integration-autocab-into-bo-ip/PLAN_MERGE_HE_THONG_2026-09-29.md).
