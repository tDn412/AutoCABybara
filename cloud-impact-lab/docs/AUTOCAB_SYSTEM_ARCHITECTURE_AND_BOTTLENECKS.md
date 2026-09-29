# Báo Cáo Kiến Trúc Hệ Thống AutoCAB & Phân Tích Vướng Mắc (2026)

> **Mục tiêu:** Cung cấp tài liệu hoàn chỉnh, có ảnh minh họa thực tế của hệ thống, bản đồ hàm thực thi, hướng dẫn cấu hình và phân tích sâu các nguyên lý cùng những nút thắt (bottlenecks/gotchas) hiện tại của AutoCAB.

---

## 1. Sơ Đồ Kiến Trúc Hệ Thống & Ảnh Giao Diện Thực Tế

### 1.1. Sơ Đồ Kiến Trúc Chuẩn Hóa 2026 (7 Pipelines)
Hệ thống AutoCAB kết hợp giữa **Tầng dữ liệu nền tảng đồ thị (Graph Topology)** và **Tầng thẩm định hồ sơ thay đổi (CAB Review & Advisory)**:

![Sơ đồ kiến trúc toàn diện AutoCAB 2026](images/autocab_architecture_schema_2026.png)

Hệ thống được chia thành 7 pipeline đồng bộ:
1. **Pipeline 1 - NetBox DCIM Ingestion:** Nạp cấu trúc hạ tầng từ NetBox DCIM 3.1.7 (Site, Rack, Device, Interface, Cable, VLAN, VRF, IP).
2. **Pipeline 2 - Neo4j Master Graph:** Lưu trữ topology đồ thị tập trung tuân theo 12 Node Contracts viễn thông.
3. **Pipeline 3 - Intake & File Inventory:** Phân loại định dạng tài liệu, kiểm tra mã hash SHA-256 và bảo toàn cấu trúc tệp.
4. **Pipeline 4 - Hybrid Parser & Evidence Extraction:** Bóc tách lệnh CLI có tọa độ ô (`source_ref`) + Annotation ngữ nghĩa bằng LLM.
5. **Pipeline 5 - Deterministic Rule Engine (QĐ 1703):** Đánh giá 10 nhóm quy chuẩn CAB tất định, không dựa vào phán đoán chủ quan.
6. **Pipeline 6 - Impact Propagation & Blast Radius:** Mô phỏng lan truyền sự cố, tính toán bán kính ảnh hưởng và phát hiện xung đột chéo.
7. **Pipeline 7 - BO Review Queue & Cytoscape Dashboard:** Giao diện trực quan hóa phục vụ kỹ sư BO thẩm định và phê duyệt.

---

### 1.2. Màn Hình Rà Soát Kịch Bản BO Thực Tế
Giao diện phân tách chi tiết kịch bản, ánh xạ đầu việc và trạng thái lệnh của kỹ sư mạng:

![Giao diện rà soát kịch bản mạng thực tế của BO](images/bo_review_screen.png)

- **Phân tách giai đoạn:** Check Before (Tiền kiểm) $\to$ Execute (Tác động) $\to$ Check After (Hậu kiểm) $\to$ Rollback (Hoàn trả).
- **Phân tách đầu việc (`work_item`):** Mỗi cụm lệnh gắn liền với mục tiêu kỹ thuật rõ ràng.
- **Node & IP rõ ràng:** Lệnh được gán đích xác tới hostname và IP quản trị.

---

### 1.3. Mô Phỏng Lan Truyền Tác Động (Blast Radius) Trên Cytoscape
Khi kỹ sư chọn một CR trên danh sách, hệ thống trực quan hóa đường lan truyền sự cố 1..8 hop:

![Trực quan hóa chuỗi tác động Blast Radius](images/fig2_topology_blast_radius.png)

- Các node/edge nằm trên **chuỗi tác động** được tô màu đỏ nổi bật (`.impact-path`).
- Các thực thể hạ tầng lân cận được làm mờ làm nền ngữ cảnh (`.dimmed`).

---

## 2. Bản Đồ Hàm & Luồng Thực Thi Chi Tiết (Function Mapping)

Bảng dưới đây mô tả chính xác các hàm cốt lõi, vị trí file, nhiệm vụ và đầu ra:

