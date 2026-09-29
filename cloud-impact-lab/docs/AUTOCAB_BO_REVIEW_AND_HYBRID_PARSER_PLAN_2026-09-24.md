# Kế hoạch hoàn thiện AutoCAB cho BO: rà soát kịch bản, parser hybrid và CAB

Ngày khảo sát: 24/09/2026. Trạng thái: **kế hoạch kỹ thuật dựa trên repository và dữ liệu thật; chưa triển khai pipeline mới**.

## 1. Kết luận và phạm vi

Trong phạm vi BO được chốt cho kế hoạch này, AutoCAB tập trung vào hai công việc:

1. Giúp BO đọc đúng hồ sơ: kịch bản nào, làm gì, trên node nào, theo thứ tự nào, kiểm tra gì, rollback thế nào và căn cứ nằm ở đâu.
2. Dùng dữ liệu đã được chuẩn hóa và kiểm chứng để kiểm tra hồ sơ theo checklist/quy định CAB và trình bày phát hiện có căn cứ.

Ưu tiên hoàn thiện việc BO đọc và xác nhận hồ sơ. Engine CAB hiện có chỉ được tái sử dụng cho các kiểm tra trực tiếp trên thông tin CR đã xác nhận. **Nút khởi chạy phân tích lan truyền được gỡ khỏi giao diện hiện tại; backend và API được giữ lại làm năng lực có thể mở lại sau.** Các mốc BO trước mắt không phụ thuộc chức năng này.

**Chọn kiến trúc hybrid:** Python đọc và bảo toàn bằng chứng; rule xác định cấu trúc/giai đoạn chắc chắn; LLM đề xuất ngữ nghĩa tại phần khó; BO xác nhận bất đồng; checklist/rule CAB đánh giá dữ liệu đã xác nhận. Không dùng output LLM trực tiếp làm quyết định phê duyệt.

## 2. Những gì ảnh tham chiếu cho thấy

Chỉ có ảnh giao diện của web BO; chưa có URL, code hoặc workbook MYTEL tương ứng để xác minh thuật toán của web đó. Các nhận định sau là phân tích thiết kế từ ảnh.

| Điểm trong ảnh | Nhu cầu nghiệp vụ | Thiết kế nên đưa vào AutoCAB |
|---|---|---|
| Kịch bản riêng, có tên file và thứ tự | Một CR chứa nhiều kịch bản và tài liệu phụ trợ | Giữ từng artifact/script riêng, có vai trò và thứ tự đề xuất |
| Nhóm Check Before / Execute / Check After | Rà soát theo diễn tiến tác động | Giai đoạn lấy từ sheet, tách khỏi loại hành động của từng lệnh |
| Đầu việc Execute | Nhìn thấy mục đích của một cụm lệnh | `work_item` giữ tiêu đề nhóm, mô tả và các bước liên quan |
| Node và IP | Biết chính xác nơi áp dụng lệnh | Giữ node khai báo, node trong bước, phạm vi kế thừa và kết quả đối soát |
| Lệnh, kết quả mong muốn, mô tả | BO so sánh thao tác với mục tiêu kiểm tra | Lệnh nguyên bản, kết quả mong muốn nguyên bản, phân tích ở trường riêng |
| Rule áp dụng | Người dùng cần hiểu vì sao phân loại | Nhãn phương pháp + mã/phiên bản rule + trích dẫn nguồn |
| Bộ lọc script/giai đoạn/node/từ khóa | Tránh đọc tuần tự hàng trăm dòng | Bộ lọc kết hợp, số lượng sau lọc và nút mở lại nguồn |
| Ghi chú đối chiếu GUIDE | Thứ tự file chưa chắc là thứ tự thi công | Có trạng thái thứ tự chưa xác nhận và liên kết GUIDE |

Hai điểm cần cải tiến so với cách thể hiện trong ảnh:

