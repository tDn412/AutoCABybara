# BÁO CÁO KỸ THUẬT AUTOCAB — HIỆN TRẠNG VÀ KIẾN TRÚC PHÁT TRIỂN

Ngày lập: 21/09/2026. Repository: `cloud-impact-lab`.

Đối tượng sử dụng: nhóm phát triển, kỹ sư BO IP, người thẩm định CAB và người dựng sơ đồ kiến trúc. Báo cáo đối chiếu mã nguồn trong workspace; phần thiết kế đề xuất được ghi rõ, không coi là chức năng đã triển khai.

## 1. Mục tiêu và phạm vi nghiệp vụ

AutoCAB hỗ trợ thẩm định yêu cầu thay đổi (Change Request — CR), giai đoạn đầu áp dụng cho mảng IP. Hệ thống cần tổng hợp hồ sơ, xác định đối tượng chịu tác động, kiểm tra kịch bản và rollback, phân tích ảnh hưởng theo topology, phát hiện xung đột giữa các CR và hỗ trợ kiểm tra quy định CAB.

Đơn vị đầu vào là **một hồ sơ CR gồm metadata và nhiều file đính kèm**, không chỉ một file MOP. Hồ sơ có thể chứa MOP Excel, GUIDE Word, KPI, Form Test, checklist, script VIPA, rollback, Work Order hoặc tài liệu xác nhận.

Đầu ra mong muốn là báo cáo có thể kiểm chứng: thông tin CR, file nguồn, node đã đối soát, phạm vi ảnh hưởng, rủi ro/xung đột, kết quả từng tiêu chí, dữ liệu còn thiếu và đề xuất xử lý. Kỹ sư và Hội đồng CAB sử dụng kết quả để xem xét. Phạm vi hiện tại không bao gồm tự động SSH hay đẩy lệnh thay đổi vào thiết bị.

Hai giai đoạn tiếp nhận:

1. Thử nghiệm: kỹ sư tải hồ sơ từ hệ thống CR, chọn một thư mục trên dashboard, xem inventory rồi yêu cầu xử lý.
2. Tích hợp: connector nhận metadata và attachment từ hệ thống CR; đưa vào cùng pipeline. Cần xác nhận hệ thống nguồn và API thực tế trước khi thiết kế adapter cụ thể.

## 2. Kết luận hiện trạng

Đã có nền tảng ứng dụng và nhiều module chuyên biệt: FastAPI, Neo4j, giao diện đồ thị, parser MOP, schema BO IP, engine quy định CAB, impact propagation, conflict detection, scheduling và intake theo thư mục. Chưa có luồng tích hợp đầy đủ từ thư mục CR thật đến báo cáo thẩm định dựa trên topology IP thực tế.

Ba khoảng trống chính:

- **Dữ liệu:** chưa có topology IP có thẩm quyền bao phủ các đối tượng trong hồ sơ; node network V2 mới có contract, chưa đồng nghĩa đã có graph thực tế.
- **Chuẩn hóa:** đang tồn tại nhiều schema và đường parser; package API chưa sử dụng hybrid extractor và chưa gộp nội dung file phụ trợ.
- **Tích hợp:** package chưa được đối soát entity, chưa chuyển tự động sang các engine impact/CAB; kho package còn nằm trong RAM.

Không đưa ra tỷ lệ hoàn thành tổng thể vì chưa có backlog được chốt trọng số và bộ tiêu chí nghiệm thu xuyên suốt. Test phần mềm đạt không đồng nghĩa nội dung bóc tách đúng hoặc mô hình ảnh hưởng đầy đủ.

## 3. Stack và cấu trúc repository

### 3.1 Công nghệ được xác nhận trong cấu hình

| Thành phần | Công nghệ / phiên bản | Vai trò |
| --- | --- | --- |
| Runtime | Python 3.12, theo Dockerfile | Backend và parser |
| API | FastAPI 0.116.1; Uvicorn 0.35.0 | HTTP API, phục vụ static frontend |
| Schema | Pydantic 2.11.7 | Validation request/response và domain models |
| Graph DB | Neo4j 5.26 Community; driver 5.28.2 | Topology và lịch sử phân tích |
| Excel | openpyxl 3.1.5 | Đọc XLSX |
| Word | python-docx 1.2.0; parser MOP còn đọc XML trong DOCX | Trích nội dung tài liệu |
| Frontend | HTML/CSS/JavaScript thuần; Cytoscape bản vendor local | Dashboard và đồ thị |
| Kiểm thử | pytest 8.4.1; httpx 0.28.1; Node test runner | Backend/API và logic animation |
| Triển khai | Docker Compose | API, Neo4j, tiến trình batch |

