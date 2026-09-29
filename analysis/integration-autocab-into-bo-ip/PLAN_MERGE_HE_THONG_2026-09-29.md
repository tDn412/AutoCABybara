# Kế hoạch hợp nhất CAB Studio và AutoCAB

Ngày: 29/09/2026. Trạng thái: thiết kế đề xuất, chưa triển khai merge.

## 1. Đích sản phẩm và phạm vi

Một ứng dụng AutoCAB: một địa chỉ truy cập, một danh sách CR, một bàn rà soát, một backend FastAPI và một nguồn dữ liệu nghiệp vụ. Người dùng đi theo luồng: nhập hồ sơ → xem dữ liệu gốc → xác minh → phân tích → xem bằng chứng/ảnh hưởng → ghi nhận review → xuất báo cáo.

Lấy workflow CAB Studio làm nền giao diện; dùng FastAPI và các engine AutoCAB làm nền backend. Giữ module độc lập trong cùng ứng dụng để dễ kiểm thử. Neo4j là kho topology tùy chọn; mất Neo4j không được làm mất khả năng đọc hồ sơ và review.

Kế hoạch này thay thế đích kiến trúc của bản 27/09: từ hai server ghép qua HTTP sang một ứng dụng. Những nguyên tắc snapshot, evidence, revision và nghiệm thu trong kế hoạch cũ vẫn được kế thừa. Không coi các checklist pilot cũ là bằng chứng hệ thống sau merge đã đạt.

Phạm vi triển khai đầu tiên là local/pilot. Kết nối GNOC/VIPA/IPMS thật, SSO và mở nhiều người dùng là mốc riêng. Không thêm React, PostgreSQL, Redis hoặc dependency production mới trong đợt merge mặc định.

## 2. Hiện trạng đã đối chiếu source

| Thành phần | Bằng chứng | Ý nghĩa khi merge |
|---|---|---|
| CAB Studio | `cab-assistant/cab_mock/server.py`, `static/` | HTTP server chuẩn Python, workflow CR, SQLite; cần tách nghiệp vụ khỏi handler trước khi chuyển FastAPI |
| Hồ sơ BO | `parser.py`, `bundles.py`, `canonical.py` | Có parser MOP, nhiều tài liệu, định danh bước và snapshot; nền cho workflow chung |
| Review BO | `review_store.py`, `snapshot_store.py`, bảng frozen export trong `server.py` | Giữ dữ liệu gốc, correction/revision và lịch sử; phải bảo toàn khi chuyển DB |
| AutoCAB Core | `cloud-impact-lab/app/main.py` | Có FastAPI, router, log request; startup đang phụ thuộc Neo4j và có thể chờ rồi fail |
| Advisor | `app/advisor_main.py`, `advisor/service.py`, `store.py`, `worker.py` | Entry point riêng; SQLite jobs có lease/retry và điều phối lint/CAB/LLM/offline impact |
| Package intake Core | `app/intake/service.py` | File bytes ở bộ nhớ, metadata đã xử lý lưu JSON; không đủ để làm kho hồ sơ bền vững duy nhất |
| Impact Core | `app/impact/service.py`, `propagation.py`, `graph/` | Có phân tích nhiều CR và lưu kết quả graph; mô hình action khác snapshot BO |
| Impact Advisor | `app/advisor/topology.py`, `service.py` | Phân tích offline dựa mapping/effect xác nhận; chưa đồng nghĩa với Core graph |

Đây là đối chiếu source ngày lập kế hoạch; chưa benchmark hai parser trên tập có nhãn, chưa chạy migration hoặc kiểm chứng UI hợp nhất. Các số test đã báo trong lần dọn repo là baseline lịch sử, phải chạy lại trên checkpoint bắt đầu triển khai.

## 3. Ma trận giữ, chọn lọc và thay thế

