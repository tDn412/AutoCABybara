# Đề xuất: Kho tri thức chung cho thẩm định CR

Ngày: 18/10/2026. Trạng thái: đề xuất, chưa triển khai.

## 1. Mục tiêu

Khi đánh giá một CR, những tiêu chí mà quy tắc không kiểm được và LLM không tự kết luận được sẽ được đưa cho BO quyết định. Quyết định của BO được lưu lại thành tri thức chung, để các CR sau:

- ít phải hỏi BO hơn (tăng mức tự động),
- đánh giá đúng hơn (dùng lại quyết định đã có),
- nhất quán hơn giữa các người thẩm định.

Tài liệu, quy định mới nạp vào cũng phải bổ sung hoặc sửa được kho tri thức này, với ít thao tác tay nhất có thể.

## 2. Hiện trạng trong code

Đã có phiên bản đầu của vòng lặp này:

| Thành phần | File | Đang làm gì |
|---|---|---|
| Danh mục tiêu chí | `app/advisor/criteria.py` | 16 tiêu chí gốc + tiêu chí do LLM đề xuất (hiện có 2). LLM gom các nhận xét cùng ý về một tiêu chí chuẩn |
| Chấm tiêu chí | `app/advisor/criteria_eval.py` | Kiểm được bằng code thì dùng code (10/16); còn lại LLM chấm 2 lượt, lệch nhau hoặc thiếu dẫn chứng thì "Chưa chắc" và vào danh sách BO chọn |
| Phiếu BO | bảng `criteria_votes` | BO chọn Bắt buộc / Không áp dụng / Tùy trường hợp, mỗi CR một phiếu |
| Chốt tiêu chí | `assess()` | Chốt khi lựa chọn dẫn đầu có ≥ 5 CR và cận dưới Wilson ≥ 0,6. "Không áp dụng" đã chốt vẫn hiện lại ở ~1/10 CR để kiểm tra trôi |
| Phản hồi nhận xét AI | `ai_feedback` | BO bấm Đúng / Sai cho từng nhận xét |
| Luật QĐ 1703 | `app/rules/cab_deterministic_engine.py` | Viết tay bằng Python; file `data/cab_rules_1703.yaml/json` chỉ là danh mục, không điều khiển logic |
| Tìm kiếm | `app/knowledge/index.py` | BM25, không có embedding |

Dữ liệu thực tế: mới có **1 phiếu BO** trên 1 CR. Vòng lặp chưa được dùng thật.

### Những điểm còn thiếu

1. **Phiếu "Tùy trường hợp" là ngõ cụt.** Hệ thống không biết tuỳ vào cái gì, nên không học được khi nào tiêu chí áp dụng. Phần lớn tiêu chí thực tế là có điều kiện (theo mảng, loại thiết bị, loại thao tác, mức rủi ro).
2. **Gộp hai câu hỏi khác nhau vào một phiếu.** "Tiêu chí này có bắt buộc không" (quy định chung) khác với "CR này có đạt tiêu chí không" (kết luận cho một CR). Hiện chỉ lưu câu thứ nhất, nên không đo được LLM chấm đúng hay sai.
3. **Không lưu lý do và tiền lệ.** Quyết định của BO không kèm lý do, không dùng lại được làm ví dụ cho LLM ở CR sau.
4. **Tri thức từ quy định nằm trong code.** Thêm hoặc sửa một yêu cầu của QĐ 1703 phải sửa Python, nên không thể "nạp tài liệu mới để làm giàu kho".
5. **Tìm kiếm chỉ theo từ khoá.** Thử trên dữ liệu thật: hỏi "không còn thiết bị backup" ra bảng mảng Truyền dẫn và Cơ điện; hỏi "làm vào giờ hành chính" ra nguyên tắc làm việc của Hội đồng tư vấn.

## 3. Nguyên tắc thiết kế

- Tri thức là **dữ liệu có phiên bản**, không phải code. Mỗi mục tri thức có nguồn (điều khoản văn bản hoặc quyết định BO trên CR cụ thể).
- **Không có gì vào kho mà không qua người duyệt.** Máy chỉ đề xuất.
- Luật mức chặn (vd quy tắc 1 node) **không bao giờ** bị tự động bỏ qua.
- Mức tự động tăng dần theo số liệu đo được, không bật một lần cho tất cả.
- Mọi thay đổi kho phải chạy lại trên các CR đã có kết luận BO trước khi áp dụng (kiểm tra hồi quy).