Hybrid extractor import `langchain_openai` và `langchain_core`, nhưng `requirements.txt` hiện chưa khai báo hai dependency này. Vì vậy không thể dựa vào môi trường phát triển đã cài sẵn để kết luận container build mới chạy được module hybrid.

### 3.2 Các thư mục chính

| Đường dẫn | Nội dung |
| --- | --- |
| `app/main.py`, `app/config.py` | Khởi tạo API, lifespan Neo4j, settings, health, HTTP log |
| `app/api/` | Graph, impact, review queue, package intake, các API mở rộng |
| `app/intake/` | Models hồ sơ/file, classifier và xử lý package |
| `app/mop/` | Parser và linter MOP, models lệnh/KPI |
| `app/parsers/bo_ip_extractor.py` | Trích xuất BO IP kết hợp đọc cấu trúc và LLM |
| `app/rules/` | Schema BO IP/CAB, deterministic CAB engine |
| `app/adapters/` | NetBox export adapter và webhook handler |
| `app/graph/` | Repository Neo4j, contracts, constraints, seed, analysis store |
| `app/impact/` | Change effect, propagation, conflict, scheduler, audit, batch và các module mở rộng |
| `app/static/` | Dashboard, đồ thị, animation, trang DCIM |
| `data/` | Dữ liệu topology/CR dùng trong ứng dụng và demo |
| `BO_IP/` | Corpus hồ sơ BO IP dùng khảo sát/kiểm thử |
| `tests/` | Test unit, API, graph, rules, parser và frontend |
| `docs/` | Tài liệu nghiệp vụ, tracking và kỹ thuật |

## 4. Nguồn dữ liệu và corpus

Hai vùng khảo sát chính: `BO_IP/CAB mock data` và `BO_IP/CR Manual`. Thư mục CR Manual có **9 thư mục CR**, dù mô tả ban đầu nói 8.

Các tình huống thể hiện trong tên thư mục gồm: kết nối HA firewall; chuyển server NTP; cập nhật iRule F5; reboot switch; policy chặn traffic; xử lý lỗi FPC; shutdown interface; NetFlow IPv4/IPv6; thay đổi cấu hình port đối tác. Mẫu VIPA nằm trong khu vực CAB mock data.

Corpus này cung cấp bằng chứng về cấu trúc hồ sơ và ý định thay đổi. Nó không tự cung cấp một bản topology đầy đủ của mạng đang chạy. Không được lấy quan hệ dự kiến trong MOP để mặc định cập nhật thành hiện trạng Master Graph.

Cần lập manifest được kỹ sư xác nhận cho từng CR: danh sách file, mục đích file, target kỳ vọng, lệnh/pre-check/post-check/rollback, KPI, vendor, loại thay đổi và các trường còn thiếu. Manifest này là cơ sở đo parser, thay vì chỉ kiểm tra chương trình không crash.

## 5. Pipeline intake hiện đang thực thi

### 5.1 Trình tự trên dashboard

1. `cr-folder-input` cho chọn thư mục bằng cơ chế `webkitdirectory` của trình duyệt.
2. JavaScript tạo inventory tức thời với đường dẫn tương đối, dung lượng và phỏng đoán mục đích theo tên file.
3. Nút kiểm tra package đọc file sang base64 và gọi `POST /api/v1/cr-packages`.
4. Server kiểm tra payload, phân loại theo cấu trúc/tên file, trả package và artifacts.
5. Dashboard hiển thị purpose và support status; cho phép xử lý khi có artifact READY.
6. Nút xử lý gọi `POST /api/v1/cr-packages/{package_id}/process`.
7. Dashboard hiển thị số node, cặp lệnh, KPI và blocker. Chưa có trình xem chi tiết toàn bộ nội dung/phát hiện của từng artifact.

### 5.2 Validation và lưu trữ

`CRPackageService.create()` kiểm tra relative path, tên file, base64, kích thước khai báo và SHA-256 nếu client cung cấp. Giới hạn khai báo: tối đa 200 file, 15 MiB/file và 100 MiB/package.

File READY có nội dung trùng hash với file đã gặp được chuyển IGNORED. Đây là bỏ qua trùng nội dung trong một package, không phải idempotency giữa nhiều lần upload.