| Phân hệ | Tên hàm / Phương thức | File nguồn | Chạy cái gì & Nhiệm vụ | Kết quả / Output |
| :--- | :--- | :--- | :--- | :--- |
| **Phân loại tệp** | `classify_artifact()` | [`app/intake/classifier.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/intake/classifier.py) | Nhận diện vai trò tệp (`MOP`, `GUIDE`, `FORM_TEST`, `VIPA_PACKAGE`) qua signature và đuôi mở rộng. | Đối tượng `ClassificationResult` gồm `purpose`, `support_status`. |
| **Tiếp nhận Package** | `CRPackageService.process()` | [`app/intake/service.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/intake/service.py) | Điều phối đọc các artifact hợp lệ, trích xuất node, ghép cặp lệnh, lưu trạng thái ra `processed_cr_packages.json`. | `CRPackageProcessResponse` chứa nodes, paired_commands, KPI, llm_parse. |
| **Parser Excel CLI** | `MOPParser.parse_workbook_details()` | [`app/mop/parser.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/mop/parser.py) | Đọc sheet MOP, trích xuất lệnh Pre/Execute/Post/Rollback, gán tọa độ gốc `source_ref` (`Execute!E14`). | Danh sách `PairedCommand` có đầy đủ `command`, `rollback_command`, `source_ref`. |
| **Chú giải LLM** | `annotate_package_steps()` | [`app/parsers/package_llm.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/parsers/package_llm.py) | Chia chunk 16 bước, gọi Modal DeepSeek endpoint, phân loại `action_kind`, gợi ý `phase`, trích `evidence_quote`. | `LLMParseResult` chứa danh sách `LLMStepAnnotation` + điểm `confidence`. |
| **Extractor MOP+GUIDE** | `extract_mop_metadata_sheets()` | [`app/parsers/bo_ip_extractor.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/parsers/bo_ip_extractor.py) | Đọc sâu 35 dòng header, xử lý gộp ô (merged cells safe), kết hợp DOCX GUIDE trích xuất kịch bản toàn diện. | Đối tượng Pydantic `BOIPNormalizedCR`. |
| **Static Linter** | `MOPLinter.lint_bundle()` | [`app/mop/linter.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/mop/linter.py) | Quét kiểm tra cú pháp lệnh nguy hiểm (`reload`, `format`), placeholder sót lại (`<IP>`, `TODO`), kiểm tra đối xứng rollback. | `MOPLintResult` với danh sách cảnh báo `findings` theo độ nghiêm trọng. |
| **Luật CAB QĐ 1703** | `DeterministicCABEngine.evaluate_cr()` | [`app/rules/cab_deterministic_engine.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/rules/cab_deterministic_engine.py) | Thẩm định 10 nhóm luật QĐ 1703: giờ vàng (01h30/03h30), blackout cước, cô lập trước reboot, dự phòng HA, SLA hoàn trả. | `CABEvaluationResult` (`APPROVED`, `REJECTED`, `MANUAL_REVIEW`). |
| **Cầu nối xác nhận** | `evaluate_confirmed_fields()` | [`app/advisor/cab_adapter.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/advisor/cab_adapter.py) | Chỉ kích hoạt rule CAB trên các trường dữ liệu **BO đã xác nhận kèm căn cứ** (`evidence_refs`), chặn giá trị demo giả. | Kết quả đánh giá từng group luật (`PASS`, `FAIL`, `NOT_EVALUABLE`). |
| **Mô phỏng lan truyền** | `ImpactEngine.analyze()` | [`app/impact/engine.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/impact/engine.py) | Lan truyền rủi ro từ node mục tiêu qua các tầng (Instance $\to$ VM $\to$ Host $\to$ Rack $\to$ Site) theo từng đợt sóng (`waves`). | `ImpactResult` gồm danh sách `affected_entities`, trạng thái `impact_state`. |
| **Truy vấn Blast Radius** | `Neo4jGraphRepository.get_cr_blast_radius()` | [`app/graph/neo4j_repository.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/graph/neo4j_repository.py) | Chạy Cypher trích xuất đường đi ngắn nhất từ CR tới các tài nguyên bị ảnh hưởng (1..8 hops) và 1-hop context lân cận. | Dict phần tử Cytoscape `{nodes: [...], edges: [...]}`. |
| **Phát hiện xung đột** | `ConflictDetector.build_review_queue()` | [`app/impact/conflict_detector.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/impact/conflict_detector.py) | So sánh các cặp CR trùng khung giờ và chia sẻ tài nguyên chung; phân loại rủi ro `RED`/`YELLOW`/`GREEN`. | `ReviewQueueSummary` gồm `items`, `conflict_groups`, bộ đếm KPI. |
| **Điều phối Advisor** | `AdvisorService.evaluate()` | [`app/advisor/service.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/advisor/service.py) | Điều phối đánh giá 4 stage: `LINT` $\to$ `CAB_RULES` $\to$ `LLM` $\to$ `IMPACT`. | `AdvisoryResult` kèm `findings` và hash phiên bản `result_hash`. |

