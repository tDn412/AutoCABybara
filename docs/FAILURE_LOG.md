# Failure log

## 2026-10-07 Task Review và refactor AutoCAB

**Kết quả:** Phát hiện lỗi runtime và logic; các test regression được bổ sung.
**Layer:** L3 — Test, L4 — Integration.
**Triệu chứng:** Worker pool đang chạy bị báo stopped; lịch đề xuất dùng ngày cố định; GET package sau restart không khớp list; SQLite connection không được đóng chủ động; các writer artifact dùng chung file tạm.
**Root cause:** Test status chỉ kiểm tra key tồn tại; test restart chỉ kiểm tra list; thiếu case concurrency, transaction closure và lịch khác ngày fixture.
**Fix harness:** Test giá trị status running/stopped, GET metadata sau restart, commit/rollback và connection closure cho cả hai repository, synchronized concurrent artifact writes, hash không hợp lệ, cleanup khi ghi lỗi, thứ tự nhóm xung đột và thời gian lịch thực tế.
**Tái hiện lần sau:** Có regression tests kiểm tra hành vi và edge cases.

**L3 — Test isolation:** So sánh checkpoint phát hiện test submit ingestion ghi vào `data/cr.json`, đổi `created_at` của CR-001. Đã redirect cả đường dẫn container và local sang file tạm trong test, kiểm tra file tạm được cập nhật và file nguồn giữ nguyên byte. Khôi phục dữ liệu nguồn từ checkpoint sau lượt chạy cũ.

**Sự cố tooling:** Script sửa hai repository dựa trên import anchor chung nhưng CRRepository không có anchor đó; script dừng sau khi sửa AdvisorStore. Một lệnh tìm kiếm sau đó chạy tại thư mục demo thay vì backend.
**Fix harness tooling:** Sửa CRRepository bằng patch cụ thể và đặt workdir backend rõ ràng cho kiểm tra tiếp theo; kiểm tra diff cùng tests của cả hai repository.

**Xác nhận cuối:** Backend 291 passed, 1 skipped; frontend 14 passed; demo 44 Python tests và 3 UI tests pass; smoke hai entrypoint pass. Dữ liệu CR giữ nguyên byte checkpoint sau lượt test cuối. Không có pytest failure.

## [2026-10-08] Task: Start AutoCAB after partial registry consolidation

**Layer:** L5 — Environment; L3 — Compatibility tests.
**Symptoms:** Host startup failed with readonly SQLite; Overview returned 500 on older plain-text DECISION events.
**Root cause:** Stale Docker-owned SQLite sidecars; the new decision reader assumed all existing values were JSON objects.
**Fix harness:** Added a regression test for legacy decision text in repository and Overview projections. Host database and zero-length WAL/SHM files backed up to `cloud-impact-lab/data/backups/host-startup-20261008-162439/`; no database user was active before moving stale sidecars. Before switching Docker/host execution, stop DB writers and verify WAL ownership; never remove a non-empty WAL without checkpointing.
**Checks:** Repository/Overview subset: 31 passed. HTTP health, CAB Studio and Overview API checked after restart. Full-suite result recorded below when available.

**Full-suite first pass:** 374 passed, 1 skipped, 1 failure in a date-sensitive checklist test. The test hardcoded its baseline to midnight 2026-10-08 but made the observation at the current time; after that date it no longer tested a baseline captured after an observation. Changed the fixture to observation time plus one second, preserving the intended failure gate and preventing an unintended live LLM call. The targeted regression passed.

**Final verification:** Full Python suite: 375 passed, 1 skipped (existing Starlette/AnyIO deprecation warning). Health, Overview API, CR list, CAB Studio and a folder CR detail returned HTTP 200. Overview and CR list both contained 23 mock records after local folder sync. Scoped diff whitespace check passed. Server running on 127.0.0.1:8000 with Neo4j ready; active PID recorded for the stop script.

## [2026-10-09] Task: Slide báo cáo tiến độ tuần

**Kết quả:** Hai lượt validation bản nháp lỗi; đã sửa và validation cuối PASS.
**Layer:** L2 — Context / L5 — Environment
**Triệu chứng:** Font xuất ra Aptos; subprocess import thiếu RUNTIME_NODE_MODULES.
**Root cause:** Builder dùng fontFamily thay cho typeface của text style, và chưa truyền runtime cho subprocess.
**Fix harness:** Builder dùng typeface, khai báo font policy và kiểm tra file xuất; lệnh chạy khai báo RUNTIME_NODE_MODULES theo bundled runtime.
**Checks:** Một slide, integrity/layout/font/import PASS; ảnh render đã kiểm tra trực quan. Không đổi mã ứng dụng.

