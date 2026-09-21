# AutoCAB — Kiến trúc và tiến độ ngày 21/09/2026

## Phạm vi

Hỗ trợ thẩm định CR mảng IP: tiếp nhận hồ sơ, phân loại và chuẩn hóa tài liệu, đối soát thiết bị với topology, phân tích ảnh hưởng và xung đột, kiểm tra quy định CAB, cung cấp bằng chứng cho người thẩm định. Không thực thi lệnh thay đổi trên thiết bị.

Sơ đồ dưới đây mô tả cả phần đã có và kiến trúc đích. Xanh = đã có code; vàng = một phần/chưa tích hợp; nét đứt = cần xây dựng hoặc nối luồng. Trạng thái này không xác nhận sẵn sàng production.

## Sơ đồ kiến trúc

![AutoCAB High-Resolution Architecture Schema 2026](images/autocab_architecture_schema_2026.png)

### Sơ đồ luồng chi tiết (Mermaid)

```mermaid
flowchart TB
  subgraph intake["1. CR intake pipeline"]
    direction LR
    folder["Thư mục CR đã tải về"] --> ui["Dashboard · Chọn thư mục"]
    ui --> api["FastAPI · CR Package API"]
    portal["CR Portal · API tải hồ sơ / webhook báo sự kiện"] -.-> api
    api --> classify["File inventory · Phân loại · SHA-256"]
    classify --> memory[("Package store · RAM")]
    classify --> parse["MOP XLSX / GUIDE DOCX parser"]
    classify --> aux["KPI / Form Test / Checklist / ZIP\nMới phân loại; chưa parse trong luồng package"]
    parse --> extracted["Kết quả trích xuất\nNode · Lệnh · KPI trong MOP · Provenance"]
  end

  subgraph topology["2. Topology / Master Graph pipeline"]
    direction LR
    export["NetBox export"] --> adapter["NetBox 3.1.7 adapter\nSite · Rack · Host · VM"]
    adapter --> canonical["Canonical topology"]
    canonical -.-> graph[("Neo4j · Master Graph")]
    seed["Seed topology hiện có"] --> graph
    real["Nguồn topology IP thực tế\nInventory · Interface · Circuit · Routing · HA"] -.-> netadapter["Network adapter V2"]
    contracts["12 network node contracts\nĐã có schema / constraints"] -.-> netadapter
    netadapter -.-> graph
  end

  subgraph normalize["3. Chuẩn hóa và đối soát — cần nối luồng"]
    direction LR
    hybrid["BO IP hybrid extractor\nĐã có module riêng"] -.-> normalized["CR chuẩn hóa thống nhất"]
    extracted -.-> normalized
    normalized -.-> resolve["Entity resolution\nHostname / IP / Interface → Graph ID"]
    graph -.-> resolve
    resolve -.-> review["Thiếu dữ liệu / không khớp\nKỹ sư kiểm tra và bổ sung"]
  end

  subgraph analysis["4. CAB analysis pipeline — các engine đã có"]
    direction LR
    resolve -.-> impact["Impact engine\nPhạm vi ảnh hưởng / phụ thuộc"]
    graph --> impact
    normalized -.-> rules["Deterministic CAB engine\nKiểm tra quy định 1703"]
    impact --> conflicts["Conflict detection\nScheduling / Review Queue"]
    rules -.-> report["Báo cáo thẩm định hợp nhất"]
    conflicts -.-> report
  end

  subgraph serving["5. Serving / bằng chứng / vận hành"]
    direction LR
    impact --> dashboard["Dashboard đồ thị / kết quả phân tích"]
    impact --> audit[("Neo4j · Lịch sử impact analysis")]
    api --> logs["Request ID · HTTP logs"]
    report -.-> dashboard
    report -.-> human["Kỹ sư / Hội đồng CAB xem xét"]
    memory -.-> durable[("Kho hồ sơ bền vững · Cần bổ sung")]
  end

  classDef implemented fill:#dcfce7,stroke:#16a34a,color:#14532d;
  classDef partial fill:#fef3c7,stroke:#d97706,color:#78350f;
  classDef planned fill:#f1f5f9,stroke:#64748b,color:#334155,stroke-dasharray:5 5;
  class folder,ui,api,classify,memory,parse,extracted,export,adapter,canonical,seed,graph,impact,rules,conflicts,dashboard,audit,logs implemented;
  class aux,contracts,hybrid partial;
  class portal,real,netadapter,normalized,resolve,review,report,human,durable planned;
  style intake fill:#eff6ff,stroke:#93c5fd
  style topology fill:#f0fdf4,stroke:#86efac
  style normalize fill:#fff7ed,stroke:#fdba74
  style analysis fill:#faf5ff,stroke:#c4b5fd
  style serving fill:#f8fafc,stroke:#cbd5e1
```

## Tiến độ đối chiếu code

