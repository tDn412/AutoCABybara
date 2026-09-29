# CAB Studio — bản thử nghiệm cục bộ

Ứng dụng thử quy trình CAB khi chưa có API GNOC, VIPA, IPMS hoặc KMS. Đọc các MOP Excel thật trong thư mục cha; CR và dữ liệu mạng được giả lập, không gửi lệnh lên thiết bị.

## Đồng bộ hai hồ sơ GNOC từ thư mục

Hai thư mục `CR_NORMAL_IP_20025594869` và `CR_NORMAL_IP_20025640213` được nạp riêng, giữ đúng mã CR thật từ bộ dữ liệu người dùng cung cấp. Danh sách mặc định lọc nguồn **Thư mục CR thực tế**; chọn nguồn **Hồ sơ demo** để xem hai CR-DEMO cũ.

- Đồng bộ lúc khởi động, nút **Đồng bộ thư mục**, hoặc mỗi 60 giây khi tab danh sách đang mở. Đây là đọc dữ liệu cục bộ, chưa có API GNOC.
- Mỗi thư mục có thể chứa nhiều MOP; ứng dụng nhận diện MOP theo ba sheet bắt buộc, giữ từng kịch bản riêng và tạo một bản tổng hợp để tương thích các màn hình cũ. Guide, form test và file đính kèm vẫn gắn theo đúng thư mục CR. Không tự xóa CR/lịch sử khi thư mục bị mất.
- CR MYTEL: 10 node MOP, 2 testcase. CR SMPPGW: 4 node MOP, 3 testcase.
- Tab **Thông tin CR**: metadata, thời gian, nguồn SR, node GNOC đối chiếu node MOP bằng IP, WO, file gốc và lưu ý nguồn.
- Tab **Test dịch vụ**: hệ thống, dịch vụ, điều kiện, case, cách test, expected, actual và vị trí ô Excel. Actual trống là NOT_RUN (chưa ghi nhận), không lấy expected làm kết quả thực tế. Không thực hiện ping/login/SSH hoặc mở URL từ file test.
- Guide của hồ sơ thư mục được gắn đúng theo thư mục, không dùng guide chung ở thư mục gốc.
- Báo cáo Markdown bao gồm thông tin nguồn và testcase.

**Thông tin GNOC trong hai DOCX là ảnh chụp.** Metadata đã được đọc/đối chiếu thủ công và lưu ở `fixtures/gnoc_snapshots.json`, có SHA-256 của tài liệu nguồn. Parser đọc MOP/test/guide tự động; không có OCR tự động cho ảnh GNOC. Tài liệu ảnh mới hoặc hash thay đổi sẽ hiện “Chưa xác minh”, cần ánh xạ được rà soát hoặc thay bằng adapter API GNOC. Không dùng metadata cũ khi hash không khớp.

Hai ảnh CR đều ghi **Đóng**, không đổi thành “Đang CAB”. Không có thông tin người CAB trong ảnh nên để trống. Ảnh WO ở hồ sơ SMPPGW hiển thị mã CR MYTEL, nên không gán WO đó cho SMPPGW. Ảnh node MYTEL báo 11 node nhưng chỉ thấy 10 dòng, giữ rõ giới hạn này. Mỗi thư mục chỉ cung cấp 3 file nghiệp vụ và 1 DOCX chụp giao diện; không coi như đã tải đủ 9 file đính kèm trên GNOC.

Phiên bản hồ sơ thư mục được băm từ toàn bộ file và metadata đã trích xuất. Thay MOP, guide, test hoặc thông tin trích xuất làm kết quả/nhận xét cũ mang phiên bản khác. Bộ test kiểm tra 19 trường hợp, bao gồm API với mã CR chứa dấu gạch dưới, tải tài liệu, đồng bộ lặp, giữ lịch sử và nguồn ảnh thay đổi.

## Chạy trên máy này

Mở PowerShell trong thư mục `cab_mock` và chạy:

```powershell
.\Start-CAB.ps1
```

Mở http://127.0.0.1:8765. Dừng bằng Ctrl+C. Có thể chọn cổng khác với `-Port 8766`.

Launcher ưu tiên Python kèm môi trường Codex đã có openpyxl. Trên máy khác, dùng Python 3.11 trở lên, cài `python -m pip install -r requirements.txt`, rồi chạy `python server.py`.

## Dùng thử

1. Chọn một trong hai CR-DEMO ở thanh bên. Số CR, tên ngắn và ngày tạo là dữ liệu demo; tên MOP, node, lệnh và điều kiện lấy từ file thật.
2. Tab **Phát hiện** hiển thị lỗi quy tắc có vị trí sheet/ô nguồn. Mẫu MYTEL có bất nhất next-hop E78/F83; mẫu VIPA có lệnh lưu cấu hình trong check trước, tham số chưa thay và ngưỡng thiếu ý nghĩa.
3. Tab **Kịch bản MOP** lọc theo node, giai đoạn hoặc chuỗi lệnh. Các node chung trong một ô được tách riêng, rollback giữ theo chuỗi riêng.
4. Chạy tình huống **Bình thường**, **Có bất thường**, **Mất kết nối**. Tab **VIPA & IPMS** hiển thị kết quả/CPU/alarm/backup mô phỏng; bấm từng kết quả để xem output. Tình huống bình thường không có nghĩa hồ sơ đạt CAB.
5. Ghi nhận nhận xét, xem lịch sử, tải báo cáo Markdown bằng **Xuất báo cáo**.
6. **Nhập MOP mới** để tạo hồ sơ riêng từ Excel cùng mẫu (tối đa 8 MB). Tải lại một MOP tạo CR mới, không ghi đè bản đã có.

## Nguồn dữ liệu