| Phần trùng hoặc bổ sung | Chọn nền | Giữ/bổ sung từ bên còn lại | Điều kiện bỏ phần cũ |
|---|---|---|---|
| Giao diện chính, CR detail | CAB Studio: quản lý CR, nhiều MOP, review và bằng chứng | Core: lifecycle, lọc xung đột, graph và hiển thị lan truyền có ích | Workflow tương đương trên browser, có export và lịch sử |
| Backend HTTP | FastAPI AutoCAB | Tách services từ `server.py`; giữ validation Host/Origin, file và revision | API tương thích qua adapter, test endpoint và UI đạt |
| Parser MOP/Guide/test | BO làm ứng viên mặc định cho corpus BO | Giữ bộ nhận diện/validation intake và parser Core cho định dạng BO chưa hỗ trợ tốt | Chọn theo từng loại tài liệu bằng bộ mẫu có nhãn; không chọn bằng số dòng code |
| Đóng gói/upload hồ sơ | Một intake service chung | Bundle linkage BO + path/file classification Core; lưu file gốc bền vững | Upload và đồng bộ folder cùng tạo được manifest/snapshot |
| Snapshot/identity | Contract canonical BO và validation Pydantic Advisor | Dùng adapter chuyển sang model phân tích Core | Không mất artifact UID, step UID, source/parse/review revision |
| Lint và lỗi cấu trúc | Một danh mục rule có owner rõ | BO giữ lỗi đọc/cấu trúc; AutoCAB giữ lint ngữ nghĩa và quy tắc CAB | Rule trùng có bảng tương đương và test expected findings |
| Luật CAB | Engine deterministic AutoCAB + adapter confirmed fields | Gợi ý trường từ BO để giảm nhập lại | Không suy COMPLETE = PASS; field thiếu là NOT_EVALUABLE |
| LLM | Một provider/config và đường annotation dùng lại `package_llm.py` | Chọn phần extractor/copilot hữu ích sau đánh giá, giữ nguồn và UID | Không gọi hai lần cho cùng nhiệm vụ; không âm thầm ghi đè parser |
| Review và báo cáo | Overlay, audit và frozen export BO | Gắn thêm rule version, advisory và topology version | Refresh/restart giữ review, export cũ giữ nguyên nội dung |
| Jobs phân tích | AdvisorStore/Worker làm nền pilot | Gọi service nội bộ thay self-HTTP; giữ idempotency/retry | Restart, timeout, bấm lặp, job stale và lease cạnh tranh đều có test |
| Dữ liệu CR | Một repository nghiệp vụ chung | Import BO SQLite, Advisor SQLite và metadata Core JSON | Đối soát đầy đủ; không duy trì hai danh sách CR độc lập |
| Topology và impact | GraphRepository/Core engine cho action có hỗ trợ | Offline resolver Advisor; phân biệt nguồn và độ mới | Adapter BO→action/effect được kiểm chứng; không ép hai thuật toán thành một khi khác ngữ nghĩa |
| Giả lập VIPA/IPMS | Mock providers BO | Giữ làm công cụ thử nghiệm trong phần nâng cao | Không biến mock PASS thành kết quả kiểm tra mạng thật |
| Đóng gói vận hành | Một Compose và runbook | Profile cơ bản; profile graph khi cần | Một lệnh chạy/tắt, shutdown worker đúng và dữ liệu tồn tại sau restart |

Không xóa phiên bản thứ hai chỉ vì tên chức năng giống nhau. Ví dụ kiểm tra rollback ở parser/linter/CAB có thể khác phạm vi; dependency graph offline và blast radius Core có thể khác giả định.

## 4. Cách chọn phương án tốt hơn

Tạo ma trận so sánh theo loại hồ sơ: MOP đơn/nhiều MOP, VIPA, Guide, Formtest/KPI, merged cells, sheet tiếng Việt, file lỗi và định dạng chưa hỗ trợ. Dùng chung đầu vào, lưu output từng parser trước khi chuẩn hóa; chọn mẫu đại diện để người rà soát gắn expected fields/steps/phases/evidence.

Tiêu chí bắt buộc: đúng CR và file, giữ nguồn đến sheet/ô/bước, không mất bước, không gán sai rollback, không đổi UID/revision vô cớ. Sau đó so mức hỗ trợ định dạng, số lỗi phải sửa tay, thời gian/RAM và độ phức tạp bảo trì. Tỷ lệ đọc được file không thay cho độ đúng.