- `terminal length 0` có thể nằm trong giai đoạn tiền kiểm nhưng bản chất là thiết lập phiên. Lưu `phase=PRE_CHECK` và `action_kind=SESSION_SETUP` riêng; không coi bản thân lệnh đó là bằng chứng đã kiểm tra sức khỏe thiết bị.
- Không kết luận dãy số đầu tên file là thứ tự thi công: đó có thể là mã attachment. Ưu tiên thứ tự ghi rõ trong GUIDE/MOP; khi chưa đủ bằng chứng chỉ dùng tên file để sắp xếp hiển thị.

Các bước GatePro/VIPA chỉ được ẩn khỏi chế độ xem rút gọn khi có tiêu chí xác định rõ. Vẫn phải giữ bản gốc, lý do ẩn và số bước bị ẩn; không bỏ nhầm lệnh tác động thật nằm trong script tự động.

## 3. Hiện trạng đã kiểm tra

Đã lập bản đồ 52 module Python dưới `app/`, đọc các đường xử lý intake, parser, schema, API, frontend, CAB, impact, adapter, các tài liệu nghiệp vụ liên quan và test hiện có. Phân tích AST không phát hiện lỗi cú pháp. Đây không phải xác nhận mọi nhánh nghiệp vụ hoặc mọi route đã được kiểm thử.

Kho `BO_IP/` hiện có 50 XLSX, 15 DOCX, 4 XLS và các tài liệu/ảnh/archive khác; `BO_IP/CR Manual` có 9 folder. Số lượng này bao gồm các bản trong mock data, chưa deduplicate theo hash. Classifier hiện gán 33 READY và 32 PARTIAL cho 65 XLSX/DOCX.

| Thành phần | Đã có trong code | Giới hạn hiện tại |
|---|---|---|
| Intake | Nhận folder, kiểm tra kích thước/hash/path, phân loại | READY dựa phần lớn vào chữ ký sheet hoặc tên file; không đồng nghĩa đủ nội dung để CAB |
| Rule parser | Đọc MOP, GUIDE, node, pre/execute/post, rollback, KPI | Mapping nhiều vị trí cố định, giới hạn dòng; không giữ tọa độ nguồn của từng trường/lệnh |
| Package processing | Parse các artifact READY, ghép node/lệnh/KPI | `metadata.update` có thể ghi đè giữa MOP; lệnh ghép phẳng mất liên kết artifact; GUIDE chỉ trả số bước |
| Lưu trữ | Lưu danh sách metadata package đã xử lý ra JSON | Nội dung file và kết quả parse đầy đủ chưa lưu bền vững; `get/process` vẫn phụ thuộc `_packages` trong RAM |
| LLM extractor | Python metadata + model chuẩn hóa thành `BOIPNormalizedCR`; đã có output chạy thật trước đó | Chưa nối intake; đầu vào/output thiếu provenance đủ chi tiết; có cắt giới hạn và giá trị mặc định |
| CAB engine | Rule về khung giờ, dự phòng, quy mô, rollback, phân cấp; có test | Chưa có luồng package thực đi xuyên suốt; adapter BO IP còn tự điền dữ liệu quan trọng |
| Phân tích lan truyền | Có backend, API và xử lý giao diện riêng | Ẩn điểm khởi chạy trên UI hiện tại; giữ backend/API để dùng lại khi cần |
| CAB trực tiếp | Engine rule có kiểm tra quy tắc CAB | Cần rà soát fallback đầu vào và giới hạn kiểm tra; chỉ chạy trên dữ liệu BO xác nhận |
| NetBox/DCIM | Adapter site/rack/host/VM/service instance; contract mạng mở rộng | Contract có NetworkDevice/Interface không chứng minh đã ingest và đánh giá end-to-end loại node đó |
| Copilot/GraphRAG | Có giải thích theo template/rule và truy vấn graph | Không coi tên lớp “LLM” hoặc mô tả “zero hallucination” là bằng chứng đã gọi model |
| Telemetry | Có evaluator trên mẫu đo truyền vào | Chưa xác nhận có nguồn telemetry production và chính sách độ mới dữ liệu nối vào package |
| Giao diện package | Inventory và tổng node/lệnh/KPI, hàng đợi chờ | Chưa có bàn rà soát từng bước và nguồn như ảnh; chưa xuất đầy đủ kết quả từ UI |