| Thành phần | Nguồn và giới hạn |
|---|---|
| Hai CR-DEMO | Mock GNOC, ánh xạ tới hai Excel tại thư mục cha |
| MOP và phát hiện | Parse file thật; không sửa file gốc |
| Guide | Đọc text và bảng trong DOCX thư mục cha; chưa liên kết chính thức với CR, không đọc nội dung trong ảnh |
| Output VIPA | Dữ liệu cố định theo tình huống, chỉ một danh mục lệnh check trước |
| Alarm, CPU, MEM, backup | Hoàn toàn giả lập; timestamp là thời điểm tạo dữ liệu demo. Trong một lần chạy, VIPA và IPMS dùng cùng CPU/MEM mẫu của từng node. |
| LLD/KMS và dự phòng | Chưa có dữ liệu, không đánh giá |
| Nhận xét | SQLite cục bộ, không phải phê duyệt GNOC |

Lệnh WRITE bị BLOCKED; thao tác thủ công và thiết lập phiên cần MANUAL_REVIEW. Lệnh đọc ngoài danh mục hoặc điều kiện chưa hỗ trợ trả UNKNOWN. Mất kết nối trả ERROR cho lệnh được mô phỏng. Không có trường hợp timeout được tính PASS.

Evaluator mẫu hỗ trợ CPU/MEM với ngưỡng % và NOT NULL. Các điều kiện ngôn ngữ tự nhiên, CONTAIN phức tạp, ngưỡng không có metric hoặc tham số chưa thay đều chưa tự kết luận. Không suy luận output từ expected để tự tạo PASS.

## Cấu trúc

```text
cab_mock/
  parser.py          # Đọc MOP, chuẩn hóa và quy tắc kiểm tra tĩnh
  providers.py       # MockVipa, MockIpms; không có client mạng/SSH
  server.py          # API localhost, hồ sơ cục bộ thay GNOC, SQLite, báo cáo
  static/            # HTML/CSS/JavaScript thuần, không dùng CDN
  tests/             # Kiểm thử parser, dữ liệu mẫu, API và lưu trữ
  data/              # Tự sinh: database và file nhập; không đưa lên Git
```

Bản thử nghiệm dùng HTTP server chuẩn của Python + SQLite để chạy mà không cần tải thêm framework. Đây là sự đơn giản hóa cho demo, chưa phải triển khai FastAPI/PostgreSQL/React production đã đề xuất.

Khi kết nối thật: thay phần nạp CR trong server bằng GNOC adapter, thay MockVipa và MockIpms bằng adapter API với cùng schema đầu ra. Đưa nghiệp vụ sang FastAPI, PostgreSQL và worker; bổ sung SSO, phân quyền, audit người dùng, secrets và cơ chế kiểm soát lệnh chính thức trước khi pilot mạng. Danh mục lệnh của demo không phải allowlist được chứng nhận dùng trên mạng thật.

## Lưu trữ và phiên bản

Mỗi lần chạy/nhận xét lưu SHA-256 của MOP và thời điểm. Nếu file mẫu tại thư mục cha thay đổi, kết quả cũ được đánh dấu khác phiên bản. API từ chối chạy hoặc ghi nhận với hash đã cũ; ghi nhận cũng kiểm tra ID lần chạy đang hiển thị. Nhận xét lưu local chưa có xác thực danh tính.

Chỉ lắng nghe `127.0.0.1`, kiểm tra Host/Origin cho yêu cầu ghi, không bật CORS. Chưa có đăng nhập, HA, phân quyền đa người dùng hay kiểm thử tải 100 người đồng thời. Không mở cổng lên LAN/Internet như một hệ thống sản xuất.

## Chạy cùng AutoCAB advisor

AutoCAB advisor là FastAPI entrypoint riêng, không cần Neo4j để chạy parser/lint. Đặt cùng một token trong hai process; không đưa token vào JavaScript hoặc commit vào file:

```bash
cd /home/tu/Documents/AutoCAB/cloud-impact-lab
export AUTOCAB_ADVISOR_TOKEN='thay-bang-token-ngau-nhien'
.venv/bin/uvicorn app.advisor_main:app --host 127.0.0.1 --port 8011
```

Ở terminal khác:

```bash
cd '/home/tu/Documents/AutoCAB/cab-assistant/cab_mock'
export AUTOCAB_ADVISOR_URL='http://127.0.0.1:8011'
export AUTOCAB_ADVISOR_TOKEN='thay-bang-token-ngau-nhien'
/home/tu/Documents/AutoCAB/cloud-impact-lab/.venv/bin/python server.py --port 8765
```

Có thể đặt `CAB_MOCK_DATA_DIR` sang thư mục riêng khi chạy smoke/pilot để không ghi vào database demo hiện tại.

Trong tab **Điểm cần xác minh**, nút **Chạy hỗ trợ CAB** gửi canonical snapshot có revision sang hàng đợi SQLite của advisor rồi theo dõi trạng thái tác vụ. Kết quả AutoCAB được lưu riêng và tự đánh dấu cũ khi hồ sơ nguồn thay đổi. Advisor chạy lint trước; nếu `LLM_*` đã cấu hình thì DeepSeek bổ sung gợi ý có `step_uid`, evidence quote và confidence. Gợi ý LLM không thay phân loại cấu trúc của parser BO. `CAB_RULES: NOT_EVALUABLE` nghĩa là chưa đủ field đã xác nhận; không phải hồ sơ đạt CAB.

## Kiểm thử

```powershell
python -m unittest discover -s tests -v
```

Nếu Python hệ thống thiếu openpyxl, dùng Python được launcher chọn. Bộ test dùng database tạm, không thay đổi dữ liệu demo đang dùng. Bộ mẫu kiểm thử lấy từ hai Excel ở thư mục cha.
