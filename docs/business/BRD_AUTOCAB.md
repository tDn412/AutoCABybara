# BRD AutoCAB hỗ trợ thẩm định thay đổi mạng

**Phiên bản:** 0.1 — Dự thảo để xác nhận nghiệp vụ  
**Ngày:** 09/10/2026  
**Đơn vị sử dụng dự kiến:** BO IP và các bên tham gia thẩm định CAB  
**Phạm vi:** Từ demo hiện tại đến thử nghiệm trên dữ liệu thực tế và triển khai có kiểm soát.

AutoCAB hỗ trợ kỹ sư kiểm tra hồ sơ Change Request (CR), tìm căn cứ quy định CAB, phân tích kịch bản tác động và đối soát kết quả kiểm tra. Kết quả phải có nguồn để kỹ sư kiểm chứng và ghi nhận quyết định. Giai đoạn đầu ưu tiên hồ sơ CR mảng IP, triển khai thử theo phạm vi được thống nhất với BO IP; mở rộng phân tích ảnh hưởng mạng khi có dữ liệu đáng tin cậy.

BRD xác định nhu cầu, phạm vi và tiêu chí chấp nhận. Thiết kế API, cơ sở dữ liệu, mô hình LLM và cấu hình hạ tầng được quyết định trong tài liệu giải pháp. Các yêu cầu dưới đây là đề xuất cần xác nhận, không phải thông báo tất cả đã được triển khai hoặc nghiệm thu.

## 1 Bối cảnh và vấn đề cần giải quyết

Hồ sơ CR có nhiều tệp như MOP, GUIDE, Checklist và Formtest. Kỹ sư phải đối chiếu thông tin giữa các tệp, kiểm tra điều kiện an toàn, tra quy định và làm rõ dữ liệu thiếu. Các mẫu khác nhau, tên node chưa đồng nhất, kết quả kiểm tra chưa đầy đủ và thay đổi phiên bản hồ sơ làm tăng công sức đối soát.

Các khó khăn cần xác nhận qua quan sát nghiệp vụ:

- Hồ sơ thiếu hoặc mâu thuẫn khó nhận biết nhanh; đủ tệp chưa đồng nghĩa đủ điều kiện CAB.
- Căn cứ quy định và phạm vi áp dụng cần tra cứu theo từng CR.
- Nhận xét không gắn nguồn khó kiểm chứng; kết quả của phiên bản cũ có thể bị dùng nhầm.
- Đánh giá ảnh hưởng và xung đột cần dữ liệu thiết bị, quan hệ dịch vụ, dự phòng và lịch CR.
- Chưa có baseline thống nhất về thời gian thẩm định và chất lượng để đánh giá lợi ích của công cụ.

## 2 Mục tiêu nghiệp vụ

| Mã | Mục tiêu | Cách chứng minh giá trị |
|---|---|---|
| BR-01 | Giảm công sức rà soát và bổ sung hồ sơ | So sánh thời gian thao tác và số vòng bổ sung trên các CR tương đương |
| BR-02 | Thẩm định nhất quán theo quy định được xác nhận | Đối soát kết quả với bộ trường hợp do BO IP gán nhãn |
| BR-03 | Cho phép kiểm chứng và truy vết từng nhận xét | Kiểm tra liên kết nguồn, phiên bản hồ sơ và lịch sử review |
| BR-04 | Hỗ trợ phát hiện vấn đề trong MOP và kết quả kiểm tra | Đo lỗi bỏ sót, cảnh báo sai, false PASS và tỷ lệ chưa đủ căn cứ |
| BR-05 | Đưa demo sang thử nghiệm thực tế có kiểm soát | Nghiệm thu luồng đầu cuối, phân quyền, vận hành và khôi phục |
| BR-06 | Hỗ trợ đánh giá ảnh hưởng và xung đột khi đủ dữ liệu | Đối soát node, đường phụ thuộc và CR xung đột với chủ dữ liệu |

Chưa chốt mục tiêu phần trăm giảm thời gian, độ chính xác, SLA hoặc ROI. Những ngưỡng này phải được thống nhất sau baseline và trước nghiệm thu.