Package và bytes file được giữ trong dictionary của process với `RLock`. Chưa có lưu file bền vững, retention hay giới hạn tổng bộ nhớ của nhiều package. Giới hạn dung lượng trong service diễn ra sau khi request đã được nhận và dữ liệu base64 được giải mã; chưa phải cơ chế giới hạn HTTP streaming.

### 5.3 Phân loại file

| Dữ liệu | Cách nhận diện hiện tại | Khả năng xử lý thực tế trong package |
| --- | --- | --- |
| MOP XLSX | Có sheet execute và affected nodes tương ứng | Gọi `MOPParser.parse_workbook_details()` |
| VIPA XLSX | Khớp chữ ký MOP và path/name có VIPA hoặc SR_VN | Dùng chung parser MOP; chưa có adapter VIPA chuyên biệt |
| GUIDE DOCX | Tên có guide/hướng dẫn | Đọc nội dung và đếm các bước trong bundle |
| DOCX khác | Phân loại theo tên hoặc coi là guide phụ trợ | Thường PARTIAL và bị bỏ qua ở bước process |
| KPI / Form Test / Checklist | Tên file hoặc sheet | PARTIAL; chưa gộp nội dung file riêng vào CR |
| ZIP | Phần mở rộng | Có nhãn PACKAGE; chưa duyệt entry hay giải nén trong service |
| XLS | Phần mở rộng | UNSUPPORTED |
| 7z / MSG | Phần mở rộng | UNSUPPORTED |
| Lock file | Tiền tố `.~lock.` hoặc `~$` | IGNORED |
| XLSX lỗi | openpyxl không đọc được | INVALID |

Tên parser lưu trên artifact chỉ là metadata. Ví dụ `zip-inventory-v1` không chứng minh hiện đã có parser ZIP chạy. WORK_ORDER và ROLLBACK_SCRIPT có trong enum nhưng classifier hiện chưa có nhánh chuyên biệt để nhận diện chúng.

### 5.4 Kết quả và trạng thái

Kết quả gồm metadata, target nodes, paired commands, KPI trong workbook MOP, per-file result và provenance cấp package/file. GUIDE hiện chỉ đóng góp số bước vào file result, chưa hợp nhất nội dung với lệnh MOP.

Node được loại trùng theo `(name, ip)`. Metadata của các MOP được cập nhật tuần tự, nên nhiều MOP có thể ghi đè trường metadata nhau. Chưa có cơ chế xác định nguồn ưu tiên và xử lý mâu thuẫn giữa file.

Luồng trạng thái thực tế: tạo package → READY/PARTIAL → PROCESSING → FAILED hoặc REQUIRES_REVIEW. Dù enum có PROCESSED, đường xử lý hiện không kết thúc bằng trạng thái đó. `ready_for_review_queue` luôn False; blocker đối soát Master Graph luôn được thêm. Đây chưa phải kết quả kiểm tra graph.

Completeness hiện chỉ xét MOP/VIPA và GUIDE. Chỉ số 100% ở đây không có nghĩa đủ hồ sơ CAB theo nghiệp vụ.

## 6. Các đường chuẩn hóa đang tồn tại

| Đường xử lý | Model / kết quả | Hiện trạng tích hợp |
| --- | --- | --- |
| Package mới | `CRPackageProcessResponse` | Hỗ trợ nhiều file nhưng chưa gọi impact/CAB |
| Single-file/preset cũ | `CRStandardizeResponse`, `standardized_cr` | Có `/api/cr/standardize` và `/api/cr/submit` |
| Hybrid BO IP | `BOIPNormalizedCR` | Có extractor riêng và chuyển sang CAB evaluation request |
| Impact | `ChangeRequest`, `ProductionChangeRequest` | Cần target_id/type và action theo contract impact |
| Compliance | `CREvaluationRequest` | Gọi deterministic CAB engine |

Luồng cũ vẫn chứa fallback demo như action REBOOT, target `host:compute-17` và thời gian cố định khi thiếu input. `MOPParser` cũng mặc định action REBOOT. Cần thay bằng trạng thái chưa xác định và bằng chứng trước khi nối vào đánh giá tự động.

Hybrid extractor có logic đọc sheet, xử lý merged cell, chuẩn hóa chuỗi, placeholder và trích xuất ngữ nghĩa. Luồng package mới chưa gọi module này. Việc có schema và test module không đồng nghĩa chức năng hybrid đang được dùng khi người dùng bấm xử lý thư mục.

