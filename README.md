# Retrieval-Augmented Change Review and Topology-Aware Risk Assessment for Hyperscale Networks

> **AutoCAB — Nền tảng thẩm định rủi ro thay đổi tự động (Deterministic Change Advisory Board)**  
> Phân mảng Mạng IP (Back Office IP — TT VHKTTC, Viettel Networks) bao quát các phân mạng: **IPBN, MPBN, DCN, INTRANET, METRO và Cloud Interconnect**, tuân thủ nghiêm ngặt **Quy định số 1703/QĐ-VTNet**.

---

## 1. Sơ đồ kiến trúc toàn trình (Architecture Schema)

Dưới đây là sơ đồ kiến trúc chuẩn hóa toàn trình của hệ thống AutoCAB, phân tách 7 phân khu (pipelines) dữ liệu và quy trình xử lý, đối chiếu trực tiếp giữa mã nguồn hiện hữu (`ĐÃ CÓ CODE`), module độc lập (`MỘT PHẦN`) và hợp đồng tích hợp nguồn (`KẾ HOẠCH`):

![AutoCAB Architecture Schema 2026](docs/images/autocab_architecture_schema_2026.png)

*Sơ đồ độ phân giải cao 300 DPI:* [`docs/images/autocab_architecture_schema_2026.png`](docs/images/autocab_architecture_schema_2026.png)  
*Script sinh sơ đồ đồ họa:* [`scripts/generate_architecture_schema.py`](scripts/generate_architecture_schema.py)  
*Báo cáo tiến độ & hiện trạng mã nguồn:* [`docs/AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md`](docs/AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md)

---

## 2. Nguyên lý cốt lõi & Cơ chế Zero AI Hallucination

Một trong những yêu cầu nghiêm ngặt nhất của công tác quản lý thay đổi (Change Management) tại Viettel Networks là **tính bất biến, minh bạch và có thể giải trình 100% (Explainability)**. AutoCAB thiết lập các nguyên lý thiết kế:

1. **Bộ máy đánh giá hoàn toàn tất định (100% Deterministic Engine):**
   - Mọi quy định tại **Quyết định 1703/QĐ-VTNet** (khung giờ giới nghiêm, cô lập trước reboot, đối xứng rollback 1:1, kiểm soát tỷ lệ node cùng khu vực) được mã hóa bằng các luật logic toán học và Cypher graph queries.
   - **Tuyệt đối không sử dụng LLM để đưa ra quyết định thẩm định CAB.**
2. **Cô lập vai trò của AI/LLM ở tầng Intake (AI Isolation):**
   - Trí tuệ nhân tạo (DeepSeek-V4.1-Flash / Hybrid Extractor) chỉ đóng vai trò trợ lý bóc tách cú pháp CLI viễn thông đa nhà cung cấp (Cisco IOS-XR, Huawei VRP, Juniper JunOS, FortiOS) khi regex gặp câu lệnh phức tạp.
   - Đầu ra của bộ bóc tách bắt buộc phải đi qua Pydantic schema validation (`BOIPNormalizedCR`) trước khi được đưa vào bộ máy thẩm định.
3. **Phân tách Đồ thị Master và Đồ thị Phân tích (Master Graph vs. Impact Graph):**
   - **Master Graph (Neo4j):** Lưu trữ hiện trạng thực tế của mạng (Source-of-truth: Topology, Site, Rack, Device, Interface, VRF, BGP, Redundancy Pair).
   - **Impact Graph (In-Memory Simulation):** Mô phỏng ảnh hưởng của CR trong bộ nhớ. Trạng thái lỗi không bao giờ ghi đè lên Master Graph, đảm bảo các phiên thẩm định độc lập tuyệt đối không gây ô nhiễm dữ liệu lẫn nhau.
   - Kết quả thẩm định được lưu vết thành bản ghi kiểm toán bất biến (`ImpactAnalysis` / `ImpactFinding`).

---

## 3. Bối cảnh nghiệp vụ & Phạm vi áp dụng

- **Đơn vị áp dụng:** Trung tâm Vận hành Khai thác Toàn cầu (TT VHKTTC) — Viettel Networks.
- **Phân mảng nghiệp vụ:** Mạng IP viễn thông & CNTT:
  - **IPBN / MPBN:** Mạng trục truyền tải IP cốt lõi quốc gia và mạng truyền dẫn gói đa dịch vụ.
  - **DCN / INTRANET:** Mạng trung tâm dữ liệu nội bộ và mạng truyền dẫn văn phòng/vận hành.
  - **METRO:** Mạng truyền dẫn đô thị, kết nối aggregation và access node.
  - **Cloud Interconnect:** Hạ tầng kết nối đa vùng Viettel Cloud / OpenStack / NetBox DCIM.