## 3 Các bên liên quan và trách nhiệm đề xuất

| Vai trò | Nhu cầu và trách nhiệm | Thẩm quyền cần chốt |
|---|---|---|
| Chủ dự án hoặc lãnh đạo bảo trợ | Chốt phạm vi, nguồn lực và điều kiện triển khai | Phê duyệt BRD và quyết định mở rộng |
| Đầu mối BO IP | Giải thích quy trình, duyệt form MOP, rubric và các ca mẫu | Xác nhận yêu cầu nghiệp vụ và UAT |
| Người lập CR | Nộp đúng hồ sơ, giải trình và bổ sung thông tin | Quyền tạo hoặc cập nhật trong phạm vi được cấp |
| Kỹ sư thẩm định | Kiểm tra căn cứ, xử lý cảnh báo và phản hồi RAG/LLM | Quyền ghi nhận review; phạm vi quyết định theo quy định |
| CAB và người có thẩm quyền | Xem kết quả thẩm định và ra quyết định chính thức | Chốt nơi lưu và giá trị của quyết định |
| Chủ quy định CAB | Cung cấp văn bản đủ, xác nhận hiệu lực và phạm vi | Duyệt danh mục quy tắc và thay đổi phiên bản |
| Chủ dữ liệu và các đội vận hành | Cung cấp dữ liệu, giải thích cấu trúc và cập nhật | Duyệt quyền đọc, độ mới và chất lượng |
| Nhóm phát triển | Hiện thực yêu cầu, kiểm thử, xử lý lỗi | Không tự sửa nghĩa quy định nghiệp vụ |
| Đội hạ tầng và an toàn thông tin | Cấp môi trường, kiểm soát dữ liệu, vận hành | Chốt phương án LLM, quyền truy cập, sao lưu và phục hồi |

Nội dung họp 08/10 đề nghị Hùng đánh giá nhân sự, HuyCD cung cấp quy định CAB, TuND29 demo tính khả thi; cần cử đầu mối và làm rõ việc họp với TT NTCN. Đây là đề nghị phối hợp, chưa xác nhận việc giao trách nhiệm đã hoàn tất. Đầu mối và người phê duyệt từng yêu cầu sẽ được bổ sung khi BO IP xác nhận.

## 4 Hiện trạng và phạm vi triển khai

### 4.1 Hiện trạng có bằng chứng trong workspace

Có luồng đọc hồ sơ và lưu nguồn trích xuất; CAB Studio hiển thị hồ sơ và kết quả hỗ trợ review. Có đánh giá CAB theo nhóm dữ liệu xác nhận, RAG tìm căn cứ quy định và LLM chú giải MOP. Bộ đánh giá checklist theo ngữ cảnh có kết quả PASS, FAIL hoặc INCONCLUSIVE, lưu lịch sử và review tách biệt.

Đây là nền local/demo. Tài liệu đánh giá checklist ghi nhận chưa có bộ đầu ra thực tế đủ để chứng minh độ chính xác trên CR thật. Việc có module phân tích ảnh hưởng hoặc adapter dữ liệu không chứng minh đã kết nối và nghiệm thu hệ thống nguồn trong production. Các kế hoạch tích hợp cũ được dùng làm đầu vào phạm vi, không dùng làm trạng thái hoàn thành.

### 4.2 Phân kỳ đề xuất

| Giai đoạn | Phạm vi | Điều kiện kết thúc |
|---|---|---|
| P1 — Chuẩn hóa và pilot thẩm định | Hồ sơ CR, quy định, RAG, MOP/Checklist, review và truy vết | BO IP xác nhận form, rubric và UAT; vận hành pilot được kiểm tra |
| P2 — Dữ liệu và ảnh hưởng mạng | Kết nối đọc các nguồn được duyệt, ánh xạ node, quan hệ dịch vụ, dự phòng, xung đột CR | Chủ dữ liệu đối soát, chốt độ mới và nghiệm thu ca ảnh hưởng |
| P3 — Mở rộng vận hành | Mở rộng loại CR, người dùng, nguồn dữ liệu và báo cáo | Giá trị thực tế và năng lực vận hành được đo và phê duyệt |