## [2026-10-09] Task: Báo cáo HTML RAG và LLM

**Kết quả:** Lỗi chụp ảnh trung gian đã sửa; kiểm tra cuối PASS.
**Layer:** L5 — Environment / L4 — Integration
**Triệu chứng:** Chromium snap không truy cập profile tạm mặc định; polling giao diện làm accordion và vùng chụp thay đổi.
**Fix harness:** Dùng TMPDIR riêng trong snap/chromium/common; chụp vùng LLM sau khi mở accordion, kiểm tra tọa độ và tạm dừng JavaScript trước khi chụp qua CDP. Đối chiếu ảnh trực quan trước khi nhúng.
**Checks:** 5 trang có ảnh hợp lệ; Next/Previous, bàn phím, mở/đóng ảnh lớn, bố cục mobile và console JS PASS. Không sửa mã ứng dụng, không gọi LLM mới hoặc triển khai production.

## [2026-10-09] Task: Cập nhật báo cáo hai tuần theo họp 08/10

**Kết quả:** Kiểm tra mobile ban đầu lỗi do đọc kích thước trước khi resize hoàn tất; lượt cuối PASS.
**Layer:** L3 — Test
**Fix harness:** Chờ hai animation frames sau khi thay viewport rồi kiểm tra overflow. Rút khoảng cách trang đầu sau kiểm tra ảnh để tách metric khỏi footer.
**Checks:** 4 trang, ảnh nhúng, chuyển trang, bàn phím, phóng to ảnh, mobile, mở file offline và JS PASS. Nội dung họp được ghi thành điều kiện đề nghị, không coi là tích hợp production đã hoàn thành.

## [2026-10-09] Task: Chỉnh mẫu PowerPoint báo cáo AutoCAB

**Kết quả:** Lượt build đầu lỗi ID slide và cấu hình finalizer; bản cuối PASS.
**Layer:** L4 — Integration
**Fix harness:** Script dùng canonical slide ID từ inspect, khai báo runtime modules, tách thư mục đầu ra khỏi receipt và dùng receipt riêng cho từng bản. Kiểm tra render phát hiện footer xuống dòng; rút câu và tách vị trí hai dòng.
**Checks:** 6 slide render và rà soát trực quan; package integrity, layout geometry, font policy và import PPTX PASS. Không sửa mã ứng dụng.

## [2026-10-14] Task: Đọc CR bằng LLM (DeepSeek) và benchmark các cách đọc

**Kết quả:** Nhiều lỗi của agent/mình được phát hiện trong lúc benchmark; bản cuối PASS (423+ test).
**Layer:** L2 — Context / L3 — Test / L4 — Integration.
**Triệu chứng và root cause:**
- Parser xếp 34/37 lệnh ghi của CR thật vào pha "after": `current_action` ở `app/compat/bo_parser.py` được mang sang khối node kế tiếp (cột mô tả chỉ điền ở khối đầu). Kéo theo 59 lỗi "ghi trong pha check" giả. Fix: đặt lại khi sang node mới + test hồi quy trên CR thật.
- `command_risk.py` coi `end`, `configure terminal`, `copy running-config startup-config` là lệnh ghi: thêm loại CONTEXT.
- Phân tích tay của mình kết luận sai "5/10 node thiếu health-check": ô danh sách node bị cắt ở 90 ký tự khi in. Thực tế 8/10 có, chỉ 2 FortiGate thiếu. Cross-check bằng code phát hiện; đã sửa tài liệu tham chiếu.
- Prompt agent bị cắt mất định dạng đầu ra (trả tiếng Anh, MINOR hết); decision trả "REJECTED" bị loại oan; kiểm chứng trích dẫn so với nguồn không gồm đầu ra công cụ; cột rollback nằm cùng dòng cột thay đổi làm mọi cách đọc báo sai "thiếu rollback".
- Bộ lọc "mâu thuẫn với sự thật" lần đầu quá tham, loại oan nhận định đúng (rollback từng phần).
**Fix harness:** `app/mop/crosscheck.py` (kiểm chéo bằng code, 7 test), nhãn CHANGE/ROLLBACK khi trình bày file, mọi nhận định LLM phải có trích dẫn tồn tại trong CR, LLM không được gắn BLOCKING, bỏ phiếu 2 lượt, benchmark `scripts/benchmark_llm_review.py` + tham chiếu `tests/fixtures/reference_opinions/`.
**Benchmark (CR chính, 9 vấn đề tham chiếu, 5 lượt/ô):** global 1,4/9 FP 3,4; blocks+global 3,2/9 FP 1,0 (78 s); agent 2,8/9 FP 2,4 (19 s); structured 8,0/9 FP 0,8 (13 s). Chỉ 1 CR có tham chiếu chi tiết; điểm chấm là khớp từ khoá nên đọc như xu hướng.
**Tái hiện lần sau:** Không (có test hồi quy), nhưng cần tập CR có nhãn của BO IP để đo thật.