- **Loại hình CR hỗ trợ:**
  - **CR Thủ công (Manual CLI via GatePro):** Hồ sơ gồm MOP Excel (tiền kiểm, thực thi, rollback, postcheck, formtest, KPI) và file thuyết minh GUIDE Word (.docx).
  - **CR VIPA:** Kịch bản tác động tự động hóa đóng gói theo template `.xlsx` và package `.zip`.
- **Mục tiêu hiệu năng:**
  - Tự động thẩm định hồ sơ MOP phức tạp trong **dưới 10 giây**.
  - Bắt chặn 100% lỗi sơ suất chủ quan: quên cô lập lưu lượng trước khi reload/reboot, thiếu câu lệnh rollback đối ứng, sót tham số template (`<IP>`, `[vlan-id]`), tác động vi phạm giờ giới nghiêm.

---

## 4. Chi tiết 7 phân khu kiến trúc (7 Core Pipelines)

### Pipeline 1: CR Intake & Ingestion Pipeline (Tiếp nhận & Bóc tách)
- **Nguồn đầu vào:** Thư mục hồ sơ cục bộ (`CR Local Folder`), Webhook cổng thay đổi (`CR Portal API`), hoặc tệp đóng gói (`VIPA Package`).
- **Thành phần:**
  - `FastAPI Service` (`app/api/cr_packages.py`): Endpoint `/api/cr-packages/process` tiếp nhận và điều phối luồng xử lý.
  - `File Inventory & SHA-256` (`app/intake/classifier.py`): Nhận diện chữ ký số, băm SHA-256 phát hiện hồ sơ trùng lặp, phân loại tài liệu (MOP, GUIDE, Checklist, Formtest, KPI).
  - `Quarantine / Alert Queue`: Cách ly tài liệu hỏng, định dạng file lạ hoặc lỗi font chữ Unicode ẩn.
  - `MOP & GUIDE Parser` (`app/mop/parser.py`): Parser tất định dựa trên `openpyxl` và `python-docx`.
  - `BO IP Extractor` (`app/parsers/bo_ip_extractor.py`): Trích xuất cú pháp lệnh nâng cao bằng DeepSeek-V4.1-Flash (Modal) kèm bộ fallback Regex.

### Pipeline 2: Topology & Master Graph Pipeline (Hạ tầng DCIM / NetBox)
- **Nguồn Topology:**
  - Dữ liệu xuất từ NetBox DCIM 3.1.7 (`NetBox 3.1.7 Export`).
  - Dữ liệu phòng Lab / Fixtures giả lập (`Seed Topology`).
  - Kế hoạch tương lai: Luồng BGP/LLDP/SNMP thời gian thực (`Live IP Topology`).
- **Thành phần:**
  - `NetBox Adapter` (`app/adapters/netbox317.py`): Chuyển đổi dữ liệu hạ tầng DCIM thành các thực thể chuẩn tắc (`Site`, `Rack`, `Host`, `VM`, `Interface`).
  - `Network Adapter V2` & `12 Node Contracts` (`app/graph/contracts.py`): Khung chuẩn hóa 12 thực thể viễn thông IP: `Device`, `NetworkInterface`, `Circuit`, `VLAN`, `VRF`, `RouteTarget`, `BGPSession`, `IPPrefix`, `IPAddress`, `Cable`, `Rack`, `Site`.
  - `Neo4j Master Graph Core` (`app/graph/neo4j_repository.py`): Cơ sở dữ liệu đồ thị lưu trữ topo quan hệ topo không gian và cấu hình cặp dự phòng (Active/Standby Redundancy).

### Pipeline 3: Normalization & Entity Resolution (Chuẩn hóa & Đối soát thực thể)
- **Thành phần:**
  - `BOIPNormalizedCR` (`app/rules/bo_ip_models.py`): Mô hình dữ liệu chuẩn hóa Pydantic thống nhất toàn bộ các bước Pre-check, Execution, Rollback, Post-check và tham số thiết bị.
  - `Entity Resolution Engine` *(Kế hoạch)*: Phân giải Hostname, địa chỉ IP quản trị, tên Interface trên file MOP tương ứng sang các Node ID nội bộ trong Neo4j.
  - `Review Exception Queue` (`app/api/review_queue.py`): Hàng đợi trạng thái `REQUIRES_REVIEW` dành cho kỹ sư rà soát các thực thể chưa thể tự động phân giải.
  - `Durable Storage` *(Kế hoạch)*: Lưu trữ đối tượng bền vững (MinIO/PostgreSQL) thay thế cho lưu RAM tạm thời.