Các nguồn P2 có thể đưa một phần vào P1 nếu cần cho nhóm CR pilot; không yêu cầu tích hợp toàn bộ mới bắt đầu kiểm tra hồ sơ.

### 4.3 Ngoài phạm vi bản đầu

Tự động phê duyệt CR chính thức; tự động chạy lệnh thay đổi cấu hình; tự động rollback thiết bị; thay thế toàn bộ GNOC/CM; bao phủ mọi mảng CAB; cam kết độ chính xác hoặc hiệu năng chưa đo. Thu thập đầu ra qua SSH cần một phạm vi riêng được duyệt; hệ thống đánh giá nhận chứng cứ không đồng nghĩa đã có quyền thực thi lệnh.

## 5 Quy trình nghiệp vụ

### 5.1 Luồng hiện tại cần BO IP xác nhận

Người lập CR chuẩn bị hồ sơ → kỹ sư kiểm tra tệp và nội dung → tra quy định, làm rõ ảnh hưởng và yêu cầu bổ sung → thẩm định và trình theo thẩm quyền → ghi nhận quyết định → theo dõi kết quả tác động theo quy trình hiện hành. Nơi lưu chính thức, bước chuyển giao và các hạn chót phải được xác nhận trước khi cấu hình workflow.

### 5.2 Luồng mục tiêu

```mermaid
flowchart TD
 A["Tiếp nhận CR và hồ sơ"] --> B["Tạo phiên bản và kiểm tra dữ liệu"]
 B --> C["Kiểm tra quy tắc và tìm căn cứ CAB"]
 C --> D["Phân tích MOP và đối soát chứng cứ checklist"]
 D --> E["Kỹ sư xem nguồn và ghi nhận review"]
 E --> F{"Cần bổ sung?"}
 F -->|Có| G["Bổ sung hồ sơ hoặc chứng cứ"]
 G --> B
 F -->|Không| H["Trình người có thẩm quyền theo quy trình"]
 H --> I["Lưu kết quả thẩm định cùng phiên bản"]
 J["Dữ liệu mạng được duyệt ở P2"] --> C
```

Khi tệp hoặc dữ liệu nguồn thay đổi, tạo phiên bản mới và đánh dấu kết quả cũ. Phần đọc được vẫn hiển thị khi một tệp lỗi. Khi LLM hoặc nguồn tích hợp không sẵn sàng, kỹ sư tiếp tục xem hồ sơ và review thủ công với trạng thái thiếu đánh giá rõ ràng.

## 6 Yêu cầu chức năng và truy vết

Ưu tiên Must là bắt buộc cho phạm vi giai đoạn tương ứng; Should là hữu ích nhưng có thể lùi. Tiêu chí bên dưới là yêu cầu nghiệm thu, không phải kết quả kiểm thử đã đạt.