**Đề xuất:** xây lớp chuyển đổi từ các parser sang một CR chuẩn hóa chung; giữ các API cũ tương thích. Mỗi trường cần nguồn file/sheet/dòng hoặc đoạn văn, trạng thái có/thiếu/mâu thuẫn, kết quả kiểm tra và người xác nhận nếu đã sửa tay. Action không suy ra được phải giữ UNKNOWN/needs-review, không tự chọn reboot.

## 7. Master Graph và topology

### 7.1 Mô hình hiện có

Graph hiện hỗ trợ các thực thể hạ tầng cloud và dịch vụ: Site, Rack, Host, VM, ServiceInstance, Service, Database, Cache, MessageQueue, Team và CR, cùng các loại tài nguyên mở rộng như RouteTable, FirewallPolicy, LoadBalancerTarget và LoadBalancerListener.

Các quan hệ tiêu biểu là LOCATED_IN, RUNS_ON, HAS_INSTANCE, DEPENDS_ON, OWNED_BY và TARGETS. Đây là mô hình phục vụ tính phụ thuộc và lan truyền ảnh hưởng; không tự tương đương mô hình routing/data plane của mạng IP.

### 7.2 Network V2 đã bổ sung ở mức contract

| Node | Trường chuyên biệt hiện khai báo |
| --- | --- |
| NetworkDevice | vendor_id, role_id, site_id, platform, model, serial_number, management_ip |
| DeviceComponent | device_id, component_type, slot, part_number |
| Interface | device_id, interface_type, admin_status, speed_mbps |
| IPAddress | address, vrf_id |
| Prefix | prefix, vrf_id |
| VLAN | vlan_id |
| VRF | route_distinguisher |
| Circuit | circuit_id, provider_id |
| BGPNeighbor | local_asn, remote_asn, peer_address, vrf_id |
| HAGroup | mode |
| Vendor | slug |
| DeviceRole | slug |

Các model kế thừa provenance chung: id/name, source/source_id, observed_at, schema_version, environment, lifecycle/operational status, ingestion_run_id. Schema có uniqueness constraint theo id. Trường địa chỉ hiện phần lớn là string, không phải mọi ràng buộc mạng đã được kiểm tra chặt.

Whitelist quan hệ đã mở rộng với HAS_COMPONENT, HAS_INTERFACE, HAS_IP, IN_VRF, CARRIES_VLAN, CONNECTED_TO và các quan hệ khác. Whitelist không cung cấp sẵn mapping endpoint hay logic lan truyền.

Một khoảng trống trực tiếp: `TargetType` của impact hiện chưa có NETWORK_DEVICE, INTERFACE, BGP_NEIGHBOR và các target mới tương ứng. Cần mở rộng action registry, change effect và propagation cùng schema, không chỉ thêm label vào Neo4j.

### 7.3 NetBox adapter

`NetBox317Adapter.transform()` nhận export dạng dictionary, trả canonical topology gồm sites, racks, hosts, VMs, service instances và relationships, kèm missing inputs. Adapter này chưa chuyển đầy đủ topology network V2. Có `netbox_webhook.py`, nhưng đó là xử lý sự kiện topology NetBox, không phải connector lấy CR từ portal.

Chưa có căn cứ trong lần báo cáo này để xác nhận độ bao phủ của graph so với mạng vận hành. Các số node/edge từ demo trước đây không được dùng làm bằng chứng graph production.

### 7.4 Thiết kế cần triển khai

Tách hai loại dữ liệu: **observed topology** từ inventory/telemetry có thẩm quyền và **proposed change** từ CR. Entity resolution cần hostname alias, IP theo VRF/site và interface theo thiết bị; phân biệt MATCHED, AMBIGUOUS, NOT_FOUND. Không ép trường hợp nhiều ứng viên thành một target chắc chắn.

Mỗi snapshot/quan hệ cần nguồn, thời điểm quan sát, độ mới và trạng thái xác minh. Độ tin cậy của kết quả phân tích phải phản ánh dữ liệu thiếu hoặc cũ. Từ kết nối vật lý đến ảnh hưởng dịch vụ cần thêm bằng chứng routing, policy, HA, redundancy và service dependency.

## 8. Phân tích ảnh hưởng, xung đột và CAB

### 8.1 Change effect và propagation

`ChangeEffectModel` chuyển action/target thành tác động ban đầu; `ImpactPropagationEngine` duyệt lan truyền bằng hàng đợi. Các đường hiện có gồm Host → VM → ServiceInstance → Service, đánh giá số replica còn hoạt động và phụ thuộc downstream. Có xử lý các nhóm tài nguyên mở rộng và storage multipath theo rule hiện có.