## 4. Mô hình dữ liệu

### 4.1 Mục tri thức (thay cho "tiêu chí" hiện tại)

| Trường | Ví dụ |
|---|---|
| `id`, `version` | `crit-make-before-break` v3 |
| `statement` | Khi thay thế tuyến phải thêm tuyến mới trước rồi mới xoá tuyến cũ |
| `scope` (điều kiện áp dụng) | mảng = IP; thao tác ∈ {thay route}; vai trò node ∈ {PE, gateway} |
| `check` | `RULE:<template>` / `LLM:<rubric>` / `MANUAL` |
| `severity` | chặn / cảnh báo / ghi chú |
| `sources` | `QĐ1703:L311-324`, hoặc quyết định BO trên CR 404408 |
| `status` | đề xuất / đang dùng / ngừng dùng |
| `relations` | thay thế mục X, mâu thuẫn với mục Y |

### 4.2 Đặc trưng ngữ cảnh của CR

Tính bằng code từ hồ sơ, dùng để khớp `scope` và để gom phiếu theo nhóm:

- mảng, lớp mạng (từ GNOC, MOP info)
- vai trò và hãng của node (từ DCIM và cú pháp lệnh)
- loại thao tác chính (thêm/xoá route, đổi interface, reload, nâng cấp phần mềm…), suy từ lớp lệnh đã có trong `command_risk.py`
- có cặp dự phòng hay không, mức rủi ro, lần đầu hay không

Nhóm ngữ cảnh = tổ hợp một vài đặc trưng chính, vd `IP · thay route · PE`.

### 4.3 Hai loại phản hồi của BO, lưu riêng

1. **Kết luận trên CR này:** Đạt / Không đạt / Không áp dụng cho CR này. Bắt buộc nhập một câu lý do khi khác với máy.
2. **Tính áp dụng chung** (chỉ hỏi khi tiêu chí chưa chốt cho nhóm ngữ cảnh): Bắt buộc / Không áp dụng / Tùy. Chọn "Tùy" thì chọn tiếp **tùy vào gì** từ danh sách đặc trưng ở 4.2. Cách này biến "Tùy" thành điều kiện `scope` có thể học được.

Mỗi quyết định lưu kèm: CR, đặc trưng ngữ cảnh, phiên bản kho, người quyết định, lý do. Đây là **kho tiền lệ**.

## 5. Vòng lặp khi đánh giá một CR

1. Tính đặc trưng ngữ cảnh của CR.
2. Lấy các mục tri thức có `scope` khớp (lọc theo điều kiện, không dùng tìm kiếm ngữ nghĩa cho bước này).
3. Với mỗi mục:
   - `RULE`: chạy luật.
   - `LLM`: LLM chấm theo rubric. Đầu vào gồm hồ sơ, kết quả các luật, và **2–3 tiền lệ gần nhất** của cùng tiêu chí trong cùng nhóm ngữ cảnh (kèm lý do của BO).
4. Phân loại kết quả:
   - **Tự quyết:** luật cho kết quả, hoặc LLM chấm tiêu chí đã đủ tin cậy (mục 6).
   - **Gợi ý sẵn:** máy đề xuất kết luận, BO chỉ cần bấm xác nhận.
   - **Cần BO:** LLM không chắc, hoặc tiêu chí chưa đủ dữ liệu.
5. Ghi phản hồi của BO vào kho tiền lệ và cập nhật điểm tin cậy.

## 6. Chấm điểm tin cậy và mức tự động

Theo dõi hai con số riêng cho mỗi (tiêu chí, nhóm ngữ cảnh):

**a) Tính áp dụng.** Tỷ lệ BO chọn Bắt buộc / Không áp dụng. Giữ cách hiện có (cận dưới Wilson + số phiếu tối thiểu), nhưng tính **theo nhóm ngữ cảnh**. Nhóm ít phiếu thì lùi về nhóm rộng hơn: nhóm → mảng → toàn bộ.

**b) Độ đúng của máy.** Tỷ lệ kết luận của máy (luật hoặc LLM) trùng với kết luận của BO trên từng CR. Dùng phân phối Beta hoặc cận dưới Wilson. Có thêm trọng số giảm dần theo thời gian để phản ánh thay đổi gần đây.