| Hạng mục | Hiện trạng | Phần còn lại |
| --- | --- | --- |
| Chọn thư mục CR | UI, inventory, create/get/list/process API đã có | Chi tiết nội dung từng file; UX lỗi và retry |
| Phân loại hồ sơ | Chữ ký sheet XLSX, tên tài liệu, trạng thái unsupported và hash | Kiểm chứng độ chính xác trên toàn bộ corpus; sửa phân loại sai |
| Parse package | Gọi MOPParser cho MOP/VIPA XLSX và GUIDE DOCX được đánh dấu READY | KPI/Form Test/Checklist riêng chưa được gộp; ZIP chưa đọc nội dung; XLS/7z/MSG chưa hỗ trợ |
| Chuẩn hóa BO IP | Có BOIPNormalizedCR và hybrid extractor riêng | Package API chưa gọi hybrid extractor; requirements.txt chưa khai báo các import LangChain của module này |
| Master Graph V2 | Đã bổ sung 12 loại node contract và constraints | Chưa có network adapter / dữ liệu IP thực tế đầy đủ / quy tắc propagation cho toàn bộ entity mới |
| NetBox | Adapter transform export thành Site/Rack/Host/VM và quan hệ; có module webhook | Chưa xác nhận đồng bộ với hệ thống vận hành thực tế; schema V2 chưa được adapter này sử dụng |
| Impact / CAB | Có engine phân tích ảnh hưởng, conflict/scheduling, API kiểm tra CAB | Chưa nối package → entity resolution → impact/CAB → báo cáo chung |
| Lưu trữ | Impact analysis có Neo4j store; package giữ trong RAM | Restart sẽ mất package; cần lưu metadata, file và kết quả xử lý bền vững |
| CR Portal | Chưa có connector trong luồng package | Xác nhận hệ thống nguồn, API, quyền đọc và cơ chế thông báo thay đổi |

`REQUIRES_REVIEW` hiện được gán sau xử lý không lỗi; `ready_for_review_queue` luôn là `False`. Đây là chặn tạm ở tầng tích hợp, chưa phải kết quả entity resolution thực tế. Chỉ số completeness hiện chỉ xét MOP/VIPA và GUIDE, chưa đại diện cho hồ sơ đầy đủ theo nghiệp vụ.

Parser hiện vẫn mặc định action `REBOOT` khi không nhận diện được; cần sửa trước khi dùng kết quả để tự động đánh giá ảnh hưởng. Số dòng/cặp lệnh trích được không phải thước đo độ chính xác nội dung.

## Bằng chứng kiểm tra

- Ngày 21/09/2026: chạy lại 43 test intake, Graph V2, frontend contract, NetBox adapter và deterministic CAB: 43 passed; 1 cảnh báo deprecation của thư viện test.
- Endpoint local `/api/health/live` trả `{"status":"ok"}`; chỉ xác nhận liveness.
- Lần kiểm thử trước trong task: 118 pytest và 4 frontend animation test passed; không chạy lại toàn bộ trong lần báo cáo này.
- Chưa đánh giá chất lượng parsing end-to-end cho toàn bộ 9 thư mục CR Manual; chưa xác nhận độ chính xác graph so với hệ thống vận hành.

## Thứ tự hoàn thiện

1. Golden corpus cho 9 CR Manual và mẫu VIPA: kỳ vọng mục đích file, node/IP, lệnh, rollback, KPI; đo đúng/sai và thiếu dữ liệu.
2. Chuẩn hóa CR chung, provenance tới file/sheet/dòng; kết nối parser riêng và bỏ action mặc định thiếu căn cứ. Hoàn thiện parser file phụ trợ.
3. Lưu package bền vững; lưu kết quả và trạng thái, kiểm soát xử lý lại.
4. Nhận export topology IP có thẩm quyền; triển khai network adapter V2 và đối soát entity. Giữ riêng dữ liệu hiện trạng với thay đổi đề xuất trong CR.
5. Nối intake → đối soát → impact/CAB → báo cáo/dashboard; kiểm thử xuyên suốt trên corpus có kỳ vọng được kỹ sư xác nhận.
6. Tích hợp CR Portal qua API tải hồ sơ; thêm webhook nếu hệ thống hỗ trợ hoặc polling theo lịch. Webhook chỉ báo sự kiện khi hợp đồng nguồn quy định như vậy, API dùng để lấy hồ sơ và file đính kèm.

## Căn cứ mã nguồn

- `app/intake/models.py`, `classifier.py`, `service.py`; `app/api/cr_packages.py`: package và pipeline đang thực thi.
- `app/mop/parser.py`; `app/parsers/bo_ip_extractor.py`; `app/rules/bo_ip_models.py`: các luồng parser/schema hiện có.
- `app/graph/contracts.py`, `schema.py`; `app/adapters/netbox317.py`: graph contract và phạm vi adapter.
- `app/impact/`; `app/rules/cab_deterministic_engine.py`; `app/api/hyperscale.py`: phân tích và kiểm tra CAB.
- `docs/BO_IP_CAB_TRACKING_AND_SOURCE_OF_TRUTH.md`: tài liệu nghiệp vụ/tracking trước đó, cập nhật ngày 16/09; trạng thái triển khai cần đối chiếu code và báo cáo này.