| Mã | Yêu cầu | Giai đoạn và ưu tiên | Mục tiêu | Tiêu chí chấp nhận |
|---|---|---|---|---|
| FR-01 | Tiếp nhận và phân loại bộ hồ sơ CR | P1 Must | BR-01,03 | Nhận bộ mẫu được BO IP duyệt; tệp lỗi hoặc không hỗ trợ có lý do, không làm mất phần đọc được |
| FR-02 | Trích xuất thông tin CR, node, bước, lệnh, kết quả mong muốn và rollback theo nguồn | P1 Must | BR-01,03 | Mỗi trường có nguồn; giữ nguyên lệnh; dữ liệu thiếu/mâu thuẫn hiển thị riêng; đối soát đúng bộ ca chuẩn |
| FR-03 | Quản lý phiên bản hồ sơ và kết quả thẩm định | P1 Must | BR-03 | Hồ sơ thay đổi tạo revision mới; kết quả cũ được nhận diện và không ghi nhầm vào bản mới |
| FR-04 | Quản lý danh mục quy định CAB có hiệu lực và phạm vi áp dụng | P1 Must | BR-02 | Mỗi quy tắc có văn bản, phiên bản, chủ xác nhận, điều kiện áp dụng và dữ liệu cần dùng |
| FR-05 | Đánh giá quy tắc bằng thông tin có căn cứ | P1 Must | BR-02 | Thiếu đầu vào trả chưa đánh giá được; không mặc định an toàn; kết quả có quy tắc, chứng cứ và lý do |
| FR-06 | RAG hỗ trợ tìm căn cứ theo CR | P1 Must | BR-02,03 | Có trích dẫn đến đoạn nguồn và phiên bản; không tìm thấy hoặc nguồn chưa đủ được thể hiện; kỹ sư đánh giá đúng phạm vi |
| FR-07 | LLM hỗ trợ rà soát MOP | P1 Must | BR-04 | Nhận xét gắn đúng bước/node và chứng cứ; tách khỏi dữ liệu nguồn; không tự sửa MOP hay quyết định CAB |
| FR-08 | Đối soát checklist theo ngữ cảnh và đầu ra thực tế | P1 Must | BR-04 | PASS/FAIL/INCONCLUSIVE có trích dẫn; thiếu capture, sai node/lệnh, đầu ra bị cắt hoặc lỗi mô hình không thành PASS |
| FR-09 | Kỹ sư xác nhận, bác bỏ và bổ sung nhận xét | P1 Must | BR-02,03 | Review lưu người, thời điểm, lý do và revision; giữ nguyên đánh giá máy; thao tác đồng thời không mất review |
| FR-10 | Hiển thị hồ sơ, nguồn, vấn đề và trạng thái xử lý trên bàn thẩm định | P1 Must | BR-01,03 | Người dùng đi từ nhận xét đến đúng nguồn; thấy partial/stale/unavailable; không hiển thị kết quả của CR khác |
| FR-11 | Xuất kết quả theo phiên bản đã review | P1 Should | BR-03 | Báo cáo khớp snapshot, phân biệt nguồn/rule/LLM/người; thay đổi sau review không lẫn vào bản đã xuất |
| FR-12 | Nhập dữ liệu mạng từ nguồn được phê duyệt | P2 Must | BR-06 | Có nguồn, thời điểm, phạm vi và trạng thái cập nhật; không dùng mock làm dữ liệu thật |
| FR-13 | Ánh xạ thiết bị và phân tích ảnh hưởng | P2 Must | BR-06 | Trùng định danh trả ambiguous; thiếu topology/dự phòng trả unknown; kết quả có đường phụ thuộc và bằng chứng |
| FR-14 | Phát hiện xung đột CR theo lịch và tài nguyên | P2 Must | BR-06 | Xét đúng cửa sổ và trạng thái CR; có cặp CR và lý do; không suy lịch đang hoạt động từ dữ liệu demo |
| FR-15 | Báo cáo chất lượng và vận hành | P1 Must | BR-05 | Đo theo CR và phiên bản; hiển thị coverage, lỗi, thời gian, trạng thái; truy được ca cần cải tiến |

## 7 Quy tắc nghiệp vụ bắt buộc

- **RULE-01:** Quyết định chính thức do người có thẩm quyền thực hiện theo quy trình được xác nhận. Nhãn máy không tự chuyển thành phê duyệt nghiệp vụ.
- **RULE-02:** Thiếu dữ liệu khác với không có vi phạm; không tự điền false, 0 hoặc giá trị an toàn để đủ đầu vào.
- **RULE-03:** Đủ bốn tệp không đồng nghĩa đủ điều kiện thẩm định. Mẫu và trường bắt buộc theo loại CR phải do BO IP chốt.
- **RULE-04:** Quy định chỉ áp dụng khi đúng phạm vi và phiên bản; không áp checklist của mảng khác vô điều kiện.
- **RULE-05:** Nhận xét LLM có trích dẫn vẫn cần kỹ sư kiểm tra tính đúng của kết luận.
- **RULE-06:** Phân biệt verdict checklist với lỗi xử lý mô hình. FAILED/UNAVAILABLE không phải FAIL nghiệp vụ.
- **RULE-07:** Chứng cứ phải khớp CR, node, bước, lệnh, phiên bản và thời điểm quan sát; sai hoặc thiếu ngữ cảnh phải được nêu rõ.
- **RULE-08:** Chỉ trạng thái CR được xác nhận là đang có hiệu lực mới tham gia kiểm tra xung đột.
- **RULE-09:** Mọi chỉnh sửa hoặc review giữ lịch sử; không sửa ngầm tệp gốc hoặc ghi đè đánh giá trước.