---

## 3. Thiết Lập Môi Trường & Các Biến Cấu Hình (.env)

Hệ thống được thiết lập thông qua tệp [`.env`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/.env) (tham chiếu mẫu tại [`.env.example`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/.env.example)):

```bash
# --- 1. Graph Database (Neo4j) ---
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=change-me
NEO4J_DATABASE=neo4j
NEO4J_MAX_CONNECTION_POOL_SIZE=20

# --- 2. LLM Inference Endpoint (Modal OpenAI-Compatible) ---
# Endpoint triển khai vLLM / SGLang trên Modal
LLM_BASE_URL=https://inference.us-west.modal.direct/v1
# Tên Model trên Modal (vd: DeepSeek V4.1 Flash)
LLM_MODEL_NAME=tdn412--ep-deepseek-v4-1-flash-1-server.us-west.modal.direct
# Token ủy nhiệm Modal (Phải có dạng combined token: wk-<id>.ws-<secret>)
LLM_API_KEY=wk-xxxxx.ws-yyyyy

# --- 3. Standalone BO Advisor Service ---
# Token bí mật riêng dùng để giao tiếp giữa BO Backend và AutoCAB Advisor
AUTOCAB_ADVISOR_TOKEN=cab-advisor-secret-token-2026
# Đường dẫn file SQLite lưu trữ lịch sử review & snapshot
AUTOCAB_ADVISOR_DB=/home/tu/Documents/AutoCAB/cloud-impact-lab/data/advisor.db
```