Mỗi quyết định ghi thành một bản ngắn: hai ứng viên → bằng chứng so sánh → lựa chọn → phần còn thiếu → test bảo vệ → điều kiện ngừng dùng bản cũ. Nếu chưa đủ bằng chứng, giữ parser phụ có tên rõ trong registry; chỉ một output được chọn cho mỗi lần parse, bất đồng phải hiển thị.

Finding trùng chỉ gộp hiển thị khi cùng rule tương đương, đối tượng, evidence và revision; vẫn lưu origin và kết quả gốc. Không gộp bằng nội dung thông báo hoặc bỏ finding có mức độ khác mà không giải thích.

## 5. Kiến trúc và cấu trúc đích

```text
AutoCAB/
  app/
    main.py              # app factory/lifespan duy nhất
    api/                 # HTTP routers và compatibility endpoints
    cr/                  # hồ sơ, manifest, snapshot, lifecycle
    intake/              # nhập file/folder, validation, parser registry
    review/              # overlay, audit, frozen export
    advisor/             # điều phối lint/CAB/LLM/impact và jobs
    mop/                 # parser/linter được chọn lọc
    rules/               # luật CAB và adapter input xác nhận
    graph/               # contracts, repositories, Neo4j
    impact/              # resolver, action/effect, propagation, conflict
    integrations/        # provider interfaces và mock adapters
    storage/             # repositories và schema migrations mới
    static/              # CAB Studio + module graph đã chọn
  tests/                 # unit, API contract, migration, browser
  fixtures/              # mẫu kiểm thử được chọn; có manifest xuất xứ
  docs/                  # hướng dẫn, quyết định, tài liệu nguồn
  analysis/              # kế hoạch và bằng chứng lịch sử
  scripts/               # vận hành, backup/restore, migration, benchmark
  data/                  # runtime, không commit
  docker-compose.yml
  requirements.txt
```

Đây là cấu trúc đích, không chuyển hàng loạt ngay M0. Thực hiện hợp nhất logic trong `cloud-impact-lab` trước; chuyển thành root repository ở mốc cuối sau khi kiểm tra Git lồng. Không copy `.git`, không xóa lịch sử, không commit DB/.env. Cây NetBox vendored và tài liệu tham khảo được đánh giá riêng, không tự coi là mã runtime cần nhập vào app.

Backend chung giữ một lifespan quản lý store/worker; graph có trạng thái capability độc lập. API graph khi unavailable trả lỗi rõ; health phân biệt app sống, workflow cơ bản sẵn sàng và graph sẵn sàng. Công việc parse/LLM nặng không chạy trực tiếp trên event loop.

UI dùng một shell và một CR selection chung: danh sách → chi tiết → hồ sơ, điểm cần xác minh, kết quả, ảnh hưởng, lịch sử/xuất báo cáo. Không ghép nguyên hai dashboard bằng iframe. Graph lấy cùng CR/revision đang xem; phần kỹ thuật nâng cao dùng disclosure. Giữ HTML/CSS/JS hiện có, tách module theo chức năng; tránh hai global state cùng điều khiển CR.

## 6. Dữ liệu và chuyển đổi