### Pipeline 4: CAB Analysis Pipeline (Bộ máy thẩm định nguy cơ & Quy định 1703)
- **Thành phần:**
  - `Deterministic Engine` (`app/rules/cab_deterministic_engine.py`):
    - **Kiểm soát giờ giới nghiêm (Curfew):** Thiết bị Core/PE phải hoàn thành trước **01h30**; hệ thống CNTT Mức 1-2 trước **03h00**; toàn bộ công việc kết thúc trước **04h30**.
    - **Kiểm tra cô lập an toàn (Safe Isolation):** Bắt buộc phải có lệnh shutdown cổng / rút BGP cost trước lệnh `reload` / `reboot`.
    - **Tính đối xứng Rollback (1:1 Symmetry):** Mọi lệnh cấu hình (gán IP, tạo VRF, cấu hình BGP) bắt buộc phải có lệnh hoàn trả tương ứng.
    - **Kiểm soát thời gian cấm (Blackout Windows):** Tự động từ chối các CR lên lịch vào dịp Lễ, Tết, Đại hội Đảng hoặc các đợt cao điểm kinh doanh.
  - `Graph Impact Engine` (`app/impact/propagation.py` & `app/impact/rules.py`):
    - Tính toán bán kính ảnh hưởng (Blast Radius) lan truyền theo chuỗi dịch vụ.
    - Kiểm tra bảo toàn dự phòng: Đảm bảo không xảy ra tác động đồng thời cả 2 node trong cặp Active/Standby hoặc Spine/Leaf đối xứng.
  - `Conflict & Concurrency Detector` (`app/impact/conflict_detector.py`):
    - Phát hiện xung đột tài nguyên giữa các CR chạy song song trong cùng khung thời gian.
    - Giới hạn tỷ lệ tác động: Không cho phép tác động vượt quá **10% số lượng trạm/node AGG/CT** trên cùng một khu vực/tỉnh trong một đêm.
  - `Unified CAB Evaluation Report`: Tổng hợp kết quả thành biên bản thẩm định CAB đạt chuẩn Viettel Networks.

### Pipeline 5: Serving & Approval Pipeline (Phục vụ & Phân cấp phê duyệt)
- **Thành phần:**
  - `API Gateway` (Nginx reverse proxy, chứng thực, SSL termination).
  - `Serving Engine` (FastAPI backend endpoints).
  - `Approval Matrix`: Ma trận phân quyền phê duyệt theo mức độ rủi ro (R1: Ban TGĐ Tập đoàn / Tổng Công ty; R2: Giám đốc Trung tâm; R3: Lãnh đạo Phòng).

### Pipeline 6: Observability & Audit (Giám sát & Lưu vết)
- **Thành phần:**
  - `OpenTelemetry Logs`: Gán `X-Request-ID` xuyên suốt toàn bộ vòng đời phân tích CR.
  - `Neo4j Audit History` (`app/graph/neo4j_analysis_store.py`): Lưu trữ toàn bộ snapshot bằng chứng, đồ thị lan truyền tại thời điểm thẩm định.
  - `Executive Dashboard` (`app/static/index.html` & `app.js`): Giao diện trực quan hóa đồ thị Cytoscape, bộ lọc CR, cây thư mục hồ sơ và chi tiết từng phát hiện vi phạm.

### Pipeline 7: Rule Registry & Test Harness (Kho luật & Kiểm thử hồi quy)
- **Thành phần:**
  - `Rule Registry`: Bộ quy tắc định dạng JSON (`cab_rules_1703.json`, `cab_rules_bo_ip.json`).
  - `Golden Corpus 9 CR`: Bộ hồ sơ mẫu thực tế dùng để benchmark và nghiệm thu chất lượng hệ thống.
  - `Pytest Harness`: Bộ kiểm thử tự động gồm **118 test cases** bảo vệ toàn vẹn logic nghiệp vụ.

---

## 5. Làm rõ tiến hóa mã nguồn & Giải quyết xung đột kiến trúc

Trong quá trình phát triển dự án qua nhiều giai đoạn (kết hợp các chu kỳ phát triển với Antigravity và trợ lý kỹ thuật), codebase có sự chuyển dịch từ bản thử nghiệm ban đầu sang hệ thống viễn thông thực tế:

| Khía cạnh | Giai đoạn 1: Thử nghiệm Cloud Lab (Gốc) | Giai đoạn 2: Nền tảng AutoCAB BO IP (Hiện tại) | Cơ chế dung hòa / Trạng thái trong Repo |
| :--- | :--- | :--- | :--- |
| **Mô hình đối tượng** | `ChangeRequest` (`app/impact/models.py`) hướng tới hành động cloud: `REBOOT_HOST`, `POWER_OFF_VM`, `MIGRATE_VM`. | `BOIPNormalizedCR` (`app/rules/bo_ip_models.py`) hướng tới CLI viễn thông: `SHUTDOWN_INTERFACE`, `CONFIG_BGP`, `VRF_MIGRATION`. | Hai mô hình tồn tại song song: `ChangeRequest` phục vụ demo mô phỏng lan truyền Cloud; `BOIPNormalizedCR` là đích chuẩn hóa cho hồ sơ MOP IP viễn thông. |
| **Schema Đồ thị** | Cloud V1 Schema: `Host`, `VM`, `Service`, `Database`, `Rack`, `Site` (`app/graph/schema.py`). | Telecom V2 Schema: 12 Node Contracts bao gồm `Device`, `NetworkInterface`, `Circuit`, `VRF`, `BGP`, `VLAN` (`app/graph/contracts.py`). | `app/graph/contracts.py` đã định nghĩa đủ Pydantic model và Cypher constraints; dữ liệu Seed hiện tại chạy song song cả 2 tập nhãn. |
| **Quy tắc Thẩm định** | Logic phụ thuộc dịch vụ cơ bản (Service A depends on Service B). | Bộ luật cứng toàn diện theo **Quyết định 1703/QĐ-VTNet** (`app/rules/cab_deterministic_engine.py`). | Engine 1703 là chuẩn nghiệm thu chính cho nghiệp vụ CAB Viettel Networks. |
| **Cơ chế bóc tách** | Đọc file JSON mẫu (`data/cr.json`). | `MOPParser` (Excel/Word) + `bo_ip_extractor.py` (DeepSeek Modal LLM). | Luồng `/api/cr-packages/process` hiện gọi `MOPParser`. Module LLM `bo_ip_extractor.py` nằm độc lập để sẵn sàng ghép nối. |

---

## 6. Hướng dẫn cài đặt & Khởi chạy (Quick Start)

### Yêu cầu hệ thống
- Linux (Ubuntu 22.04 LTS khuyến nghị) hoặc macOS.
- Python 3.12+ (đã cài `python3.12-venv`).
- Docker & Docker Compose v2+.
- Neo4j 5.x (nếu chạy không qua Docker).