Các ngưỡng thời gian, tỷ lệ tác động, cấp rủi ro và phân quyền phê duyệt phải nằm trong danh mục quy tắc được chủ quy định xác nhận. Không lấy thông số demo làm mặc định production.

## 8 Dữ liệu và tích hợp

| Nhóm dữ liệu | Mục đích | Điều kiện tiếp nhận |
|---|---|---|
| CR, MOP, GUIDE, Checklist, Formtest | Nội dung tác động, điều kiện, test và rollback | Form chuẩn, bộ ca đại diện, định danh và revision |
| Quy định CAB và phụ lục | Căn cứ thẩm định | Bộ đầy đủ, bản hiệu lực, chủ sở hữu và phạm vi |
| DCIM/NIMS | Thiết bị và quan hệ hạ tầng dự kiến | Chủ dữ liệu xác nhận trường, định danh và topology thực có |
| IPMS | Thông số vận hành và KPI dự kiến | Xác nhận KPI, đơn vị, thời điểm và ngưỡng theo dịch vụ |
| GNOC | Metadata CR, ticket và lịch dự kiến | Chốt hệ thống nguồn chính thức, trạng thái, quyền đọc và cập nhật |
| VIPA/VMSA | Hồ sơ/kết quả tự động hóa dự kiến | Xác nhận chức năng từng nguồn và payload thực tế |
| TACACS | Ngữ cảnh truy cập hoặc dấu vết thao tác dự kiến | Chốt mục đích, quyền đọc; không coi log là kết quả test đầy đủ |
| CSDL dự phòng và backup | Quan hệ HA, đường dự phòng và chứng cứ phục hồi | Có chủ sở hữu, thời điểm kiểm chứng và liên kết node/dịch vụ |

Đây là danh sách đề nghị từ họp 08/10; vai trò từng hệ thống cần chủ dữ liệu xác nhận. Cho mỗi nguồn phải có người phụ trách, mẫu dữ liệu, cách cấp quyền, chu kỳ cập nhật, độ mới tối đa, xử lý lỗi và quy tắc đối soát. P1 có thể dùng tệp được duyệt; kết nối tự động không được coi là đã có sẵn.

Từ điển tối thiểu: CR ID; nguồn và revision; file/hash; bước/node/lệnh; expected/actual; vị trí trích xuất; capture ID/thời điểm/độ đầy đủ; policy ID/phiên bản/phạm vi; finding ID/loại/nguồn; người review/lý do/thời điểm. Đơn vị, múi giờ, phân loại dữ liệu và thời hạn lưu phải được chốt trong hợp đồng dữ liệu.

## 9 Yêu cầu phi chức năng

| Mã | Yêu cầu | Điều kiện nghiệm thu đề xuất |
|---|---|---|
| NFR-01 | Danh tính và phân quyền theo vai trò/phạm vi CR | Ca truy cập trái quyền bị từ chối; ghi nhận người thực hiện; cơ chế pilot không được giả định đủ cho nhiều người dùng |
| NFR-02 | Kiểm soát dữ liệu nội bộ và sử dụng LLM | Chốt dữ liệu được gửi, nơi xử lý/lưu, thời hạn lưu; khóa và tài khoản không xuất vào báo cáo/log |
| NFR-03 | Toàn vẹn và truy vết | Ca thay đổi revision, ghi đồng thời, retry và restart không mất dữ liệu hoặc gắn sai review |
| NFR-04 | Hoạt động khi thành phần hỗ trợ lỗi | Mất LLM/nguồn dữ liệu vẫn xem được hồ sơ; trạng thái lỗi rõ; có đường review thủ công |
| NFR-05 | Hiệu năng phù hợp tải thực tế | Chốt số người, số CR, kích thước hồ sơ; đo p50/p95 từng bước và thời gian đầu cuối; ngưỡng TBD trước UAT |
| NFR-06 | Sao lưu và phục hồi | Thử restore dữ liệu, hồ sơ và lịch sử review; RPO/RTO do vận hành chốt trước production |
| NFR-07 | Dễ sử dụng | Kỹ sư hoàn thành luồng nạp–xem nguồn–review trên ca UAT; không cần đọc log kỹ thuật để hiểu lỗi |
| NFR-08 | Theo dõi và kiểm soát thay đổi | Có phiên bản phần mềm/model/prompt/policy; đo lỗi và chi phí; có phương án tắt tính năng và quay về review thủ công |