`ImpactResult` lưu trạng thái ảnh hưởng, thực thể ảnh hưởng, các bước giải thích và thông tin thiếu/giả định chưa hỗ trợ. `ImpactAnalysisService` có request hash, idempotency và analysis store. Phân tích là mô phỏng theo dữ liệu/rule, không phải quan sát sự cố thực tế.

Các CR IP như shutdown interface, lỗi FPC, thay đổi BGP/ACL hoặc F5 iRule cần mapping tác động chuyên biệt. Chưa thể suy ra độ chính xác cho các trường hợp này chỉ từ engine cloud hiện có.

### 8.2 Conflict và scheduling

Conflict detector xem giao nhau khung giờ, cùng target, dịch vụ cùng bị tác động và các trường hợp redundancy/storage được code hỗ trợ. Scheduler sử dụng resource/failure-domain keys, dịch vụ ảnh hưởng, mức ưu tiên/rủi ro, cửa sổ bảo trì và recovery buffer.

Engine có thể giữ CR ở trạng thái chưa được xếp lịch khi tác động UNAVAILABLE cần quyết định con người. Xếp lịch không đồng nghĩa CR đã được phê duyệt hoặc đã thực thi.

### 8.3 Quy định CAB

`DeterministicCABEngine` chứa các nhóm kiểm tra trình tự thời gian, tác động ban ngày, khung giờ theo domain, blackout billing, đồng thời/blast radius, active-standby, phạm vi mở rộng, rollback SLA và safeguards, cùng phần checklist OCS. API `/api/cab/evaluate` gọi engine trên request chuẩn hóa.

Phạm vi nghiệp vụ giai đoạn đầu là IP; các chức năng OCS/cloud có trong repository cần đặt là năng lực sẵn có, không mặc định là yêu cầu nghiệm thu BO IP.

Quyết định/routing do engine tính là kết quả hỗ trợ thẩm định. Chưa có bằng chứng pipeline package hiện trả báo cáo CAB hợp nhất đã được xác nhận bởi người duyệt.

### 8.4 Giải thích ngôn ngữ tự nhiên

Có module `graph_rag.py`, nhưng đoạn retrieval hiện sử dụng so khớp chuỗi với node/CR và có fallback demo. Không nên vẽ thành một nền tảng vector search hoặc LLM production đã hoàn chỉnh. Khi đưa vào kiến trúc đích, mô tả là khối giải thích dựa trên bằng chứng, đứng sau phân tích deterministic.

## 9. API và lưu trữ

| API | Công dụng |
| --- | --- |
| `POST /api/v1/cr-packages` | Tạo, kiểm kê và phân loại package |
| `GET /api/v1/cr-packages` | Danh sách package trong process hiện tại |
| `GET /api/v1/cr-packages/{package_id}` | Metadata và artifacts |
| `POST /api/v1/cr-packages/{package_id}/process` | Parse file READY, tổng hợp kết quả |
| `POST /api/cr/standardize` | Luồng single-file/preset cũ |
| `POST /api/cr/submit` | Luồng cũ ghi CR vào JSON và đồng bộ graph |
| `GET /api/graph/master` | Topology cho dashboard |
| `POST /api/impact/analyze`, `/api/impact/analyze-combined` | Phân tích một hoặc nhiều CR |
| `GET /api/impact/analyses` | Danh sách phân tích đã lưu |
| `GET /api/review-queue`, `/api/conflict-groups` | Hàng đợi và nhóm xung đột |
| `POST /api/schedules/preview` | Đề xuất lịch |
| `POST /api/batches/run` | Chạy batch |
| `POST /api/cab/evaluate` | Kiểm tra quy định CAB |

Ba nơi lưu hiện tại có vai trò khác nhau: RAM cho package/file; JSON cho một phần dữ liệu CR/seed; Neo4j cho topology và impact analysis. Chưa có một transactional workflow thống nhất giữa chúng.

**Đề xuất kho bền vững:** lưu bytes nguyên bản theo content hash, metadata/version hồ sơ, trạng thái xử lý, output parser, mapping entity và bản báo cáo. Chưa chọn thêm sản phẩm database/object store trong phạm vi báo cáo; người dựng ảnh nên dùng biểu tượng lưu trữ chung và nhãn Planned.

## 10. Triển khai và vận hành

Compose định nghĩa ba service: `cab-impact-api`, `neo4j`, `cab-impact-batch`. API phục vụ frontend và backend cùng process; Neo4j có volume dữ liệu/log; batch gọi API theo script lịch. Chưa có queue/worker riêng cho parsing package.