| Mức | Điều kiện (ví dụ, chỉnh theo số liệu thật) | Hệ thống làm gì |
|---|---|---|
| 0. Luôn hỏi | dưới 10 quyết định, hoặc độ đúng < 0,7 | Hiện vào danh sách BO quyết định |
| 1. Gợi ý | độ đúng ≥ 0,7 | Điền sẵn kết luận, BO bấm xác nhận |
| 2. Tự áp dụng | độ đúng ≥ 0,9 trên ≥ 30 quyết định | Tự kết luận; ~1/10 CR vẫn hỏi BO để kiểm tra trôi |
| Không bao giờ tự bỏ | luật mức chặn | Luôn báo |

Các điểm cần xử lý thêm:
- **BO bất đồng nhau** trên cùng nhóm ngữ cảnh: không chốt; đưa vào danh sách cần thống nhất.
- **Kiểm tra trôi:** mẫu kiểm tra định kỳ cho thấy BO đổi ý thì hạ mức tự động của tiêu chí đó.
- **Phiên bản kho thay đổi:** điểm tin cậy tính lại trên các quyết định thuộc phiên bản còn hiệu lực.

## 7. Nạp tài liệu và quy định mới

Đây là quy trình chạy nền (không có người chờ), nên phù hợp với gateway nội bộ hay bị timeout.

1. **Đăng ký văn bản:** số hiệu, ngày hiệu lực, phạm vi, văn bản bị thay thế. Mỗi lần nạp là một phiên bản.
2. **Chuyển đổi giữ cấu trúc:** dùng Docling (giấy phép MIT, chạy offline; đọc PDF/DOCX/XLSX, giữ tiêu đề, bảng, vị trí trang/ô). Cắt theo đơn vị điều khoản (điều, khoản, mục, dòng bảng). Mỗi đơn vị có ref `số hiệu:mục:trang/dòng`.
3. **Trích yêu cầu bằng LLM:** chỉ lấy câu mang tính quy định ("phải", "cấm", "không được", "tối đa", "bắt buộc"…), điền theo mẫu ở 4.1. **Bắt buộc trích nguyên văn câu gốc**; code kiểm tra câu trích có trong văn bản, không có thì loại. Mỗi đơn vị điều khoản là một lời gọi nhỏ, có checkpoint, nên timeout chỉ làm chạy lại một đơn vị.
4. **So với kho hiện có:** tìm mục gần nhất (tìm kiếm lai, mục 8), rồi LLM phân loại: **Mới / Trùng / Sửa đổi** (khác ngưỡng, khác phạm vi) **/ Mâu thuẫn / Thay thế**.
5. **Chọn cách kiểm tra:**
   - Yêu cầu có tham số rõ (khung giờ, ngưỡng %, số node, thời gian rollback) → gán vào một **mẫu luật có tham số** có sẵn (`TIME_WINDOW`, `THRESHOLD`, `REQUIRED_FIELD`, `PAIR_SEQUENCE`, `ROLLBACK_SLA`…). Không cần viết code mới.
   - Không có tham số rõ → `LLM:<rubric>` với câu gốc làm rubric.
   - Không xác định được → `MANUAL` (chỉ nhắc BO).
6. **Duyệt thay đổi:** người phụ trách tri thức (không phải BO lúc đang thẩm định) duyệt **danh sách thay đổi**, không phải đọc lại cả văn bản.
7. **Kiểm tra hồi quy rồi xuất bản:** chạy phiên bản kho mới trên các CR đã có kết luận BO, báo "nếu áp dụng, N CR đổi kết quả, gồm …". Duyệt xong mới xuất bản. Kết quả cũ của CR tự thành "cần chạy lại" (cơ chế phiên bản đã có).

Việc kèm theo: chuyển dần 10 nhóm luật QĐ 1703 đang viết bằng Python sang mẫu luật có tham số. Code chỉ còn giữ phần mẫu luật.

## 8. Tìm kiếm và hạ tầng model

### Tìm kiếm lai
- Giữ BM25 cho mã kỹ thuật (tên node, VRF, IP, số hiệu).
- Thêm tìm kiếm vector bằng **BGE-M3** (giấy phép MIT, hỗ trợ tiếng Việt, đầu vào tới 8.192 token, một model cho cả dense và sparse).
- Gộp kết quả bằng RRF, sau đó xếp lại bằng **bge-reranker-v2-m3** với tập nhỏ đứng đầu.
- Dùng ở ba chỗ: chat, bước 4 khi nạp tài liệu, và tìm tiền lệ tương tự. Riêng việc chọn tiêu chí cho một CR (mục 5 bước 2) vẫn lọc theo điều kiện, không dựa vào tìm kiếm ngữ nghĩa.