## [2026-10-14] Task: Tối ưu độ chính xác đọc CR bằng LLM (không giới hạn token)

**Kết quả:** PASS; phát hiện bộ benchmark ban đầu thiên lệch và sửa.
**Layer:** L3 — Test.
**Triệu chứng/root cause:** Chỉ có một CR tham chiếu nên dễ học vẹt. Bộ đột biến đầu (12 lỗi) toàn lỗi mà luật code đã thiết kế để bắt, nên mọi cấu hình LLM đều bão hoà 22–23/24 và thêm tính toán chỉ làm tăng nhận định lạ. Chấm tay 28 nhận định lạ: ~25% sai (ví dụ coi thứ tự rollback an toàn là lỗi); bộ kiểm chứng cùng model gật đầu với chúng (thiên lệch xác nhận).
**Fix harness:** thêm 4 đột biến chỉ LLM mới bắt được (M13–M16), kiểm chứng đối kháng cho từng nhận định, danh sách "VERIFIED OK" từ code, bỏ phiếu theo đa số, gợi ý chưa xác nhận bị gập lại và không ảnh hưởng quyết định. Thêm luật code: placeholder, rollback order, thiếu pre-check của đối tượng đổi, bước thủ công có ghi kết quả mong muốn.
**Kết quả đo:** lỗi chỉ LLM bắt được: xác nhận 7/10 (fast) -> 9/10 (accurate+verify); CR thật 7,0 -> 8,3/9, nhận định xác nhận đáng ngờ 0 -> 0,7 mỗi lượt. Phát hiện bão hoà ở lỗi code bắt được nên không dùng làm thước đo giá trị của LLM.
**Còn lại:** nhận định lạ vẫn ~25% sai; cần nhãn của BO IP trên nhiều CR thật; verifier cùng model nên thiên lệch xác nhận.

## [2026-10-14] Task: Đưa đánh giá AI thành bước pipeline có log chi tiết

**Kết quả:** PASS (441 pytest, 4 file test JS); chạy thật trên CR chính: job hoàn tất sau 111 giây, bước AI_REVIEW ghi 29 sự kiện có dữ liệu cấu trúc.
**Layer:** L4 — Integration.
**Thay đổi:** bước `AI_REVIEW` trong `AdvisorService` (chạy bởi worker nền, checkpoint khi retry); `advisory_events.data` (JSON có che bí mật) hiển thị ở nút Chi tiết; mỗi nhận định LLM có dấu vết (ai nêu, phiếu, kiểm chứng, kết luận); nhận định LLM chỉ ở mức WARNING/INFO nên không bao giờ chặn duyệt; bảng `cr_ai_feedback` + nút Đúng/Sai để thu nhãn thụ động.
**Sự cố nhỏ:** hai test đếm cứng "7 bước tiến trình" phải cập nhật thành 8 (hệ quả chủ ý của việc thêm bước).
**Chưa làm:** thống kê luật trên toàn bộ CR thật, đột biến trên CR thật, báo cáo so sánh máy với quyết định của BO (shadow mode).

## [2026-10-14] Task: Thống kê luật trên CR thật + chuyển sang gateway nội bộ (GLM-5.2)