- Kho nghiệp vụ pilot: một SQLite có schema version; file gốc đặt trong artifact storage local; Neo4j chỉ giữ topology và dữ liệu phân tích graph cần thiết. Đây là thiết kế đề xuất, schema/migration cụ thể phải được review trước khi áp dụng dữ liệu đang dùng.
- Các nhóm bản ghi: CR/source identity; artifact/manifest; immutable snapshot; review event/revision; advisory/job; simulation run; frozen export; mapping legacy IDs. Dùng namespace `source_system + source_cr_id`; không nhập nhầm hai CR chỉ vì ID giống nhau.
- Bảo toàn UID/hash và ID lịch sử nếu có thể. Nếu phải đổi schema hay ID, lưu mapping và giữ payload legacy; không tính lại mọi snapshot bằng parser mới rồi coi là lịch sử cũ.
- Dữ liệu Core JSON có thể chỉ còn metadata: đánh dấu thiếu file gốc, cho relink/reimport; không báo migration hoàn chỉnh khi không khôi phục được bytes. Đường dẫn tuyệt đối cũ sau đổi tên thư mục phải kiểm tra riêng.
- Một analysis gắn snapshot, source/parse/review revision, rule/config version và topology version. Kết quả hoàn thành muộn chỉ được lưu cho phiên bản đã chạy; không thay kết quả hiện hành nếu nguồn/review đã đổi.
- Graph là projection có khóa tham chiếu/version, không là chủ dữ liệu CR thứ hai. Tránh giả định transaction SQLite+Neo4j nguyên tử; đồng bộ có retry/idempotency và trạng thái lỗi rõ.
- Migration: backup nhất quán cả DB và artifacts → dry-run trên bản sao → đối soát counts/IDs/hashes/foreign links và export → tạm dừng ghi khi cutover → nhập phần chênh cuối → chuyển app. Không xóa DB nguồn.
- Rollback trước khi nhận ghi mới: chạy bản cũ với backup đã kiểm tra. Sau khi app mới nhận ghi: dừng ghi, lưu bản mới và đối soát/replay phần phát sinh trước rollback; không khôi phục backup cũ rồi làm mất review mới.
- Không đưa dual-write vào đợt đầu. Các endpoint cũ trong giai đoạn chuyển tiếp đều đi qua repository chung sau cutover.

## 7. Backlog theo mốc và tiêu chí qua mốc

| Mốc | Công việc và đầu ra review được | Tiêu chí qua mốc | Phụ thuộc |
|---|---|---|---|
| M0 — Baseline | Inventory endpoint/schema/runtime/path, checkpoint cả hai Git tree gồm untracked, backup thử khôi phục, regression và danh mục corpus | Phân biệt lỗi có sẵn; chứng minh backup khôi phục; giữ mọi thay đổi đang làm | Không |
| M1 — Chọn lọc | Ma trận parser/rule/UI theo mục 3–4; golden cases; quyết định module owner; contract identity/finding/status | Mỗi phần trùng có lựa chọn hoặc lý do giữ có thời hạn; không có chủ sở hữu dữ liệu mơ hồ | M0 |
| M2 — Một backend | Tách domain/storage khỏi BO handler; đưa router BO và Advisor vào FastAPI chung; lifespan/capabilities; compatibility routes | Workflow đọc/review chạy khi Neo4j/LLM vắng; same-origin và revision guards giữ đúng; chưa xóa server cũ | M1 |
| M3 — Một dữ liệu | Artifact storage, repository chung, schema + migration mới, import legacy, mapping và report đối soát | Dry-run lặp an toàn; giữ mọi review/snapshot/export có thể khôi phục; trường hợp thiếu bytes được báo rõ | M2 |
| M4 — Một pipeline | Intake/registry → canonical → review → job → engine → kết quả; gộp LLM config và finding presentation | Multi-MOP đúng; không gọi phân tích trùng; stale/retry/restart bảo toàn version; parser/rule không hồi quy | M1–M3 |
| M5 — Một giao diện | Shell CAB Studio, danh sách/lifecycle chung, evidence links, graph trong CR, lịch sử và export | Browser hoàn thành workflow trên desktop/hẹp; không trộn CR/revision, lỗi có đường phục hồi | M4 |
| M6 — Impact thống nhất | Adapter effect/action/entity giữa BO và Core; offline/Neo4j providers; graph provenance và conflict nhiều CR | Golden safe/degraded/unknown/conflict; thiếu effect/mapping/topology không thành PASS; action chưa hỗ trợ được nêu rõ | M4, tích hợp M5 |
| M7 — Cutover và dọn | Một lệnh chạy/tắt, profile graph, Git/repo layout đích, runbook, backup/rollback rehearsal | Regression và browser đạt; restore đạt; không còn runtime phụ thuộc đường dẫn cũ trước khi xóa bản legacy | M3–M6 |

Mỗi mốc chia PR/diff nhỏ, kèm chức năng thay đổi, bằng chứng và rollback. Không gộp thay parser, đổi DB và đổi UI vào cùng một bước khó chẩn đoán.

Giao hai bản: **A sau M5** là app hợp nhất cho workflow hồ sơ/lint/CAB/review; impact chỉ hiện đúng phần đã có. **B sau M7** hoàn thành cầu nối graph, vận hành và loại legacy. Bản A chưa được gọi là hoàn tất toàn bộ merge.