Căn cứ mã nguồn: `app/intake/{classifier,models,service}.py`, `app/mop/{parser,models,linter,copilot}.py`, `app/parsers/bo_ip_extractor.py`, `app/rules/{bo_ip_models,cab_deterministic_engine}.py`, `app/impact/`, `app/adapters/netbox317.py`, `app/graph/contracts.py`, `app/static/app.js`, `docker-compose.yml`, `requirements.txt`.

### 3.1. Phát hiện trực tiếp trên package NETFLOW

Đọc lại hai output đã xuất và workbook gốc:

| File/output | Số liệu quan sát |
|---|---|
| NETFLOW qua rule | 1 node; 123 bản ghi lệnh = 5 PRE_CHECK + 114 EXECUTE + 4 POST_CHECK; 5 KPI |
| NETFLOW qua LLM | 1 node; 75 bước = 13 PRE_CHECK + 50 CONFIG + 8 POST_CHECK + 4 OTHER |
| So khớp chuỗi lệnh duy nhất sau `strip()` | Rule 49; LLM 42; giao nhau 40 |
| Workbook INTERNET.PING đi kèm | Bị nhận MOP/READY; 45 bản ghi = 23 PRE_CHECK + 22 POST_CHECK; không có EXECUTE; metadata action vẫn là REBOOT |

Không dùng các con số này làm điểm accuracy. Lệnh giống nhau có thể xuất hiện hợp lệ nhiều lần; LLM đọc cả GUIDE còn rule có cách nhóm khác. Cần so trên từng vị trí nguồn, node, điều kiện và thứ tự. Đặc biệt, 123 so với 75 không chứng minh LLM tốt hơn hoặc đã bao phủ đủ.

`INTERNET.PING` cho thấy cần tách **vai trò tài liệu** khỏi **khả năng đọc cấu trúc**. Có sheet Execute/Affected Nodes không đủ để kết luận file là kịch bản tác động chính.

### 3.2. Vấn đề phải giải quyết trước khi nối LLM vào sản phẩm

- `extract_raw_mop_context()` giới hạn tổng 300 dòng trên các sheet, lấy tối đa 15 cột. Nội dung dài có thể thiếu phần sau mà không có coverage manifest.
- `normalize_cell_str()` làm phẳng newline và bỏ chuỗi bắt đầu bằng `#`. Không được áp dụng cách làm sạch này lên bản CLI gốc; dấu xuống dòng và một số dòng bắt đầu `#` có thể là nội dung cần giữ.
- Ghép các ô không rỗng thành chuỗi làm giảm thông tin cột; GUIDE được gom paragraph rồi table, không bảo toàn thứ tự tài liệu đầy đủ.
- Output `CommandStep` thiếu `source_ref`, `expected_output` và phase độc lập. Chưa thể dựng đầy đủ giao diện như ảnh từ schema này.
- `has_service_impact=False` mặc định không phân biệt “tài liệu xác nhận không ảnh hưởng” và “không tìm thấy thông tin”. Cần UNKNOWN và tách khai báo tài liệu khỏi ảnh hưởng do graph tính.
- `to_cr_evaluation_request()` có fallback ngày hiện tại, 00:00, 60 phút, KV1, node thay thế, rollback 15 phút và giả định cô lập khi không reboot. Những giá trị đó không được đi vào thẩm định thật nếu thiếu bằng chứng.
- `max_tokens=8192` không đảm bảo đủ output; JSON đúng schema vẫn có thể thiếu lệnh. Chưa có kiểm tra coverage hoặc manifest các đoạn đã xử lý.
- LangChain có trong virtualenv đã kiểm tra, nhưng chưa khai báo ở `requirements.txt`; cấu hình Compose chưa truyền các biến LLM vào API container. Local thành công không chứng minh container chạy được.

### 3.3. Cấu hình Modal hiện tại

Lần chạy LLM thành công diễn ra **trước** lần cập nhật `.env` gần nhất. Lần cập nhật đó đã thay endpoint ứng dụng bằng `https://api.modal.com/v1` và chỉ lưu phần token ID.