### Các Cổng Dịch Vụ Khi Khởi Chạy
- **`8000`**: AutoCAB Main API & Cytoscape Dashboard ([`app/main.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/main.py)).
- **`7474` / `7687`**: Neo4j Browser & Bolt Protocol.
- **`8001`**: Standalone BO Advisor Service ([`app/advisor_main.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/advisor_main.py)).
- **`8765`**: CAB Studio Mock Portal ([`cab-assistant/cab_mock/server.py`](file:///home/tu/Documents/AutoCAB/CAB%20Assitant/cab_mock/server.py)).

---

## 4. Các Nguyên Lý Cốt Lõi Của Hệ Thống (Principles)

### 4.1. Nguyên Lý Bất Biến Lệnh & Nguồn Gốc (Provenance Immutability)
- Lệnh CLI nguyên bản trong file Excel (`raw_command`) là tài sản thi công thật trên thiết bị mạng, **tuyệt đối bất biến**.
- LLM không được quyền tự sinh lệnh, sửa lệnh, tự hoàn thiện tham số rồi giả mạo đó là lệnh của tài liệu.
- Mọi nhận định của LLM đều phải kèm `evidence_quote` trích dẫn chính xác ký tự từ văn bản nguồn.

### 4.2. Nguyên Lý Đối Xứng Rollback Ngữ Nghĩa (Semantic Rollback Principle)
- Viettel quy định kịch bản tác động phải có phương án hoàn trả (Rollback).
- Tuy nhiên, **không áp dụng tỷ lệ đếm dòng ngây thơ** `len(rollback) / len(execute)` vì trong cấu hình mạng: tạo một dải VLAN/VRF có thể mất 30 dòng lệnh, nhưng rollback chỉ cần 1 dòng cấp cha (`no vrf definition <NAME>` hoặc `no interface <PORT>`).
- Hệ thống đánh giá dựa trên **Parent Object Teardown Coverage**: bóc tách đối tượng cấu hình cha và kiểm tra lệnh phủ định tương ứng, tự động loại trừ các lệnh đọc (`show`, `display`, `ping`).

### 4.3. Nguyên Lý An Toàn Khi Thiếu Dữ Liệu (Fail-Safe & Missing-Safe)
- Khi một CR nhắm tới node chưa được đồng bộ vào Master Graph hoặc thiếu GUIDE:
  - Hệ thống ghi nhận trạng thái `UNKNOWN` hoặc `PARTIAL`.
  - Gán nhãn `YELLOW` hoặc `RED` để đưa vào hàng đợi kỹ sư xem xét thủ công.
  - **Tuyệt đối không tự suy đoán an toàn** để cấp nhãn `GREEN` (tự động duyệt).

### 4.4. Đánh Giá CAB Tách Rời (Zero-Hallucination CAB Evaluation)
- Engine luật QĐ 1703 (`DeterministicCABEngine`) chỉ chạy trên những trường thông tin mà kỹ sư BO đã xác nhận trên bàn rà soát (`confirmed_fields`).
- Không dùng đầu ra tự do của LLM làm quyết định pháp lý thay cho Hội đồng CAB.

---

## 5. Các Vướng Mắc & Nút Thắt Hiện Tại (Current Bottlenecks & Gotchas)

Qua rà soát thực tế mã nguồn và dữ liệu kiểm thử, hệ thống còn tồn tại 5 vướng mắc chính cần giải quyết:

### ⚠️ Vướng Mắc 1: Cấu hình Proxy Token & Endpoint Modal
- **Hiện tượng:** Nếu `.env` đặt `LLM_BASE_URL=https://api.modal.com/v1` hoặc `LLM_API_KEY` chỉ có phần ID (không có secret `.ws-...`), request sẽ bị trả về `application/grpc` hoặc lỗi 401/404, khiến `annotate_package_steps` trả về `UNAVAILABLE`.
- **Căn nguyên:** Modal tách biệt giữa API quản trị cụm (`api.modal.com`) và URL inference trực tiếp (`*.modal.direct`). Client OpenAI-compatible yêu cầu URL inference trực tiếp và combined token `wk-...ws-...`.
- **Giải pháp hiện thời:** Code đã có cơ chế kiểm tra định dạng an toàn để fallback về rule parser thuần túy, nhưng cần cấp đúng endpoint để bật tính năng LLM annotation.

### ⚠️ Vướng Mắc 2: Đọc Gộp Ô (Merged Cells) Trong MOP Excel
- **Hiện tượng:** Trong một số sheet MOP mẫu của Viettel (như sheet `Execute`, `Affected Nodes`), ô Hostname được merge trên 10-20 dòng lệnh liên tiếp, hoặc tiêu đề bảng bị kéo dài. Parser `MOPParser` thế hệ cũ dễ đọc nhầm chuỗi tiêu đề (`"Khu vực phục vụ"`, `"Cisco 3172"`) thành tên thiết bị.
- **Giải pháp:** Phải áp dụng hàm `get_cell_value_merged_safe()` và Dynamic Header Scan (quét 35 dòng) từ [`app/parsers/bo_ip_extractor.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/parsers/bo_ip_extractor.py) sang toàn bộ các luồng parser khác.

### ⚠️ Vướng Mắc 3: Thiếu Pipeline Tự Động Kéo Dữ Liệu DCIM NetBox Vào Neo4j
- **Hiện trạng:** Hệ thống đã có sẵn adapter NetBox 3.1.7 ([`app/adapters/netbox317.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/adapters/netbox317.py)) và 12 Node Contracts viễn thông.
- **Nút thắt:** Hiện tại Neo4j chủ yếu được nạp bằng tệp tĩnh (`hosts.json`, `services.json`, `extended_topology.json`). Chưa có webhook/cron tự động kéo toàn bộ danh mục Router/Switch thực tế từ NetBox Viettel về Neo4j. Do đó, các CR thật thường bị đánh giá `inventory-missing` $\to$ chuyển sang `UNKNOWN`.

### ⚠️ Vướng Mắc 4: Sự Tách Biệt Giữa 2 Giao Diện (AutoCAB UI vs CAB Studio)
- **Hiện trạng:**
  - AutoCAB Dashboard (`:8000`) tập trung vào Đồ thị Cytoscape, lan truyền tác động và hàng đợi rà soát xung đột.
  - CAB Studio (`:8765`) tập trung vào chi tiết từng ô Excel của MOP, các bảng Form Test và ảnh GNOC.
- **Nút thắt:** Kỹ sư phải dùng 2 màn hình riêng biệt. `AdvisorService` đã được viết ra để làm cầu nối backend, nhưng cần một giao diện thống nhất để kỹ sư thao tác liền mạch từ khâu soi lệnh MOP đến khâu xem đồ thị lan truyền.

### ⚠️ Vướng Mắc 5: Bóc Tách Kịch Bản Tự Động Hóa VIPA
- **Hiện trạng:** Với CR Manual (Excel + Word), bộ bóc tách đã hoạt động rất tốt (đạt 13/13 MOP mẫu). Nhưng với archetype VIPA (`.zip` chứa file cấu hình XML/JSON và wrapper script), hệ thống mới chỉ phân loại `VIPA_PACKAGE` ở mức danh mục tệp, chưa giải nén và đối chiếu sâu danh mục tham số biến bên trong script VIPA.