## 10 Đánh giá và nghiệm thu

### 10.1 Bộ ca và phương pháp

BO IP chọn CR đại diện gồm hồ sơ hợp lệ, thiếu/mâu thuẫn thông tin, sai node, rollback thiếu, đầu ra đúng/sai/chưa kết luận được, revision thay đổi và nguồn không sẵn sàng. Nhãn do kỹ sư cung cấp; bất đồng được ghi nhận và có người phân xử. Tách toàn bộ CR hoặc nhóm template giữa phát triển và đánh giá để hạn chế rò rỉ mẫu.

Trước khi dùng kết quả để hỗ trợ vận hành, chạy shadow mode: máy đánh giá song song, kỹ sư vẫn thẩm định theo quy trình. Lưu kết quả máy trước khi đối soát nhãn; ghi rõ phiên bản model/prompt/policy và dữ liệu. Chưa đặt số lượng mẫu tối thiểu khi chưa biết phân bố CR; BO IP cần duyệt đủ các nhóm tình huống trước khi chạy.

### 10.2 Chỉ số cần thu

| Chỉ số | Định nghĩa | Lưu ý |
|---|---|---|
| Thời gian thẩm định | Thời gian thao tác của kỹ sư và thời gian chờ, đo riêng | So sánh trên CR tương đương, cùng phạm vi |
| RAG liên quan | Số đoạn được kỹ sư xác nhận liên quan / số đoạn trả về | Đo thiếu căn cứ riêng khi có bộ căn cứ chuẩn |
| Citation hợp lệ | Số trích dẫn truy đến đúng nguồn / tổng trích dẫn | Không đồng nghĩa kết luận đúng |
| LLM đồng thuận | Kết quả khớp nhãn đã phân xử / ca đã gán nhãn | Báo theo từng loại việc và kèm coverage |
| False PASS | Số ca máy PASS nhưng nhãn FAIL / số ca nhãn FAIL | Chỉ số rủi ro cần xem từng ca; không gộp vào tổng accuracy |
| Decided coverage | Số ca PASS hoặc FAIL / số ca đủ điều kiện đánh giá | Báo INCONCLUSIVE và lỗi xử lý riêng |
| Độ ổn định | Ca đổi verdict qua các lần chạy / ca chạy lặp | Giữ nguyên input và cấu hình |
| Vận hành | Lỗi job, retry, mất dữ liệu, p50/p95 và chi phí xử lý | Phân biệt lỗi nguồn, mô hình và hệ thống |

### 10.3 Gate nghiệm thu

1. **G0 — Chốt nghiệp vụ:** BRD, form chuẩn, policy catalog, rubric, vai trò và danh sách TBD được xử lý cho phạm vi pilot.
2. **G1 — Sẵn sàng dữ liệu:** có dữ liệu được phép dùng và ca gán nhãn; thông tin nguồn/revision đầy đủ.
3. **G2 — UAT chức năng:** các yêu cầu Must P1 được BO IP kiểm tra; ca thiếu dữ liệu không thành kết luận an toàn; không gắn sai CR hoặc revision.
4. **G3 — Sẵn sàng vận hành:** quyền truy cập, môi trường LLM, sao lưu/restore, theo dõi, hỗ trợ và phương án dừng được thử.
5. **G4 — Đánh giá shadow:** báo cáo chỉ số, ca sai và ngưỡng đã thống nhất; lỗi false PASS chưa giải quyết phải được đánh giá rủi ro và có quyết định xử lý.
6. **G5 — Mở rộng:** chủ dự án và BO IP chấp nhận kết quả pilot; yêu cầu P2 chỉ nghiệm thu sau khi dữ liệu ảnh hưởng được chủ nguồn đối soát.