API chạy Uvicorn; host ports trong cấu hình bind loopback. Neo4j health/readiness và application liveness được khai báo. Middleware API ghi request_id, HTTP method/path, status và duration. Lịch sử phân tích và request logging đã có nhưng chưa tương đương hệ thống metrics/tracing tập trung đầy đủ.

Trước pilot nhiều người dùng cần hoàn thiện persistence, xử lý đồng thời/retry, kiểm soát dung lượng, xác thực/phân quyền theo mô hình triển khai và quản lý secrets. Tài liệu bàn giao hoặc hình kiến trúc không đưa khóa truy cập, endpoint riêng hay dữ liệu nhạy cảm của hồ sơ vào hình.

## 11. Thiết kế kết nối CR Portal trong giai đoạn sau

“API” và “webhook” giải quyết hai nhu cầu khác nhau. API dùng để đọc danh sách/chi tiết hồ sơ và tải attachments. Webhook, nếu portal hỗ trợ, thông báo CR được tạo/cập nhật để connector quyết định tải lại. Nếu không có webhook, có thể polling API theo cursor hoặc thời gian cập nhật.

Chưa xác nhận tên sản phẩm portal, endpoint, auth, pagination, attachment permissions và semantics phiên bản; không nên tự gán một nền tảng cụ thể.

Contract đề xuất cho adapter: source system + CR ID + source version/updated time; metadata; attachment ID/name/hash/download reference; quan hệ phụ thuộc; thời điểm đồng bộ. Connector cần xử lý tải lại, sửa hồ sơ, file bị thay thế và lỗi từng attachment mà không tạo CR trùng.

Luồng local-folder và portal connector phải hội tụ tại cùng abstraction CRPackage. Sau intake, parser và các bước thẩm định không cần phụ thuộc cách tải file.

## 12. Kiểm chứng và giới hạn kết luận

Ngày 21/09/2026, trong lần đối soát ngay trước báo cáo này: 43 test intake, Graph V2, frontend contract, NetBox adapter và deterministic CAB passed; có một cảnh báo deprecation của thư viện test. `/api/health/live` local trả OK.

Lần triển khai trước đã ghi nhận 118 pytest và 4 test animation frontend passed. Đây là kết quả lịch sử, không phải một lần chạy lại toàn suite trong báo cáo này. Smoke test CR reboot trước đó chứng minh đường parse chạy được, chưa xác nhận toàn bộ các cặp lệnh trích ra đúng về ngữ nghĩa.

Chưa có: benchmark ground truth cho toàn corpus; đo precision/recall node và command; xác nhận rollback nhiều-nhiều; kiểm tra so sánh graph với hệ thống vận hành; test portal connector; kiểm tra UI trực quan đầy đủ trong phiên gần nhất.

## 13. Kế hoạch hoàn thiện và tiêu chí nghiệm thu

| Ưu tiên | Công việc | Kết quả cần có / tiêu chí hoàn thành |
| --- | --- | --- |
| P0 | Manifest và golden corpus | Từng CR có kỳ vọng file/target/lệnh/KPI được kỹ sư xác nhận; mọi lỗi parser được ghi nhận theo fixture |
| P0 | Chuẩn hóa chung, bỏ fallback demo | Không tự sinh target/action/thời gian khi thiếu căn cứ; trường thiếu/mâu thuẫn có trạng thái và provenance |
| P0 | Persistence package | Sau restart vẫn tải lại được hồ sơ, file gốc và kết quả; retry không tạo output chồng chéo |
| P1 | Parser file phụ trợ | KPI/Form Test/Checklist được hợp nhất có nguồn; file chưa hỗ trợ được báo rõ; rollback giữ đúng quan hệ nghiệp vụ |
| P1 | Network adapter V2 | Import export thực có thẩm quyền, kiểm tra node/edge, version/thời điểm và missing inputs |
| P1 | Entity resolution | Có matched/ambiguous/not-found và UI xác nhận; không ép match khi thiếu dữ liệu |
| P1 | Action/effect cho IP | TargetType, registry và propagation đồng bộ với graph V2; kiểm chứng tình huống IP bằng kỳ vọng kỹ sư |
| P1 | Tích hợp báo cáo | Một package đi hết chuẩn hóa → đối soát → impact/CAB → báo cáo với bằng chứng và blocker |
| P2 | CR Portal connector | Xác nhận API/auth; import/reimport theo phiên bản, xử lý update và attachment lỗi |
| P2 | Vận hành pilot | Phân quyền, giới hạn tải, logs/metrics, backup/restore và quy trình cập nhật rule được kiểm chứng |