### Hạ tầng
- Gateway hiện không có API embedding. Cần chạy BGE-M3 và reranker trên server nội bộ (chạy được bằng CPU với khối lượng nhỏ; nên có GPU khi số tài liệu lớn), qua một connector mới trong `app/connectors/`, có bản giả lập như các nguồn khác.
- Gateway LLM: theo dõi hiện tại, tốc độ dao động 5–10 lần. Đã có stream, ngưỡng im lặng, suất ưu tiên cho chat.
  - Việc có người chờ (chat, BO xác nhận) dùng lời gọi ngắn.
  - Việc nạp tài liệu và hồi quy chạy nền, chia nhỏ, có checkpoint.
  - Khi xin được luồng không timeout, chuyển các việc nền dài sang luồng đó.
- Ngữ cảnh dài: với văn bản nhỏ như QĐ 1703 (~600 dòng), có thể đưa nguyên văn bản vào lời gọi chấm tiêu chí thay vì tìm kiếm. Tìm kiếm chỉ cần khi kho tài liệu lớn lên. Cần đo xem cách nào cho kết quả tốt hơn.

## 9. Đo lường

Không có số liệu thì không biết vòng lặp có tốt lên không. Cần:

- **Bộ câu hỏi tìm kiếm** (~50 câu, có đoạn nguồn đúng) để đo recall@k: BM25, lai, lai + rerank.
- **Bộ CR có kết luận BO:** lấy từ giai đoạn chạy song song (shadow), đã có cơ chế ghi `machine_at_decision`.
- Chỉ số theo dõi mỗi tháng:
  - tỷ lệ tiêu chí máy tự quyết,
  - độ đúng so với BO (theo tiêu chí, theo nhóm ngữ cảnh),
  - số câu BO phải trả lời cho mỗi CR,
  - tỷ lệ BO đổi ý ở mẫu kiểm tra định kỳ,
  - số cặp BO bất đồng.

## 10. Lộ trình đề xuất

| Giai đoạn | Việc | Điều kiện xong |
|---|---|---|
| 1. Nền dữ liệu | Đặc trưng ngữ cảnh; tách hai loại phản hồi BO; lý do bắt buộc; kho tiền lệ; bộ câu hỏi tìm kiếm và đo BM25 | Có số đo BM25; phiếu mới lưu đủ ngữ cảnh |
| 2. Tìm kiếm lai | Connector BGE-M3 + reranker; RRF; đo lại | Recall@k tăng có ý nghĩa so với BM25, nếu không thì giữ BM25 |
| 3. Học từ BO | Điểm tin cậy theo nhóm ngữ cảnh; 3 mức tự động; tiền lệ trong prompt LLM; thống kê bất đồng | Chạy shadow 1 tháng, có chỉ số ở mục 9 |
| 4. Nạp tài liệu | Docling → trích yêu cầu → so kho → duyệt → hồi quy → xuất bản; mẫu luật có tham số | Nạp lại QĐ 1703 bằng quy trình này, ra kết quả khớp bộ luật viết tay |
| 5. Mở rộng | Chuyển hẳn luật QĐ 1703 sang mẫu luật; thêm mảng ngoài IP; thêm văn bản khác | Theo nhu cầu |

Giai đoạn 4 có một phép thử tốt: nạp lại chính QĐ 1703 và so với bộ luật đã viết tay. Kết quả lệch ở đâu thì biết quy trình trích yêu cầu còn yếu ở đâu.

## 11. Rủi ro

- **Ít dữ liệu:** với lượng CR hiện tại, cần nhiều tháng mới đủ phiếu để chốt theo nhóm ngữ cảnh. Giai đoạn đầu chủ yếu là gom dữ liệu.
- **Học theo thói quen chứ không theo quy định:** BO có thể quen bỏ qua một yêu cầu đang có hiệu lực. Mục tri thức có nguồn là văn bản thì không cho phép tự hạ xuống "Không áp dụng" chỉ bằng phiếu BO; phải qua người phụ trách tri thức.
- **Trích sai từ văn bản:** đã giảm bằng yêu cầu trích nguyên văn và bước duyệt danh sách thay đổi, nhưng vẫn cần người duyệt có chuyên môn.
- **Kho phình to, trùng lặp:** cần bước so kho (mục 7.4) và rà soát định kỳ các mục ít dùng.
