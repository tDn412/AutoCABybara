# AutoCAB: tiến độ và nhật ký đánh giá

Trên `/cab/`, chọn CR và bấm **AutoCAB** dưới thông tin chung. Thanh có 7 bước: hồ sơ, quy định, tuân thủ, MOP, ảnh hưởng, phối hợp, tổng hợp. Nhật ký cập nhật khoảng mỗi giây; tải lại trang hoặc chuyển CR không hủy tác vụ backend. **Hoàn tất** là trạng thái xử lý, không phải phê duyệt CAB. Các ô vẫn có thể trả **Chưa đủ dữ liệu**, **Một phần** hoặc **Có vi phạm**.

## Kết quả và nguồn

- Hồ sơ: tái sử dụng parse trên snapshot và các correction của BO.
- Quy định: truy xuất từ `QUY_DINH_CAB_1703_VTNET.md` bằng tìm kiếm từ khóa có trọng số; giữ văn bản gốc, dòng nguồn và SHA-256. Phạm vi áp dụng ngoài kiểm soát chung là ứng viên cần BO xác nhận. Chưa bao phủ toàn bộ quy chuẩn nội bộ.
- Tuân thủ: dùng các trường đã xác nhận và có bằng chứng; giữ nguyên `NOT_EVALUABLE` khi thiếu dữ liệu.
- MOP: lint và LLM chú giải có nguồn. Giới hạn hiện tại là 240 bước LLM/lần chạy, nhóm 16 bước; số bước còn lại được ghi rõ.
- Ảnh hưởng: topology/inventory offline được nhập ở tab **Node mạng tác động**, cùng loại tác động đã xác nhận. Không suy ra trạng thái mạng thực tế từ dữ liệu mô phỏng.
- Phối hợp: nhập lịch có nguồn bằng mục **Bổ sung lịch CR có nguồn**. Chỉ đối chiếu thời gian chồng lấn, thiết bị và dịch vụ khai báo. Chưa suy ra xung đột phụ thuộc toàn mạng.
- Tổng hợp: ưu tiên bằng chứng nghiêm trọng, thống kê số phát hiện theo mức độ, gom dữ liệu còn thiếu và nhận xét LLM với nguồn/đoạn trích đã kiểm tra. Nhận xét AI vẫn cần BO rà soát.

## File lịch offline

Ví dụ dưới đây là dữ liệu minh họa. Thay mã CR, thời gian, thiết bị, nguồn và bằng chứng bằng dữ liệu thực tế. Thời gian phải có múi giờ. Mỗi CR xuất hiện một lần.

```json
{
  "source": "Bản xuất lịch CAB do QLTĐ cung cấp",
  "version": "2026-09-30-v1",
  "scope": "Khu vực HN, đêm 30/09",
  "coverage_complete": false,
  "records": [
    {
      "cr_id": "CR_NORMAL_IP_20025404408",
      "start_at": "2026-09-30T23:00:00+07:00",
      "end_at": "2026-10-01T01:00:00+07:00",
      "targets": ["DEVICE-ID-01"],
      "services": ["SERVICE-ID-01"],
      "evidence_refs": ["lich-cab-20260930.xlsx:Sheet1!A2:H2"]
    }
  ]
}
```

`coverage_complete=true` chỉ khi nguồn cung cấp đã xác nhận bao phủ đầy đủ phạm vi khai báo. Các CR phải dùng cùng cách định danh thiết bị/dịch vụ; không tự gộp tên gần giống. Không có xung đột trong snapshot không chứng minh không có xung đột trên toàn mạng.

## Theo dõi và khôi phục

Bảng log có lọc INFO/WARN/ERROR, trang 100 dòng, chi tiết sự kiện và tải toàn bộ log. Log có số thứ tự để tải tiếp mà không lặp; tự cuộn khi đang ở cuối bảng và giữ vị trí khi đọc log cũ. Chọn **Lần chạy** để xem lịch sử; **Đánh giá lại** tạo job/kết quả riêng. Bấm trùng khi cùng đầu vào đang chạy trả lại tác vụ đang hoạt động.

Job, tiến độ, log và checkpoint được lưu trong SQLite. Worker gia hạn lease mỗi 5 giây (lease 30 giây); worker mất quyền không được ghi kết quả. Sau restart, job có lease hết hạn được nhận lại. Các nhóm LLM đã nhận phản hồi thành công được khôi phục từ checkpoint; phần chưa hoàn tất chạy tiếp. Kết quả gắn phiên bản hồ sơ, review, tài liệu quy định, mã đánh giá, cấu hình model và dữ liệu offline.

429/500/502/503/504 và lỗi kết nối được thử tối đa 3 lần/yêu cầu, chờ 5 rồi 10 giây. 401/403 không thử lại yêu cầu đó. Mất kết nối theo dõi chỉ làm trình duyệt nối lại, không tạo job mới. Khi đầu vào thay đổi, kết quả cũ được đánh dấu cần đánh giá lại.

Log chỉ lưu sự kiện phục vụ người rà soát, không lưu header xác thực hoặc toàn bộ prompt/phản hồi provider. API log kiểm tra CR sở hữu job; nội dung log được escape trước khi hiển thị.

## Chạy và kiểm tra