Không chốt thời gian hoàn thành khi chưa có cam kết cấp dữ liệu topology và tài liệu API portal. Hai đầu vào này phụ thuộc phối hợp bên ngoài codebase.

## 14. Đặc tả bàn giao cho Antigravity dựng ảnh

### 14.1 Mục tiêu hình

Tạo một infographic kiến trúc AutoCAB theo bố cục nhiều vùng pipeline như ảnh tham khảo của người dùng: các khung nền pastel lớn, thành phần nhỏ bên trong, icon công nghệ phù hợp, đường nối có nhãn dữ liệu, các kho dữ liệu biểu diễn hình trụ. Đây là sơ đồ kiến trúc hệ thống, không phải ERD thuần hay danh sách box nối dọc.

Tiêu đề gợi ý: **AutoCAB — CR Intake, Network Knowledge Graph & CAB Assessment**. Phụ đề: **Implementation status · 21 September 2026**.

Nên xuất SVG để chỉnh sửa và PNG độ phân giải cao; có thể thêm PDF nếu cần chia sẻ. Không thêm công nghệ chỉ vì xuất hiện trong ảnh mẫu: Kafka, Spark, Flink, Airflow, Redis, MLflow không phải stack đã được xác nhận của AutoCAB.

### 14.2 Bố cục gợi ý

| Vùng | Vị trí gợi ý | Khối bên trong |
| --- | --- | --- |
| CR Intake & Parsing | Hàng trên, chiếm toàn chiều ngang | Local CR Folder; Future Portal Connector; FastAPI Intake; File Inventory/Classifier; MOP/GUIDE Parser; Auxiliary Parsers; Extracted CR Data |
| Network Knowledge Graph | Giữa bên trái | NetBox Export; Existing Adapter; Network V2 Adapter; Canonical Topology; Neo4j Master Graph |
| Normalization & Assessment | Giữa bên phải | Common CR Schema; Entity Resolution; Change Effect; Impact Propagation; CAB Rules; Conflict/Scheduling |
| Dashboard & Review | Hàng dưới bên trái | File Inventory; Impact Graph; Assessment Report; Engineer/CAB Review |
| Evidence & Operations | Hàng dưới bên phải | Package/File Storage; Analysis History; Provenance; Request Logs; Docker Runtime |

Hybrid extractor đặt là nhánh module bên cạnh parser, nhãn “Existing module — integration pending”. Common schema, entity resolution và báo cáo hợp nhất phải có nhãn Planned hoặc Integration pending. Neo4j và dashboard là thành phần đã có, nhưng luồng dữ liệu IP thực vào đó vẫn chưa hoàn chỉnh.

### 14.3 Danh mục khối và nhãn trạng thái

| ID | Nhãn trên hình | Trạng thái |
| --- | --- | --- |
| SRC1 | Downloaded CR Folder | Implemented input |
| SRC2 | CR Portal API / Event Connector | Planned |
| IN1 | FastAPI · CR Package Intake | Implemented |
| IN2 | Inventory · Classification · SHA-256 | Implemented |
| IN3 | MOP XLSX / GUIDE DOCX Parser | Implemented, partial extraction coverage |
| IN4 | KPI / Test / Checklist / Archive Parsers | Pending; classification only today |
| IN5 | BO IP Hybrid Extractor | Existing module, not connected to package API |
| ST1 | Package & Attachment Store | RAM today; durable storage planned |
| NM1 | Common Normalized CR | Integration pending |
| TP1 | NetBox Export Adapter | Implemented, limited topology scope |
| TP2 | Network Topology Adapter V2 | Planned |
| TP3 | Network V2 Contracts | Implemented schema |
| KG1 | Neo4j Master Graph | Implemented; real IP coverage unverified |
| ER1 | Entity Resolution | Planned |
| AN1 | Change Effect / Impact Engine | Implemented for supported actions |
| AN2 | Deterministic CAB Rules | Implemented module/API |
| AN3 | Conflict Detection / Scheduling | Implemented module/API |
| RP1 | Unified Assessment Report | Integration pending |
| UI1 | Dashboard / Impact Graph | Implemented; package detail incomplete |
| US1 | Engineer / CAB Review | Target business workflow |
| ST2 | Impact Analysis History | Implemented in Neo4j |
| OP1 | Request Logs / Health | Implemented |

### 14.4 Danh sách kết nối để vẽ chính xác