Kiểm tra hiện tại: `/v1/models` tại host đang cấu hình trả HTTP 200 nhưng `Content-Type: application/grpc`, không phải JSON danh sách model. Key hiện tại không có dạng combined proxy token. Vì vậy chưa xác nhận được khả năng inference của cấu hình hiện tại.

Theo [Modal Endpoints](https://modal.com/docs/guide/endpoints) và [Proxy Tokens](https://modal.com/docs/guide/webhook-proxy-auth), client tương thích OpenAI cần URL endpoint triển khai và bearer token ghép ID với secret. Phải đặt đúng thông tin trong cấu hình bí mật tại máy chạy; không suy đoán giá trị thiếu, không chép bí mật từ tài liệu vào báo cáo.

Cũng đã phát hiện tài liệu nội bộ chứa cấu hình bí mật dạng rõ. P0 cần thay bằng placeholder và quản lý secret ngoài tài liệu; báo cáo này không sao chép các giá trị đó.

## 4. Pipeline mục tiêu

```mermaid
flowchart TD
    A[Package CR và tài liệu gốc] --> B[Inventory, hash, vai trò tài liệu]
    B --> C[Đọc cấu trúc, giữ cell và paragraph gốc]
    C --> D[Script, phase, đầu việc, node, bước lệnh]
    D --> E[Rule cấu trúc và kiểm tra tĩnh]
    D --> F[LLM chú giải phần chưa rõ và GUIDE]
    E --> G[Đối chiếu bằng chứng và bất đồng]
    F --> G
    G --> H[Bàn rà soát BO và xác nhận]
    H --> I[Đối soát node với graph]
    I --> J[Impact, conflict và rule CAB]
    J --> K[Báo cáo kết quả và hồ sơ audit]
    H --> K
```

Không cần graph đầy đủ để BO đọc và sửa hồ sơ. Nhưng phần đánh giá ảnh hưởng phải ghi UNKNOWN/PARTIAL nếu chưa đối soát được node hoặc chưa đủ topology; không gộp trạng thái này với trạng thái parser.

## 5. Hợp đồng dữ liệu đề xuất

Đây là thiết kế nội bộ đề xuất; chưa thay đổi public API. Nếu cần endpoint hoặc response version mới, chốt hợp đồng trước khi triển khai.

| Thực thể | Trường chính và ý nghĩa |
|---|---|
| Artifact | id, hash, tên/đường dẫn, vai trò, mức hỗ trợ đọc, trạng thái parse, lý do phân loại |
| Script | artifact_id, tên, kiểu manual/VIPA/check-only, order_candidate, order_source, order_confirmed |
| SourceRef | artifact_hash, sheet, hàng/cột/range; hoặc paragraph/table/cell DOCX; vị trí gốc của merged cell |
| WorkItem | tên đầu việc, mô tả, phase, node scope, nhóm bước, liên kết GUIDE |
| Step | id ổn định theo nguồn, thứ tự, phase, action_kind, node_ref, CLI nguyên bản, expected_output nguyên bản |
| RollbackLink | bước/nhóm nguồn, bước/nhóm rollback, điều kiện kích hoạt, trạng thái đã đối chiếu |
| Annotation | rule/LLM/human, nhãn đề xuất, source_refs, giải thích, model/prompt/rule version, trạng thái chấp nhận |
| Finding | thiếu dữ liệu/bất đồng/vi phạm, mức độ, căn cứ, đối tượng bị ảnh hưởng, đề xuất xử lý |
| ParseRun | input hashes, parser/model/prompt version, coverage, thời gian/token, lỗi theo artifact/chunk |
| Review | người rà soát, quyết định sửa/chấp nhận, thời điểm, giá trị trước/sau, lý do |

Quy tắc bắt buộc:

- `phase` tách khỏi `action_kind`. Một lệnh kiểm tra trong sheet Execute vẫn có phase EXECUTE nhưng action_kind CHECK.
- `raw_command` bất biến; normalized text và gợi ý chỉnh lệnh ở trường khác. Không để LLM sửa hoặc sinh lệnh rồi trình bày như lệnh tài liệu.
- Merged cell chỉ kế thừa trong phạm vi merge hoặc nhóm có quy tắc rõ. Không tự áp node đầu tiên cho mọi lệnh.
- Giữ quan hệ nhiều-một hoặc một-nhiều giữa thao tác và rollback; không ép mọi lệnh show/thiết lập phiên phải có rollback 1:1.
- Không deduplicate lệnh theo nội dung đơn thuần. Hai lệnh giống nhau trên khác node hoặc khác thời điểm vẫn là hai bước.
- Trường chưa có bằng chứng để null/UNKNOWN; không đổi thành false hoặc giá trị demo.

## 6. Cách áp dụng LLM

### Phần nên giao cho LLM

1. Hiểu mô tả hành động và đầu việc để đề xuất CONFIG/CHECK/ISOLATION/RESTORE/REBOOT/OTHER.
  2. Đọc GUIDE để tìm mục tiêu, ảnh hưởng được tác giả khai báo, điều kiện dừng, thứ tự, nghiệm thu và ứng cứu.
3. Đề xuất liên kết đầu việc–GUIDE và phát hiện mâu thuẫn giữa hai tài liệu.
4. Tóm tắt phát hiện đã có bằng chứng để BO đọc nhanh.

### Phần giữ bằng code/rule

Đọc file/cell; bảo toàn CLI; định danh nguồn; sheet phase; kiểm tra schema/địa chỉ/placeholder; kiểm tra phạm vi output; đối soát node được khai báo; tính coverage; áp dụng checklist/quy định CAB trực tiếp. Không tính lan truyền dịch vụ từ topology.

Ưu tiên trong Execute: mô tả hành động → đầu việc → rule CLI làm fallback. Nếu mô tả mâu thuẫn với CLI, sinh finding thay vì buộc nhận một kết quả. Rule sheet được ưu tiên cho phase nhưng không đủ xác nhận chức năng của lệnh.

### Tích hợp có kiểm soát

- **Chế độ đối chiếu ban đầu:** LLM tạo annotation bên cạnh kết quả rule; không ghi đè bản trích xuất gốc. BO nhìn được bất đồng và chọn kết quả.
- Chia chunk theo script, phase, node và đầu việc; giữ đủ ngữ cảnh mode CLI và rollback. Ngân sách theo token ước lượng, không dùng giới hạn dòng cứng âm thầm.
- LLM nhận step IDs và source refs do parser tạo, chỉ trả annotation và evidence refs hợp lệ. Server kiểm tra tất cả ID/range và quote có trong nguồn.
- Ghi riêng coverage đầu vào, chunk thất bại, output bị cắt và bước chưa được chú giải. Không coi parse JSON thành công là parse toàn bộ.
- Timeout/retry có giới hạn, xử lý 429/5xx, trạng thái tạm thời/thất bại rõ ràng. Rule output vẫn đọc được nếu model lỗi.
- Cache theo hash artifact + nội dung chunk + parser/model/prompt version; không gọi lại những phần không thay đổi. Hiển thị tiến độ và lưu kết quả để không phải chạy lại sau restart.
- Tài liệu là dữ liệu đầu vào không đáng tin cậy đối với prompt: chỉ dẫn nằm trong file không được thay system policy, gọi tool hay truy cập graph tùy ý.
- Dùng provider hiện có; không thêm framework/production dependency trước khi chốt lựa chọn. Có thể dùng `httpx` đã khai báo cho adapter nhỏ, hoặc khai báo đầy đủ LangChain nếu giữ implementation đó.

**Điều kiện bật rộng:** cấu hình endpoint hợp lệ, parser nguồn có provenance, tập mẫu BO đã gán nhãn, không mất lệnh và có cơ chế từ chối kết luận khi thiếu dữ liệu. Chưa đủ điều kiện để nối nguyên extractor hiện tại vào nút xử lý production.

## 7. Kế hoạch theo thứ tự thực hiện

| Mốc | Công việc | Thành phần chính | Tiêu chí nghiệm thu |
|---|---|---|---|
| P0 — Baseline và cấu hình | Chốt corpus, hash, pipeline đang dùng; sửa cấu hình Modal; làm rõ trạng thái hỗ trợ/đủ hồ sơ; loại fallback thiếu căn cứ khỏi đường production | config, extractor, intake, docs, BO model adapter | Smoke request model trả nội dung đúng; không log secret; dữ liệu thiếu vẫn UNKNOWN; không kết luận dựa ngày/node tự điền |
| P1 — Parser có bằng chứng | Header mapping theo tên/alias; merged cell; raw CLI; script/work_item/node scope; phân loại MOP chính/check-only/KPI; inventory ZIP có kiểm soát | parser, classifier, models | Mọi dòng có nội dung được ghi nhận là đã đọc hoặc có lý do bỏ; từng lệnh truy về đúng source; không mất newline/node/rollback |
| P2 — Bàn rà soát BO | Card từng script, nhóm phase/đầu việc/node, bộ lọc, bảng lệnh/kết quả, bảng bằng chứng, sửa phân loại/thứ tự có audit | static app, API đọc parse result, persistence | Duyệt NETFLOW end-to-end; thấy file ping là check-only; đọc lại kết quả sau restart; filter và số đếm nhất quán |
| P3 — LLM hỗ trợ | Chunk, annotation có source refs, đối chiếu rule/LLM, kiểm tra output, cache, retry, giới hạn chi phí, tóm tắt GUIDE | LLM adapter, annotation service, review UI | Lỗi model không mất output rule; không thêm/sửa CLI nguồn; mọi annotation có căn cứ hoặc ghi chưa xác nhận |
| P4 — Chất lượng hồ sơ | Merge KPI/Formtest/Checklist/CR info; kiểm tra placeholder, pre/post, node trong bước so với node khai báo, rollback khả thi theo nhóm | package aggregator, linter, findings | Phân biệt thiếu tài liệu, lỗi dữ liệu và vi phạm; findings truy về nguồn; tài liệu hỗ trợ không tạo tác động giả |
| P5 — Checklist và CAB trực tiếp | Ánh xạ trường đã được BO xác nhận vào các quy tắc hồ sơ, thời gian và rollback phù hợp; trả findings kèm căn cứ | CAB service, mapper | Thiếu trường đầu vào tạo cảnh báo/chưa đủ dữ liệu; mọi vi phạm liên kết tới nguồn; không tự tính blast radius hay xung đột topology |
| P6 — Hoàn thiện vận hành | Lưu file/parse/run/review; background job và recovery; quyền truy cập; xuất JSON/CSV/HTML; lịch sử model/rule và monitoring | storage, API, deployment | Restart không mất hồ sơ; xử lý lại idempotent; xuất và tái dựng được căn cứ của một kết luận |

P1 và P2 có thể triển khai từng phần để BO dùng sớm. Phần lưu file/kết quả tối thiểu của P6 phải có ngay từ P2. P5 phụ thuộc việc BO chốt checklist và ánh xạ đầu vào; không cần dữ liệu DCIM/NetBox.

Không cần thêm Kafka/Spark hoặc chuyển toàn bộ frontend để giải quyết bài toán hiện tại. Tái sử dụng FastAPI, giao diện static, Pydantic, openpyxl, python-docx và các engine đang có; chọn hàng đợi/storage theo nhu cầu concurrency đo được.

## 8. Kế hoạch nghiệm thu và đo chất lượng

### Tập mẫu

- NETFLOW: nhiều dòng CLI, placeholder, kịch bản ping phụ trợ.
- Reboot switch: cô lập trước reboot, khôi phục, node/IP và pre/post.
- Thay đổi routing/FW: mode CLI, nhiều node, rollback theo cụm.
- VIPA: wrapper tự động, file execute/rollback và nguồn trong ZIP.
- Khi có workbook MYTEL trong ảnh, bổ sung mẫu nhiều đầu việc/node; chưa coi ảnh là ground truth 274 bước.

BO gán nhãn tối thiểu vai trò file, phase, đầu việc, node, lệnh và rollback trên tập mẫu. Cần tách mẫu phát triển khỏi mẫu nghiệm thu; không chỉ tối ưu cho NETFLOW.

### Chỉ số

| Chỉ số | Cách đo / yêu cầu |
|---|---|
| Bảo toàn lệnh | So chuỗi nguyên bản theo tọa độ; mục tiêu không sửa/mất ký tự trong phần đã đọc |
| Coverage nguồn | Dòng có nội dung = đã trích xuất + bỏ có lý do + chưa xử lý có thông báo |
| Gắn node | So source/merge scope và nhãn BO; đo riêng sai node và chưa xác định |
| Phân loại action | Precision/recall trên tập BO; báo riêng hành động nguy hiểm như shutdown/reboot |
| Rollback | So liên kết nhóm và điều kiện; không lấy số dòng có rollback làm bằng chứng khả thi |
| LLM grounding | Source refs tồn tại; trích dẫn khớp nguồn; không sinh CLI mới vào trường lệnh gốc |
| Tính hữu dụng | Thời gian BO tìm lệnh/lý do lỗi và số thao tác sửa trên một CR |
| Hiệu năng | Đo riêng read/parse, model, CAB trực tiếp và tổng; p50/p95, token và cache hit |
| An toàn khi thiếu dữ liệu | Không có endpoint, model timeout, thiếu GUIDE, node không match đều cho trạng thái đúng |

Đây là mục tiêu nghiệm thu đề xuất, chưa phải kết quả đạt được. Không cam kết “100% chính xác”, “zero hallucination” hoặc “dưới 10 giây” dựa trên một lần gọi model.

### Kiểm tra trong lần khảo sát này

- `./.venv/bin/pytest -q tests/test_cr_package_intake.py tests/test_bo_ip_extractor.py tests/test_cr_edge_cases.py -k 'not live'`: **23 passed, 1 deselected**; một cảnh báo deprecation từ Starlette/AnyIO.
- AST của 52 module Python: không có lỗi cú pháp.
- Kiểm kê corpus và đối chiếu output NETFLOW với tên sheet/header thực tế.
- Kiểm tra endpoint cấu hình: HTTP 200 nhưng không phải JSON API model; **không tính là kết nối inference thành công**.
- Không chạy lại live extraction, không kiểm thử trình duyệt hoặc xác nhận pipeline sản phẩm hoàn chỉnh trong lần này.

## 9. Đầu ra cuối cùng của sản phẩm

Mỗi lần xử lý phải lưu hồ sơ có phiên bản gồm inventory/hash nguồn, parse result, annotation LLM/rule, findings, review corrections và kết quả checklist/CAB trực tiếp nếu đủ dữ liệu.

- JSON: dữ liệu cấu trúc đầy đủ để truy vết và tích hợp.
- CSV hoặc bảng tải xuống: các bước lệnh cho BO rà soát; cân nhắc XLSX khi chốt nhu cầu.
- HTML/báo cáo đọc: vấn đề cần xử lý, mức độ đủ dữ liệu và căn cứ.
- Lịch sử: thay đổi parser/prompt/rule hoặc file đầu vào làm thay đổi kết luận nào.

Các file `outputs/parser-review/...` đã tạo trước đây là xuất thủ công phục vụ thử nghiệm. Trong code UI/API đã đọc, chưa có luồng tải đầy đủ các artifact này như một chức năng sản phẩm.

## 10. Phạm vi bàn giao của lần nghiên cứu

Đã hoàn thành khảo sát và kế hoạch này. Theo quyết định cập nhật, các nút và lối tương tác khởi chạy phân tích lan truyền được bỏ khỏi UI hiện tại, còn backend/API được giữ lại. Đưa LLM vào lớp chú giải có bằng chứng sau P1; chưa bật extractor hiện tại trực tiếp trong luồng package vì các lỗi đầu vào, provenance và cấu hình nêu trên.

Mốc thực thi đầu tiên: P0 và P1 trên NETFLOW cùng reboot, sau đó P2 để BO đánh giá được ngay trên giao diện. Khi endpoint và combined token được cấu hình đúng tại máy chạy, kiểm tra một yêu cầu inference nhỏ trước khi mở P3 cho hồ sơ thật.