Dùng runtime/virtualenv của `cloud-impact-lab` và quy trình khởi động hiện có. Cấu hình LLM tiếp tục dùng `LLM_BASE_URL`, `LLM_MODEL_NAME`, `LLM_API_KEY`; không đưa `.env` vào Git. Không cần thêm production dependency.

Để chạy QA độc lập, có thể đặt `AUTOCAB_CAB_DATA_DIR`, `AUTOCAB_CR_DB`, `AUTOCAB_ADVISOR_DB`, `AUTOCAB_ARTIFACT_DIR` vào thư mục tạm và `AUTOCAB_GRAPH_ENABLED=false`. Không dùng DB nghiệp vụ để tạo dữ liệu kiểm thử.

Kiểm tra tập trung:

```bash
.venv/bin/python -m pytest -q tests/test_autocab_progress_api.py tests/test_advisor_progress.py tests/test_advisor_pipeline.py tests/test_advisor_service.py tests/test_advisor_cab_adapter.py tests/test_advisor_topology.py
node --test tests/frontend_autocab_progress.test.cjs
```

Nghiệm thu trình duyệt gồm: tiến độ/log trực tiếp, lỗi provider, tải lại trang, lọc và tải log, lịch sử chạy lại, chuyển CR, giữ vị trí khi đọc log, nhập lịch có nguồn và bố cục màn hình nhỏ. Các test provider giả lập không chứng minh kết nối LLM thực tế hoặc tích hợp GNOC/VIPA/IPMS.

## Hoàn thiện đánh giá sau lần chạy CR Moving gateway IDC

- **Phát hiện → Dữ liệu cần xác nhận trước AutoCAB:** chọn riêng các giá trị đã đối chiếu từ hồ sơ, ghi người rà soát và nguồn. Mảng IP suy từ họ mã CR chỉ là ứng viên; BO phải xác nhận. Có thể tải mẫu trường CAB và nhập các trường bổ sung dạng `{ "time_window": { "value": {...}, "evidence_refs": ["nguồn có mục/ô cụ thể"] } }`. Mỗi trường lưu một revision; nếu một trường lỗi, các trường trước đó đã lưu vẫn có lịch sử, cần tải lại trước khi tiếp tục.
- Không tự đặt ngày giờ, mức rủi ro, cặp HA hay thời gian rollback. Checklist OCS không được yêu cầu cho mảng đã xác nhận khác CNTT nếu chưa khai báo checklist OCS.
- LLM xử lý toàn bộ MOP theo nhóm 16 bước, không còn cắt ở 240. Bản tổng hợp có độ phủ từng pha; thiếu/không hợp lệ trong phản hồi vẫn ghi PARTIAL. Các checkpoint của nhóm giúp phục hồi cùng job; đánh giá lại tạo job mới.
- Lệnh chuyển ngữ cảnh được phân biệt với lệnh lưu/ghi cấu hình. `end` sau `set/edit/...` vẫn là HIGH vì có thể áp dụng cấu hình FortiOS. Chỉnh mức cảnh báo không thay đổi allowlist, không cho chạy lệnh thật. Các cảnh báo trùng nội dung được gom, giữ danh sách dẫn chứng và bước nguồn.
- Tải mẫu topology/lịch theo CR tại phần dữ liệu xác nhận. Mẫu chưa có nguồn, thời gian hoặc quan hệ: phải bổ sung nguồn thật trước khi nhập. Topology có `scope` và `coverage_complete`; chỉ khai báo hoàn chỉnh khi nguồn thật bao phủ phạm vi. Node từ MOP trong mẫu có `confirmed=false`.
- Nhập topology và xác nhận loại tác động tại **Node mạng tác động**; nhập lịch ở dưới thanh AutoCAB. Quan hệ topology chỉ chấp nhận `DEPENDS_ON`, node/quan hệ xác nhận cần dẫn chứng. Lịch cần thời gian có múi giờ, CR đang đánh giá, phạm vi và phiên bản. Chồng chéo còn đối chiếu các phụ thuộc chung có dẫn chứng khi có topology; kết quả là nguy cơ cần BO kiểm tra.
- Bản tổng hợp tách cảnh báo khỏi ghi chú/chú giải, gom theo nội dung và ưu tiên các nhóm rủi ro khác nhau cùng các bước chưa đủ đầu vào. Hồ sơ thiếu topology/lịch thật vẫn NOT_EVALUABLE, không biến thiếu dữ liệu thành kết luận an toàn.

## CR chờ worker và log GET lặp

Pool mặc định có 3 worker (`AUTOCAB_WORKER_CONCURRENCY`, giới hạn 1–4), mỗi worker xử lý một CR. Một MOP lớn không chiếm toàn bộ pool. Tác vụ chờ hiển thị số CR đang xử lý và số tác vụ xếp trước; không đồng nghĩa lỗi API. Khi restart, lease hết hạn cho phép nhận lại job và các nhóm LLM đã checkpoint được tái sử dụng.

GET trạng thái/sự kiện thành công là polling, không phải log thực thi. Server bỏ các dòng access log polling 200 và hạ structured log tương ứng xuống DEBUG; lỗi và yêu cầu thay đổi vẫn được ghi. UI hỏi trạng thái mỗi 2 giây khi chạy, 3 giây khi chờ, 5 giây khi tab ẩn. Log đánh giá từng bước nằm trong bảng UI và `advisory_events` của `data/advisor.db`.