**Kết quả:** PASS (447 pytest, 4 file test JS). Nhiều luật của mình sai với cú pháp thật; đã sửa theo số liệu `scripts/rule_stats.py` trên 13 CR đã chạy.
**Layer:** L2 — Context / L3 — Test / L5 — Environment.
**Triệu chứng và root cause (đo trên 13 CR thật):**
- `XCHK-ROLLBACK-ASYM` bắn ở 84% CR (3.327 phát hiện): so khớp nguyên văn nên trượt khi rollback có đuôi `description ...` (Huawei) và coi lệnh con trong ngữ cảnh (route-target, interface, address-family) là thay đổi cần nghịch đảo. Fix: so theo token; chỉ kiểm lệnh có nghịch đảo đơn giản (route, prefix-list, ip address).
- `XCHK-AFTER-VRF` mức ERROR bắn nhầm: không nhận `vpn-instance` (Huawei) và coi `show running-config vrf X` là chưa kiểm. Fix: tách "kiểm tra sai bảng" (ERROR) khỏi "thiếu kiểm tra cụ thể" (WARNING).
- Tên node rác ("STT", "DANH SÁCH NODE…") từ ô tiêu đề trong danh sách node khai báo: chỉ nhận node có trong bước hoặc có IP.
- `RISK-WRITE-IN-CHECK`: `config global` (FortiOS) bị coi là lệnh ghi; và parser xếp `delete ...` (Juniper) vào pha "after" vì kế thừa nhãn "Check sau"/tên đầu việc "Kiểm tra...". Fix: loại CONTEXT, và cú pháp lệnh ghi thắng nhãn kế thừa/tên đầu việc.
- `XCHK-TEST-UNPARSED` bắn ở 53% CR: giới hạn của parser Formtest, không phải lỗi CR; hạ xuống INFO.
- Gateway nội bộ cache phản hồi theo nội dung yêu cầu: các "lượt đa dạng" (nhiệt độ 0,4) trả kết quả giống hệt, bỏ phiếu mất ý nghĩa. Fix: mỗi lượt xoay thứ tự node và đổi cách đặt câu hỏi cho bộ kiểm chứng.
- Gateway có độ trễ đuôi (đa số 20–40 s, một phần kẹt 390–555 s hoặc lỗi 5xx) và các model khác (Qwen, gpt-oss) là model suy luận trả content rỗng khi hết token. Fix: timeout từng lượt 100 s + thử lại với yêu cầu hơi khác, song song tối đa 6 (4 cho chú giải); mặc định dùng cấu hình `fast`.
**Kết quả sau sửa:** CR bị khoá nút Duyệt do ERROR: 6/13 -> 2/13 (cả hai có vẻ là lỗi thật); số phát hiện trung vị mỗi CR 154 -> 52; đột biến trên CR thật: luật code phát hiện 44/47. GLM `fast`: 8/9 trên CR chính trong ~11 s (bằng `thorough` 8/9 nhưng ~800 s). Job đầy đủ 296 s -> 103 s sau khi chú giải chạy song song.
**Tái hiện lần sau:** Có test hồi quy (cú pháp Huawei/Nexus/FortiOS/Juniper, retry của gateway); chạy lại `scripts/rule_stats.py` sau mỗi thay đổi luật.
**Còn lại:** cần nhãn của BO trên mẫu nhỏ nhận định còn lại; `test_package_import` chập chờn khi máy đang bận; chưa có dữ liệu quyết định của BO để chạy `scripts/shadow_report.py`.

## [2026-10-14] Task: Tiêu chí chuẩn hoá + BO chọn Bắt buộc/Không áp dụng/Tùy + điểm tin cậy

**Kết quả:** PASS (456 pytest, 5 file test JS); chạy thật trên 2 CR: mỗi CR 9 tiêu chí chờ chọn, 5 tiêu chí xuất hiện ở cả hai CR.
**Layer:** L2 — Context / L4 — Integration.
**Thiết kế:** `app/advisor/criteria.py` (kho 16 tiêu chí hạt giống + tiêu chí LLM đề xuất; phiếu theo CR, phiếu mới nhất của mỗi CR tính một lần; chốt khi lựa chọn dẫn đầu có >=5 CR và cận dưới Wilson 80% >=0,6; Không áp dụng bị bỏ qua trừ mẫu kiểm tra định kỳ ~1/10 CR; Bắt buộc vẫn báo; luật code mức chặn không bao giờ bị chốt bỏ).
**Ép về tiêu chí chuẩn:** LLM chọn tiêu chí trong danh mục kèm điểm khớp 1-5; khớp <=2 thì đề xuất tiêu chí mới thay vì ép; tiêu chí mới trùng >=50% từ khoá với tiêu chí có sẵn thì gộp; lỗi LLM thì dùng so khớp từ khoá.
**Đo:** 138 nhận định của 13 CR thật -> 15 tiêu chí (1 mới), 12 tiêu chí ở >=3 CR (95% nhận định). Chấm tay 18 mẫu: ~3 bị ép sai trước khi siết prompt (khớp yếu phải thành tiêu chí mới).
**Giới hạn:** danh mục hạt giống rút từ chính các CR này nên tỉ lệ gom cao có phần lạc quan; chưa có phiếu thật của BO nên chưa kiểm chứng ngưỡng chốt; chưa có phạm vi (mảng/hãng) cho tiêu chí.

