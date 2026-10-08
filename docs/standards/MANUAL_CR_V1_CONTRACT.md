# Hợp đồng bộ mẫu CR Manual v1

Ngày: 2026-09-30. Phạm vi: intake thư mục và BO của `cloud-impact-lab`.
Không thay đổi schema API công khai, không bổ sung thư viện production.
Server cũ độc lập trong `cab-assistant/cab_mock` chưa chuyển sang hợp đồng này.

## Nguồn chuẩn và phiên bản

Các file gốc được giữ nguyên. Bản sử dụng trong test nằm ở
`../templates/cr_package_manual`, trùng byte với `../Mau file MOP Manual`.

| File | SHA-256 |
|---|---|
| Form file MOP.xlsx | 4aaf7efff0b76308ffbfa9790c907e0851b0121cb072495ea2366859d4031514 |
| Form file  GUIDE.docx | 670d0e29a5ec71feb0684c9753ac4d0d7675a8da91f49f72c1aa30b7ecba6e08 |
| Form file Checklist.xlsx | 6fa2bdd94a82298bea6296c39098093eb67dfd5efad042c2641a18dd50d9067a |
| Form file Formtest.xlsx | 7213b542af5d23237562be1e817652bcd78549fafcb1a9db90d05be057efb6a8 |

Phiên bản cấu trúc: `manual-cr-v1`; parser: `manual-parser/1.0`.
Hash xác định phiên bản file cụ thể, không dùng hash mẫu để từ chối bản đã điền.
Thay cấu trúc phải cập nhật hợp đồng, fixture và kiểm thử; không chỉ đổi tên file.

## Nhận diện và trạng thái

- `READY`: cấu trúc được nhận diện, có parser. Không có nghĩa hồ sơ đầy đủ hoặc đã duyệt.
- `PARTIAL`: chưa khớp cấu trúc được hỗ trợ, hoặc trích xuất còn thiếu sheet/dữ liệu.
- `INVALID`: Office hỏng, cấu trúc không đọc được hoặc cột bắt buộc bị trùng.
- `PROCESSED`: parser thực sự trích xuất dữ liệu. Kết quả nghiệp vụ vẫn cần BO rà soát.
- `content_status=INCOMPLETE`: có trường thiếu/placeholder/phát hiện cần bổ sung.
- `content_status=REQUIRES_REVIEW`: không phát hiện thiếu theo các kiểm tra hiện có;
  chưa chứng minh đúng thiết kế, tính đầy đủ theo mọi quy định hay được phê duyệt.

Giá trị nguyên bản luôn được giữ. Mỗi trường có trạng thái `EXTRACTED`, `MISSING`,
`PLACEHOLDER`, `UNEVALUATED_FORMULA` hoặc `DECLARED_NOT_APPLICABLE`.
`N/A` là khai báo của người viết, chưa phải ngoại lệ được BO chấp thuận.
Không chạy công thức Excel. Công thức còn trong nguồn không được coi là giá trị đã xác minh.
Ô gộp chỉ kế thừa trong đúng vùng gộp và trỏ về ô chứa giá trị.

## Các bảng hỗ trợ

### Checklist

Tiêu đề bắt buộc để nhận diện: Node, Lệnh, Kết quả mong muốn, Kết quả.
Thứ tự cột có thể thay đổi. Ba trường đầu phải có giá trị cụ thể để kế hoạch đầy đủ.
Kết quả thực tế được phép trống trước khi thực hiện; trạng thái `NOT_RUN`.
Ví dụ gốc: hai dòng, lệnh ở C2/C3, kết quả mong muốn D2/D3, kết quả E2/E3.

### Formtest

| Cột mẫu | Trường chuẩn hóa | Quy tắc |
|---|---|---|
| A | sequence | Giữ số thứ tự nguồn |
| B | system | Hệ thống |
| C | case | Chức năng cần test; bắt buộc có nội dung |
| D | purpose | Mục đích |
| E | method | Cách kiểm tra; bắt buộc có nội dung |
| F | conditions | Điều kiện đảm bảo |
| G | repeat_count | Số nguyên dương nếu có giá trị |
| H | interval_minutes | Số không âm nếu có giá trị |
| I | expected | Kết quả mong muốn; bắt buộc có nội dung |
| J | actual | Kết quả thực tế; có thể chưa điền |
| K | assessment | Đánh giá nguồn, không tự suy diễn PASS |
| L | test_info | Thời điểm nguồn, không tự thêm thời gian |
| M | note | Ghi chú tùy chọn |

Nhận diện v1 yêu cầu đủ 13 tiêu đề; ánh xạ theo tên, không theo vị trí cố định.
Mẫu gốc có bốn testcase tại dòng 8–11. Các câu “Người test điền…” là placeholder.
Kết quả có nội dung mang trạng thái `UNVERIFIED`, không tự thành PASS.
Biểu mẫu dùng chung sau tác động/rollback không chứng minh lần test thuộc pha nào:
`test_phase=UNKNOWN` cho đến khi có bằng chứng rõ ràng.

Legacy Formtest được nhận diện bằng Case test/Test case, Cách test,
Kết quả mong muốn; các cột bổ sung được giữ theo tiêu đề nhận diện được.
Sheet không nhận diện được tạo cảnh báo và làm kết quả trích xuất thành PARTIAL.

### GUIDE