Không lấy số test phần mềm, số bước được chú giải hay ca synthetic làm độ chính xác production. Biên bản UAT phải có requirement ID, ca kiểm thử, kết quả, bằng chứng, người xác nhận và lỗi còn mở.

## 11 Điều kiện chuyển sang production thử nghiệm

Kế hoạch gần nhất là thử một bản trong tuần 12–16/10/2026, phụ thuộc việc thống nhất dữ liệu, nhân sự và phạm vi. Cần có:

- Form MOP BO IP xác nhận, bộ quy định CAB đầy đủ cho nhóm CR chọn thử.
- Đầu mối BO IP, kỹ sư đối soát, chủ dữ liệu và người hỗ trợ vận hành.
- Nhóm CR được duyệt, quyền truy cập và môi trường xử lý dữ liệu phù hợp.
- Kế hoạch shadow, lịch thử, cách đo, phương án dừng và giữ quy trình thẩm định hiện hành.
- Kiểm tra phân quyền, lưu lịch sử, backup/restore và đường review thủ công.

Nếu chưa đủ điều kiện, giữ thử nghiệm trong môi trường được phép và ghi rõ hạng mục còn thiếu. Đầu ra pilot gồm bảng đối soát, báo cáo vận hành và backlog cải tiến; chưa tự chuyển thành rollout rộng.

## 12 Rủi ro và các quyết định còn mở

| Mã | Vấn đề | Cần xác nhận hoặc xử lý | Chủ xác nhận đề xuất |
|---|---|---|---|
| OPEN-01 | Phạm vi CR pilot chưa chốt | Mảng mạng, loại thay đổi, số mẫu, ca loại trừ | BO IP và chủ dự án |
| OPEN-02 | Quy định thiếu hoặc lệch phiên bản | Danh mục văn bản hiệu lực, phụ lục và quy tắc áp dụng | Chủ quy định CAB |
| OPEN-03 | Chưa thống nhất form chuẩn | Phiên bản form đã gửi mail và biến thể phải hỗ trợ | BO IP |
| OPEN-04 | Chưa có đầu ra thật đủ cho đánh giá | Cách thu capture, người gán nhãn và rubric | Kỹ sư và chủ dữ liệu |
| OPEN-05 | Chưa chốt nhân sự/đầu mối | Vai trò, năng lực, mức tham gia; có cần họp TT NTCN | Lãnh đạo và Hùng theo đề nghị họp |
| OPEN-06 | Chưa chốt các nguồn tích hợp | API/tệp, ownership, freshness, ID, quyền đọc | Chủ từng nguồn |
| OPEN-07 | LLM đưa nhận xét sai hoặc dữ liệu không được phép gửi | Phương án triển khai, giới hạn dữ liệu, shadow và review | BO IP và an toàn thông tin |
| OPEN-08 | Dùng kết quả cũ hoặc nhầm CR | Nghiệm thu revision, quyền sở hữu và cập nhật đồng thời | Phát triển và BO IP |
| OPEN-09 | Chưa có tải và baseline | Số người, kích thước hồ sơ, SLA, ngưỡng chất lượng | BO IP và vận hành |
| OPEN-10 | Quyết định chính thức chưa xác định nơi lưu | Hệ thống nguồn chính thức, quyền chuyển trạng thái, đồng bộ | Chủ quy trình CAB/GNOC |
| OPEN-11 | Phạm vi production thử nghiệm chưa rõ | Môi trường, thời gian, dữ liệu, phương án dừng | Chủ dự án và vận hành |
| OPEN-12 | Chưa chốt chính sách vận hành | Lưu trữ, RPO/RTO, hỗ trợ, chi phí LLM và ngân sách | Vận hành và chủ dự án |