## [2026-10-14] Task: Chấm tự động mọi tiêu chí trên mỗi CR (bảng chấm)

**Kết quả:** PASS (461 pytest, 5 file test JS). Mỗi CR nay có bảng chấm đủ các tiêu chí: ĐẠT / KHÔNG ĐẠT / KHÔNG ÁP DỤNG / CHƯA CHẮC.
**Layer:** L2 — Context / L3 — Test.
**Thiết kế:** `app/advisor/criteria_eval.py`: tiêu chí chấm được bằng code (10/16) thì chấm bằng code; còn lại LLM chấm 2 lượt (xoay thứ tự node), chỉ giữ khi hai lượt đồng ý; ĐẠT luôn cần dẫn chứng có thật, KHÔNG ĐẠT vì thiếu sót (absence) không cần trích dẫn; lệch nhau hoặc thiếu dẫn chứng thì CHƯA CHẮC và vào danh sách BO chọn. Hàng đợi chia: cần BO chọn / vi phạm tiêu chí đã chốt Bắt buộc / đạt hoặc không áp dụng / đã chốt.
**Sự cố trong lúc làm (đều do luật của mình):**
- Văn bản ca test mang theo tên file (có chứa prefix) nên "ca test nhắc tới prefix" luôn đúng: loại bỏ dòng tiêu đề trước khi so khớp.
- `show running-config` chung chung được tính là kiểm tra đúng bảng mặc định: chỉ tính khi xem đúng VRF hoặc có hiển thị route.
- LLM chấm "Đạt" 2/2 cho CR có tiêu đề nói REMOVE mà lệnh thêm tuyến (prompt chưa có tiêu đề): thêm tiêu đề vào prompt và luật code so động từ tiêu đề với hành động.
- Bắt buộc trích dẫn làm tiêu chí dạng "thiếu" (không mô tả bán kính ảnh hưởng…) bị hạ thành CHƯA CHẮC dù hai lượt đều thấy thiếu: cho phép KHÔNG ĐẠT dạng thiếu sót.
**Đo:** code chấm đúng 10/10 lỗi chèn vào bộ đột biến, nền sạch không có KHÔNG ĐẠT nào, mỗi lỗi chỉ đổi đúng tiêu chí của nó; trên CR chính 16 tiêu chí chấm trong ~11-17 giây (4 KHÔNG ĐẠT do LLM 2/2, 1 ĐẠT, 2 CHƯA CHẮC).
**Giới hạn:** các tiêu chí do LLM chấm chưa có tập nhãn ngoài vài CR thử; kết quả KHÔNG ĐẠT của LLM dạng thiếu sót dựa vào hai lượt đồng ý.

## [2026-10-14] Task: Tăng tốc xem CR, gateway LLM, shadow mode, tách router CAB, phiên bản engine