Bảng tham số: Tham số, Description, Giá trị, Thiết bị, Cơ sở đầu vào, Note.
Tham số/giá trị/thiết bị/sở cứ phải có giá trị cụ thể; Description/Note được giữ.
Nguồn dùng `Table n!RrCc`. Không tách rời giá trị với thiết bị/sở cứ cùng dòng.
Mẫu gốc có một dòng placeholder và hai dòng ví dụ, không phải ba tham số đã hoàn thiện.

Bảng hướng dẫn giữ sáu trường: Các bước thực hiện, Dịch vụ ảnh hưởng, KPI kiểm tra,
Test case, Nhân sự cross-check tại đơn vị, LĐP phê duyệt. Nhiều giá trị khác nhau
được đánh dấu cần xác minh, không tự chọn một giá trị. GUIDE cũ có bảng hướng dẫn
nhưng chưa có bảng tham số vẫn đọc được, đồng thời báo giới hạn.
Tên người phê duyệt không phải bằng chứng hồ sơ đã được phê duyệt.

### MOP và phạm vi 11 sheet

| Sheet | Cách xử lý |
|---|---|
| MOP | Mục lục: giữ ô nguồn, không biến thành bước lệnh |
| MOP info | Mã/tên/người viết/mục đích theo bảng; giữ ô nguồn |
| Affected Nodes | Node khai báo, IP và nguồn; giữ riêng với node xuất hiện trong bước |
| Tools | Bảng công cụ theo tiêu đề và ô nguồn |
| Change Executors | Bảng nhân sự, vai trò; báo thiếu các trường bắt buộc nhận diện được |
| Materials & Devices | Bảng vật tư/thiết bị, giữ N/A dưới dạng khai báo |
| Expediency | Bảng phương tiện hỗ trợ |
| Check Before Change | Bước kiểm tra trước, node/lệnh/expected/nguồn |
| Execute | Bước chính và rollback; ghép cùng dòng, node, task |
| Check After Change | Bước kiểm tra sau |
| IP KPI checking | Bảng KPI, ngưỡng nguồn; không tự tạo baseline hay kết quả đạt |

Các sheet bổ trợ có `records` theo tiêu đề và `rows.cells` bảo toàn nội dung;
không coi dữ liệu raw là đã được thẩm định nghiệp vụ. Node mẫu “Node mạng 1/2”
không được đưa vào inventory thật. Lệnh mẫu và tham số chưa thay thế được giữ
để BO nhìn thấy nhưng có cảnh báo; không gửi lệnh placeholder sang bước chú giải LLM.

## Tích hợp, đối soát và giới hạn

`manual_contract.py` chịu trách nhiệm schema/Office; `manual_package.py` điều phối
trích xuất và đối soát; `bo_parser.py` giữ engine phân loại bước MOP.
Intake và BO gọi cùng đường trích xuất. Payload intake giữ dữ liệu chi tiết trong
`metadata.documents`, đối soát trong `metadata.cross_checks`, dùng các trường mở sẵn có.
Không tạo endpoint hoặc enum mới. BO Checklist được trình bày qua bảng kiểm thử
hiện có, giữ `purpose=CHECKLIST` để phân biệt với Formtest.

Đối soát hiện có: node khai báo/bước lệnh/thiết bị GUIDE/Checklist; tham số chưa điền;
rollback cùng bước; liên kết testcase GUIDE–Formtest bằng nhãn chính xác.
Không khớp tên/IP hoặc mô tả tự do chỉ là yêu cầu BO xác minh, không tự kết luận sai.
PC kiểm tra có thể nằm ngoài danh sách node tác động. Rollback có thể có phương án
chung/ngoại lệ; không có lệnh cùng dòng chỉ tạo cảnh báo cần xác minh.
Chưa phân giải alias bằng Master Graph, không tự đánh giá tương đương thiết kế,
không sửa chính sách CAB, không tự đưa hồ sơ vào hàng đợi phê duyệt.

## Kiểm chứng

- `tests/test_manual_contract.py`: đáp án cụ thể từ mẫu gốc; file lỗi/rỗng;
  cột thiếu/trùng/đổi vị trí; ô gộp; công thức; mẫu cũ; trạng thái placeholder;
  parity intake/BO; hồ sơ giả lập đã điền; đối soát sai lệch có nguồn.
- `tests/test_cr_package_intake.py`: fixture MOP có cấu trúc hợp lệ; API và lưu package.
- `tests/test_standard_templates.py`: kiểm tra tồn tại/nhận diện ban đầu.
- Bộ test không gọi LLM ngoài trong kiểm thử hợp đồng; Neo4j/BO acceptance không thuộc
  phạm vi chứng minh của các test parser.

Kết quả kiểm chứng ngày 2026-09-30:

- Toàn suite Python: **230 passed, 1 skipped**, 2 cảnh báo deprecation từ dependency.
- Test JavaScript hiện có: **2 passed**; các file JS sửa đổi qua kiểm tra cú pháp.
- Trình duyệt localhost với DB/fixture cô lập trong `/tmp`: intake trích đủ bốn file,
  Checklist 2 dòng, Formtest 4 dòng, GUIDE 3 dòng tham số (gồm 1 placeholder).
  Màn hình BO hiển thị nguồn/giá trị tham số, số lần test và trạng thái chưa ghi nhận;
  không có lỗi JavaScript trong các luồng kiểm tra này. Đã xem ảnh render.
- API chính được kiểm tra qua suite; kiểm tra trình duyệt dùng hồ sơ mẫu có dữ liệu ví dụ,
  không phải hồ sơ CR production hay nghiệm thu của BO. LLM/Neo4j tắt trong browser QA.