## 8. Kiểm thử bắt buộc và điều kiện loại legacy

1. Parser: golden corpus có nhãn, nhiều MOP, cùng bytes thuộc CR khác, file thay đổi, Guide/test đổi, phase/rollback và evidence link.
2. Contract/API: status code, error payload, upload/path validation, Host/Origin, job ownership, stale source/review và duplicate requests. Cách gọi nội bộ không được bỏ qua các validation trước đây ở HTTP boundary.
3. Storage: migration lặp, SQLite lock/crash, rollback, backup/restore, thiếu artifact, ID collision; frozen export cũ khớp hash.
4. Jobs: worker restart, lease hết hạn khi job dài, retry/idempotency; pilot mặc định một worker để tránh mỗi Uvicorn process tự khởi động worker không kiểm soát.
5. Analysis: LLM tắt/lỗi vẫn có lint/CAB; rule thiếu dữ liệu là NOT_EVALUABLE; graph offline/ambiguous/stale không cho kết luận giả chắc chắn.
6. Browser: nhập → xem bằng chứng → sửa → phân tích → review → export → refresh/restart; hồ sơ lớn vẫn thao tác được, có trạng thái tiến độ và lỗi rõ.
7. Vận hành: lệnh start/stop, graph profile, health, shutdown job, restart giữ dữ liệu; không tự chạy batch đổi trạng thái CR khi người dùng chỉ khởi động app.

Chỉ bỏ BO HTTP server, advisor entrypoint riêng, self-HTTP adapter, dashboard/list cũ và parser dư sau khi có replacement được kiểm chứng, không còn consumer và rollback đã diễn tập. Các API có consumer ngoài phải có compatibility/deprecation; thay public API hoặc thêm dependency cần chốt thiết kế cụ thể trước triển khai.

## 9. Rủi ro cần xử lý ngay từ đầu

| Rủi ro | Cách xử lý |
|---|---|
| Repo lồng và nhiều file chưa commit | Checkpoint riêng từng repo, inventory untracked; không flatten Git khi đang chuyển nghiệp vụ |
| Nhầm hai model CR/action | Explicit adapter và validation; action chưa hỗ trợ giữ UNKNOWN |
| Lịch sử hỏng vì rename/rehash | Legacy ID/path mapping, immutable payload, kiểm tra export hash |
| Parser “hợp nhất” làm giảm độ đúng | Chọn theo loại tài liệu; golden regression trước khi bỏ parser |
| Một backend bị graph kéo sập | Tách capabilities, profile và readiness |
| Hai UI/engine báo kết quả trái nhau | Cùng identity/revision, lưu origin, giải thích phạm vi; không chọn âm thầm kết quả thuận lợi |
| SQLite/worker không đáp ứng nhiều người | Đo contention và tải ở pilot; chỉ đề xuất đổi DB/queue khi có bằng chứng và phạm vi riêng |

## 10. Definition of done

- [ ] Một địa chỉ và một lệnh chạy/tắt, tài liệu thao tác được kiểm chứng.
- [ ] Một danh sách CR và nguồn dữ liệu hồ sơ; lịch sử cũ đối soát đầy đủ hoặc có danh sách ngoại lệ rõ.
- [ ] Workflow tốt của CAB Studio và khả năng phân tích hữu ích của AutoCAB được dùng trong cùng CR.
- [ ] Mọi phần trùng đã có lựa chọn có bằng chứng; không còn hai pipeline tự tạo kết quả cạnh tranh cho cùng tác vụ.
- [ ] Snapshot/revision/evidence được bảo toàn từ nhập tới export; thiếu dữ liệu không thành kết luận đạt.
- [ ] Regression, migration/restore và browser QA đạt trên build bàn giao; hạn chế có trong runbook.
- [ ] Legacy chỉ bị xóa sau cutover/rollback rehearsal; bản backup còn khôi phục được.

Việc bắt đầu triển khai: M0 → M1, rồi M2. Những lựa chọn còn cần kết quả thực nghiệm là parser theo định dạng, rule trùng và mapping action/impact; không cần chờ các kết nối production để thực hiện các mốc này.