### Cách 1: Khởi chạy toàn bộ qua Docker Compose (Khuyến nghị)
```bash
# Clone repository và di chuyển vào thư mục dự án
git clone https://github.com/tDn412/AutoCABybara.git cloud-impact-lab
cd cloud-impact-lab

# Khởi chạy cụm dịch vụ (FastAPI App + Neo4j Community)
docker compose up -d --build

# Kiểm tra trạng thái các containers
docker compose ps
```
- **Web UI & Dashboard:** Mở trình duyệt tại [http://localhost:8000](http://localhost:8000)
- **FastAPI OpenAPI Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Neo4j Browser Console:** [http://localhost:7474](http://localhost:7474) (Mặc định: `neo4j / labpassword123`)

### Cách 2: Khởi chạy môi trường phát triển cục bộ (Local Dev)
```bash
# 1. Tạo và kích hoạt môi trường ảo Python 3.12
python3 -m venv .venv
source .venv/bin/activate

# 2. Cài đặt các thư viện phụ thuộc
pip install --upgrade pip
pip install -r requirements.txt

# 3. Khởi chạy riêng Neo4j container
docker compose up -d neo4j

# 4. Chạy ứng dụng FastAPI với live-reload
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

---

## 7. Kiểm thử & Tiêu chuẩn chất lượng (Testing & Verification)

Dự án sở hữu bộ kiểm thử tự động toàn diện kiểm soát chất lượng từ tầng cú pháp file MOP, schema graph, luật 1703 đến giao diện frontend:

```bash
# Kích hoạt virtualenv
source .venv/bin/activate

# 1. Chạy toàn bộ 118 unit & integration test cases
pytest tests/ -v

# 2. Chạy riêng bộ kiểm tra quy định 1703 (31 tests)
pytest tests/test_cab_deterministic_engine.py -v

# 3. Chạy riêng bộ kiểm tra bóc tách hồ sơ MOP & Edge Cases
pytest tests/test_cr_package_intake.py tests/test_cr_edge_cases.py -v

# 4. Kiểm tra hợp đồng đồ thị Telecom V2 (12 Node Contracts)
pytest tests/test_graph_v2_contracts.py -v

# 5. Kiểm tra hợp đồng animation frontend (Node.js)
node tests/frontend_animation.test.cjs
```

**Kết quả kiểm thử thực tế (22/09/2026):**
```text
======================= 118 passed, 1 warning in 23.41s ========================
✔ builds propagation waves in deterministic rule order (1.90ms)
✔ explains the replica threshold in the service step (0.32ms)
✔ deduplicates path edges and reveals each edge with its target step (0.61ms)
✔ groups parallel targets into one propagation wave (0.34ms)
ℹ tests 4 | pass 4 | fail 0 | cancelled 0
```

---

## 8. Cấu trúc thư mục mã nguồn (Project Structure)

```text
cloud-impact-lab/
├── app/
│   ├── adapters/            # Adapters nạp dữ liệu (NetBox 3.1.7, NetBox Webhook)
│   ├── api/                 # Endpoints FastAPI:
│   │   ├── cr_packages.py   # Tiếp nhận và xử lý hồ sơ CR (folder/zip)
│   │   ├── graph.py         # Truy vấn topology đồ thị Neo4j
│   │   ├── impact.py        # Kích hoạt mô phỏng thẩm định tác động
│   │   └── review_queue.py  # Hàng đợi đối soát kỹ sư
│   ├── graph/               # Tầng lưu trữ đồ thị (Schema V1, Contracts V2, Cypher repo)
│   ├── impact/              # Bộ máy phân tích tác động (Propagation, Rules, Conflict Detector)
│   ├── intake/              # Bộ thẩm định hồ sơ đầu vào (File Inventory, Classifier, SHA-256)
│   ├── mop/                 # Parser MOP Excel & GUIDE Word, Linter, Copilot
│   ├── parsers/             # Hybrid BO IP Extractor (DeepSeek Modal LLM + Regex)
│   ├── rules/               # Bộ máy thẩm định QĐ 1703 (Deterministic Engine, BOIP Models)
│   ├── static/              # Giao diện Web (Cytoscape Graph UI, CSS, Dashboard JS)
│   ├── config.py            # Cấu hình hệ thống & biến môi trường
│   └── main.py              # Điểm khởi tạo FastAPI Application
├── data/                    # Dữ liệu mẫu (CR mock, Golden Corpus)
├── docs/                    # Tài liệu kỹ thuật chi tiết:
│   ├── design/              # Mẫu thiết kế và prototype giao diện
│   ├── images/              # Sơ đồ kiến trúc (autocab_architecture_schema_2026.png)
│   ├── reference/           # Tài liệu nguồn tham khảo
│   ├── research/            # Nghiên cứu và kịch bản trình bày
│   ├── AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md  # Báo cáo tiến độ & hiện trạng
│   ├── AUTOCAB_TECHNICAL_REPORT_2026-09-21.md       # Báo cáo kỹ thuật tổng thể
│   ├── dcim_netbox317_ingestion.md                  # Đặc tả tích hợp NetBox 3.1.7
│   └── dcim_netbox317_ingestion.docx                # Văn bản Word chuẩn Viettel
├── scripts/                 # Scripts tự động hóa (sinh ảnh schema, render docx)
├── tests/                   # Bộ 118 automated test cases
├── docker-compose.yml       # Khởi chạy Docker cụm dịch vụ
├── requirements.txt         # Khai báo thư viện phụ thuộc Python
└── README.md                # Tài liệu tổng quan dự án (File hiện tại)
```

---

## 9. Danh mục tài liệu kỹ thuật liên quan

1. **Báo cáo tiến độ & Hiện trạng đối chiếu mã nguồn (21/09/2026):**  
   [`docs/AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md`](docs/AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md)
2. **Báo cáo kỹ thuật tổng thể kiến trúc AutoCAB:**  
   [`docs/AUTOCAB_TECHNICAL_REPORT_2026-09-21.md`](docs/AUTOCAB_TECHNICAL_REPORT_2026-09-21.md)
3. **Đặc tả kiến trúc tích hợp DCIM / NetBox 3.1.7:**  
   [`docs/dcim_netbox317_ingestion.md`](docs/dcim_netbox317_ingestion.md) (hoặc bản in [`docs/dcim_netbox317_ingestion.docx`](docs/dcim_netbox317_ingestion.docx))
4. **Quy định điều hành thay đổi mạng viễn thông:**  
   Quyết định số `1703/QĐ-VTNet` ban hành bởi Tổng Công ty Mạng lưới Viettel.