Các điểm mở ảnh hưởng gate nào phải được giải quyết trước gate đó. Thay đổi phạm vi sau khi baseline cần nêu lý do, requirement ID, ảnh hưởng dữ liệu/kiểm thử/vận hành và người phê duyệt.

## 13 Nguồn tham chiếu và kiểm soát tài liệu

### Nguồn nghiệp vụ và bằng chứng dự án

- [Quy định CAB 1703 trong kho dự án](../../cloud-impact-lab/docs/standards/QUY_DINH_CAB_1703_VTNET.md): bản chuyển nội dung phục vụ tra cứu; chủ quy định cần đối chiếu văn bản gốc và hiệu lực trước cấu hình.
- Nội dung họp 08/10/2026 do người dùng cung cấp trong trao đổi: chuẩn MOP, quy định, demo tính khả thi, nhân sự và dữ liệu. Chưa có biên bản phê duyệt đính kèm.
- [Quy chuẩn hồ sơ CR](../QUY_CHUAN_HO_SO_CR_MANUAL.md) và [contract manual CR](../../cloud-impact-lab/docs/standards/MANUAL_CR_V1_CONTRACT.md): đầu vào thiết kế cần BO IP xác nhận, không tự coi là form chính thức đã được duyệt.
- [Đánh giá checklist theo ngữ cảnh](../../cloud-impact-lab/docs/standards/CONTEXTUAL_TEST_EVALUATION.md): năng lực local, giới hạn và gate dữ liệu thực tế.
- [Backlog tích hợp BO IP](../../analysis/integration-autocab-into-bo-ip/IMPLEMENTATION_BACKLOG_BO_FIRST.md): yêu cầu snapshot, chứng cứ, review và rollout; ticket lịch sử không chứng minh trạng thái hiện tại.
- Mã hiện có: `app/advisor/cab_adapter.py`, `app/api/test_evaluations.py` trong cloud-impact-lab: xác nhận biên dữ liệu có căn cứ và revision; chưa thay thế UAT.

### Cơ sở tổ chức yêu cầu

Cấu trúc phân biệt yêu cầu nghiệp vụ, bên liên quan, chức năng/phi chức năng và chuyển đổi theo [IIBA Business Analysis Standard](https://www.iiba.org/knowledgehub/the-business-analysis-standard/4-implementing-business-analysis/4-4-understanding-requirements-and-designs/). Tiêu chí nghiệm thu dùng để xác định điều kiện bên liên quan chấp nhận kết quả, theo [IIBA Glossary](https://www.iiba.org/career-resources/a-business-analysis-professionals-foundation-for-success/babok/glossary/). Nội dung và phân kỳ AutoCAB là dự thảo riêng của dự án, không phải yêu cầu do IIBA đặt ra.

### Xác nhận phiên bản 0.1

| Nội dung xác nhận | Vai trò | Trạng thái |
|---|---|---|
| Mục tiêu, phạm vi và nguồn lực | Chủ dự án | Chờ xác nhận |
| Quy trình, form, requirement và UAT | BO IP | Chờ xác nhận |
| Policy catalog và thẩm quyền | Chủ quy định CAB | Chờ xác nhận |
| Hợp đồng dữ liệu | Chủ các hệ thống nguồn | Chờ xác nhận |
| Production pilot và yêu cầu vận hành | Hạ tầng, vận hành và an toàn thông tin | Chờ xác nhận |

### Thuật ngữ

CR: yêu cầu thay đổi. CAB: hội đồng tư vấn thay đổi. MOP: kịch bản thao tác. RAG: truy xuất tri thức để hỗ trợ đánh giá. LLM: mô hình ngôn ngữ lớn. Snapshot/revision: bản dữ liệu và phiên bản nguồn tại thời điểm đánh giá. Capture: chứng cứ đầu ra quan sát được. Shadow mode: máy đánh giá song song, không tự thay quyết định vận hành. UAT: kiểm thử chấp nhận bởi người dùng nghiệp vụ.