| Từ → Đến | Nhãn dữ liệu / hành động | Trạng thái kết nối |
| --- | --- | --- |
| SRC1 → IN1 | Select folder / upload files | Có |
| SRC2 → IN1 | CR metadata + attachments | Dự kiến |
| IN1 → IN2 | Validate and inspect | Có |
| IN2 → ST1 | File bytes + manifest + hash | Có, RAM |
| IN2 → IN3 | READY MOP/GUIDE | Có |
| IN2 → IN4 | Supporting artifacts | Cần triển khai parser |
| IN3 → NM1 | Parsed fields + evidence | Cần adapter chuẩn hóa chung |
| IN4 → NM1 | KPI / test / checklist results | Dự kiến |
| IN5 → NM1 | BOIPNormalizedCR | Cần nối luồng package |
| TP1 → KG1 | Canonical topology import | Có transform; đường import tùy workflow, cần kiểm chứng vận hành |
| TP3 → TP2 | Validate network entities | Dự kiến |
| TP2 → KG1 | Observed network topology | Dự kiến |
| NM1 → ER1 | Hostnames / IPs / interfaces | Dự kiến |
| KG1 → ER1 | Candidate entities + aliases | Dự kiến |
| ER1 → AN1 | Resolved targets + change action | Dự kiến cho package |
| KG1 → AN1 | Dependencies / redundancy | Có cho engine hiện tại |
| NM1 → AN2 | CAB evaluation request | Có converter riêng; chưa nối package |
| AN1 → AN3 | Impact results | Có trong logic queue/scheduling |
| AN1 → ST2 | Result / evidence / request hash | Có qua analysis service |
| AN1 → UI1 | Affected graph / impact steps | Có |
| AN1 / AN2 / AN3 → RP1 | Impact + compliance + conflicts | Cần hợp nhất |
| RP1 → UI1 → US1 | Review report and evidence | Dự kiến cho luồng package hoàn chỉnh |
| IN1 → OP1 | Request ID / status / duration | Có qua middleware |

### 14.5 Quy ước hình và nội dung phải giữ

- Vùng nền pastel phân biệt nhóm chức năng; màu trạng thái nằm trên badge hoặc viền khối để không nhầm màu nhóm với tiến độ.
- Đường liền cho kết nối đã có; nét đứt cho phần dự kiến/cần tích hợp. Có legend giải thích.
- Gắn “Schema only” vào Network V2 Contracts và “RAM today” vào Package Store.
- Tách hồ sơ CR mang ý định thay đổi khỏi nguồn topology quan sát thực tế.
- Hình phải thể hiện điểm nghẽn entity resolution; không vẽ package đã chạy thẳng tới CAB report hoàn chỉnh.
- Không vẽ LLM là bộ quyết định cuối cùng. CAB rules và impact có logic deterministic; người thẩm định là đầu ra nghiệp vụ.
- Giới hạn logo vào công nghệ có thật: Python/FastAPI, Neo4j, Docker, NetBox; dùng icon tài liệu/Excel/Word/browser cho nguồn và giao diện. Không tự gán logo hệ thống CR chưa xác minh.
- Nếu quá nhiều chi tiết, tạo hai ảnh: tổng quan kiến trúc và hiện trạng triển khai. Giữ thống nhất ID/nhãn để đối chiếu báo cáo.

## 15. Căn cứ và cách sử dụng báo cáo

Căn cứ runtime: `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `app/main.py`. Căn cứ luồng intake: `app/intake/{models,classifier,service}.py`, `app/api/cr_packages.py`, `app/static/app.js`. Căn cứ parser/schema: `app/mop/`, `app/parsers/bo_ip_extractor.py`, `app/rules/bo_ip_models.py`. Căn cứ topology/analysis: `app/graph/`, `app/adapters/`, `app/impact/`, `app/rules/cab_deterministic_engine.py`.

Tài liệu nghiệp vụ/tracking trước đó là `docs/BO_IP_CAB_TRACKING_AND_SOURCE_OF_TRUTH.md`, bản ghi ngày 16/09/2026. Những phát biểu về hiệu năng/độ chính xác tuyệt đối trong tài liệu cũ không được coi là kết quả benchmark mới. Khi có khác biệt về trạng thái triển khai, đối chiếu đường gọi trong code và bằng chứng kiểm thử của báo cáo này.

Báo cáo này được tạo để bàn giao kỹ thuật và dựng hình; không thay đổi mã nguồn ứng dụng, không bổ sung dependencies và không xác nhận triển khai production.