**Kết quả:** PASS (480 pytest ×2 lượt liên tiếp, 23 test JS; smoke CAB Studio trên bản sao DB thật).
**Layer:** L4 — Integration / L3 — Test / L2 — Context.
**Triệu chứng đo được trước khi sửa (server thật):** chi tiết CR lớn 11,8 s và 53 MB JSON; polling job 0,6–1,4 s mỗi 2 s (endpoint events cùng job 5 ms); `GET /api/crs` 0,8 s cho 18 KB; `autocab.db` 144 MB, 118 MB là cột `bundle` không bao giờ được đọc; sync 60 s parse lại mọi thư mục.
**Root cause:** mỗi request parse lại file Office hai lần và đọc lại payload snapshot nhiều MB; polling dựng toàn bộ view chỉ để tính `stale`; listing `SELECT *`; khoá engine = hash mã nguồn nên mọi sửa mã làm mọi kết quả stale; ~8 client LLM riêng, mỗi job có pool riêng (tới 18 request đồng thời trong khi gateway nghẽn trên 4–6).
**Fix harness:** `app/cr/detail.py` (cache theo hash nội dung file, snapshot lưu một lần), migration v3 xoá bundle LOCAL_FOLDER (cần `VACUUM` để thu hồi dung lượng), `app/llm/gateway.py` (giới hạn đồng thời toàn tiến trình, `/api/health/llm`), `machine_at_decision` + `GET /api/shadow-report`, router CAB tách theo chủ đề với body Pydantic, `ENGINE_VERSION` tường minh, `AUTOCAB_LAB_ENABLED`. AGENTS.md §4.6 ghi quy ước mới.
**Sự cố trong lúc làm:**
- Cache khoá theo size+mtime có thể bỏ sót ghi đè cùng kích thước trong cùng tick đồng hồ: đổi sang hash nội dung + test hồi quy.
- LRU 6 mục < 23 thư mục làm sync 60 s parse lại toàn bộ (10 → 16 s): nhớ chữ ký thư mục đã sync, lần sau 20 ms.
- Hai test chập chờn có từ trước được tìm ra nguyên nhân: `test_reimport_same_code…` tạo xlsx hai lần (openpyxl ghi thời điểm hiện tại); `test_llm_covers_all_396…` giả định thứ tự request song song.
- Test patch `cab_compat._detail`/`time.sleep` cũ phải chuyển sang `cab_common` / `app.llm.gateway`.
**Kết quả đo sau sửa (bản sao DB):** chi tiết CR lớn 0,2 s, 11,7 MB (560 KB gzip; lần mở đầu sau khi file đổi vẫn ~5 s); CR thường 0,03 s, 0,95 MB; polling 0,02 s; listing 0,02 s; sync lặp 0,02 s.
**Chưa làm:** định danh người dùng/phân quyền (task #2); shadow report hiện có 1 quyết định, 0 so sánh được, 0 nhãn: cần BO dùng thật.

## [2026-10-15] Task: Tóm tắt 5W1H thông tin chung CR (GNOC)

**Kết quả:** PASS (493 pytest, 23 test JS; chạy thật trên bản sao DB với gateway GLM-5.2: 1.746 token, 0 câu bị loại do trích dẫn).
**Layer:** L1 — Specification / L3 — Test.
**Thiết kế:** BO dán Mô tả + các trường GNOC (quyết định 1a); cắt 6 mục theo tiêu đề template; 6 kiểm tra chéo (giờ trong mô tả vs cửa sổ CR, thực thi ngoài cửa sổ, "không ảnh hưởng dịch vụ" vs mức độ/cờ ảnh hưởng, Why chỉ là chỉ đạo, node mô tả vs MOP hai chiều, thiếu mục); LLM chạy nền, kết quả cache theo hash đầu vào + model + phiên bản prompt.
**Sự cố trong lúc làm:**
- Cảnh báo ảnh hưởng ban đầu trích văn bản đã bỏ dấu thay vì nguyên văn: sửa trích dòng gốc, test khẳng định nguyên văn.
- Chạy thật: LLM liệt kê lại từng node ở mục Where, dài hơn bản quy tắc `LEAF_{15…24} (10 node)`: mục Where có danh sách thiết bị không gửi LLM nữa.
- Dải node ban đầu có thể che khoảng trống (15…24 khi thiếu 18): chỉ dùng "…" khi liên tục.
**Còn lại:** CR mẫu trên GNOC không có trong thư mục local nên kiểm thử UI dùng CR khác (cảnh báo node lệch là đúng); chưa nạp tự động từ GNOC; người nhập vẫn tự khai báo (chờ task định danh).

## [2026-10-15] Task: Capabilities demo (tổng quan QĐ 1703, rà soát kịch bản, blast radius, chat RAG + VIPA MCP mock)

**Kết quả:** PASS sau khi sửa trong quá trình làm; 528 passed, 1 skipped.
**Layer:** L3 — Test; L4 — Integration.
**Triệu chứng:**
1. Chat trả FAILED (JSONDecodeError) với kết quả tool dài: chuỗi JSON bị cắt cứng ở 7.000 ký tự.
2. Nhận diện cú pháp theo hãng báo sai: `commit`/`quit` (dùng chung Juniper/Huawei), `interface GigabitEthernet…` (dùng chung Cisco/Huawei), `[edit]` của JunOS bị coi là tham số mẫu.
3. DCIM mock có 2 bản ghi trùng IP do chuẩn hoá tên node sai thứ tự regex.
4. Định dạng số trong cảnh báo dùng `.replace(',', '.')` trên cả câu.
**Root cause:** Thiếu test cho kết quả tool lớn; heuristic viết trước khi chạy trên 15 CR thật; dữ liệu mock không được kiểm tra trùng khoá.
**Fix harness:** `chat.service.fit()` rút gọn danh sách để JSON luôn hợp lệ (test chat dùng kết quả search thật); `tests/test_capabilities_api.py::test_command_family_detection` khoá các ca nhập nhằng; vendor trong DCIM mock suy từ cú pháp MOP thật; bổ sung quy ước capability/connector vào AGENTS.md §3, §4.6.
**Tái hiện lần sau:** Chạy capability mới trên toàn bộ CR trong `cab-assistant/` trước khi viết UI (đã làm cho blast radius và rà soát kịch bản).

## [2026-10-16] Task: Lỗi chặn ở "1. Kiểm tra MOP" báo nhầm / báo lệch (phần A)

**Kết quả:** PASS sau khi sửa; 539 passed, 1 skipped (`ENGINE_VERSION` 2026.10.16.2).
**Layer:** L3 — Test.
**Triệu chứng (CR_NORMAL_IP_20025404408):** 3 "lỗi chặn" trong đó 2 là báo nhầm: `WRITE_IN_CHECK` HIGH cho `copy running-config startup-config`/`save force` (sao lưu chuẩn) và `INCOMPLETE_STEP` cho ô rollback ghi rõ "không có rollback". Lỗi thật (`vrf context …T5…` ở Execute!E143 trong khi kiểm tra dùng T6) bị báo 4 lần ở ô kiểm tra sau, cùng một ID, không chỉ ra ô gây lỗi; rollback lặp lại đúng lệnh `no ip route` chỉ là WARNING.
**Root cause:** Bộ kiểm tra chỉ được thử trên ca tổng hợp, chưa đối chiếu từng phát hiện với ô Excel gốc của CR thật; báo theo ô bị ảnh hưởng thay vì ô gây ra.
**Fix harness:** `review_analysis.contextualize` hạ lệnh lưu cấu hình (khi trước đó không có lệnh ghi) và ô "không có rollback" xuống INFO; `crosscheck` gộp lệch VRF theo (node, VRF), trỏ ô `vrf context`, báo nghi gõ nhầm khi tên chỉ khác 1 ký tự; mã mới `XCHK-ROLLBACK-REPEATS-CHANGE` (ERROR). Test trên CR thật trong `tests/test_crosscheck.py`, `tests/test_review_completion.py`.
**Tái hiện lần sau:** Khi thêm/sửa luật MOP, liệt kê lỗi chặn trên các CR trong `cab-assistant/` kèm ô + lệnh gốc và đọc lại từng cái trước khi kết thúc.
**Phần B (hiển thị):** thẻ MOP ghi ô Excel · node · lệnh thay cho `step_uid`; gộp node dùng chung ô mẫu; gộp mã lỗi khác nhau trỏ cùng ô thành một thẻ ("cùng vấn đề: …"); tách thẻ theo mã + mức độ; tiêu đề chung theo loại lỗi. `XCHK-NO-TARGETED-PRE/POSTCHECK` neo vào ô đổi route thay vì health-check cuối. Test: `tests/frontend_autocab_progress.test.cjs`.

## [2026-10-18] Task: Kho tri thức, giai đoạn 1 (đặc trưng ngữ cảnh, phản hồi BO, tiền lệ)

**Kết quả:** PASS sau khi sửa; 601 passed, 1 skipped (`ENGINE_VERSION` 2026.10.18.1).
**Layer:** L1 — Specification; L3 — Test.
**Triệu chứng:**
1. Khoá nhóm ghép "mọi thao tác + mọi vai trò" cho ra mỗi CR một khoá riêng, không CR nào dùng chung phiếu (thấy khi chạy trên 5 CR thật).
2. Khoá `*` chung cho mọi CR làm CR khác loại hoàn toàn thành "tiền lệ" (test tiền lệ bắt được).
3. Thử hybrid BM25 + embedding trên bộ 39 câu: không vượt BM25; câu hỏi nhóm "diễn đạt khác" do người lập kế hoạch viết sau khi đọc đoạn nguồn nên bộ đo chưa phân biệt được.
**Root cause:** Thiết kế khoá nhóm chưa thử trên dữ liệu thật trước khi viết; bộ đo do cùng một người soạn câu hỏi và đáp án.
**Fix harness:** `bucket_keys()` cho mỗi CR nhiều khoá theo cặp (thao tác, vai trò); `precedents.similar` bỏ khoá `*`; test trên CR thật trong `tests/test_kb_context_features.py`, `tests/test_kb_precedents.py`; bộ đo ghi rõ hạn chế và chờ câu hỏi do BO viết.
**Tái hiện lần sau:** Thiết kế khoá hoặc bộ đo thì chạy thử trên 13 CR thật ngay từ đầu; câu hỏi đo phải do người khác với người viết đáp án soạn.

## [2026-10-20] Task: Chu trình đánh giá 5 bước, gộp module vào job, kết luận cuối (đợt 1, backend)

**Kết quả:** PASS sau khi sửa; 676 passed, 1 skipped (`ENGINE_VERSION` 2026.10.20.4).
**Layer:** L3 — Test; L5 — Environment (gateway LLM).
**Triệu chứng:**
1. Gán nhãn pha bằng LLM chạy mặc định (~25 lời gọi/CR 400 bước) nhưng không phép kiểm tra nào đọc nhãn; đo trên 7 CR: 93,6% trùng code, ~470 bước LLM sai, code không sai bước nào. Lý do bước 4 "Thiếu dữ liệu" khi timeout.
2. Bộ đọc MOP: `exit` (thoát chế độ con) đóng khối `configure`, làm 166 bước cấu hình (`evpn`, `vni`, `rd`, `route-target`) thành "chưa rõ pha".
3. Khi kết luận cuối dựa vào lỗi chặn, lộ ra báo nhầm có từ trước của bộ đọc MOP: biến VIPA `@{OldNextHop}` bị coi là tham số mẫu (520 HIGH ×2), công thức `=D20` không được tính (60 HIGH), `{master}` của JunOS là tham số mẫu, regex trong ngoặc kép (`[4-6]`) là tham số mẫu, bước không xác định pha bị coi là mâu thuẫn pha (166 HIGH), luật SAN `multipath` kích hoạt vì chữ `module`/`controller` trong lệnh Juniper. Lần đo đầu 9/13 CR "Đề xuất trả", sau khi sửa còn 2/13 (cả 2 có lỗi kịch bản thật đã đối chiếu ô Excel).
4. Bước AI toàn CR báo COMPLETE khi mọi lời gọi LLM lỗi (gateway trả 403: team mất quyền dùng `zai-org/GLM-5.2`).
5. Script benchmark của tôi đọc `issues` thay vì `opinion.issues` → lớp AI toàn CR 0/32; chấm từ khoá khớp nhầm tên file (M09, M13) và cảnh báo chung.
**Root cause:** Các luật của bộ đọc MOP được thử theo từng phát hiện, chưa bao giờ đo theo kết luận trên cả 13 CR; trạng thái bước chỉ phản ánh "đã chạy", không phản ánh lời gọi LLM thất bại; script đo không tự kiểm tra kết quả bất thường (0/32).
**Fix harness:** `scripts/benchmark_layers.py` (16 CR cấy lỗi, chấm từng lớp, lọc phát hiện có cả trên bản sạch) và `scripts/measure_pipeline.py` (13 CR thật, lưu sau mỗi CR); test `tests/test_evaluation_steps.py`, `tests/test_bo_parser_write_block.py`, `tests/test_ai_review_stage.py::test_failed_llm_calls_are_reported_not_hidden`; AGENTS.md §4.6 mô tả chu trình 5 bước và yêu cầu đo trước khi đổi AI ở bước nào.
**Tái hiện lần sau:** Đổi luật hoặc mức độ thì chạy `measure_pipeline.py` và đọc từng lỗi chặn đứng sau mỗi "Đề xuất trả"; số 0 hoặc 100% trong benchmark là dấu hiệu lỗi script, xem dữ liệu thô trước khi kết luận.
