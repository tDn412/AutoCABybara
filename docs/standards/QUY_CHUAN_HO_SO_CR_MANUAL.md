# Quy Chuẩn Hồ Sơ CR Manual & Bộ Mẫu 4 Tệp (AutoCAB)

Tài liệu này quy định cấu trúc thư mục, định dạng tệp và các trường dữ liệu bắt buộc cho toàn bộ hồ sơ Change Request (CR) lập thủ công trong hệ thống điều hành và thẩm định thay đổi AutoCAB.

---

## 1. Mục Tiêu Chuẩn Hóa

- **Tự động hóa 100% bước nạp (Intake) và phân tích (Parser)**: Loại bỏ lỗi nhận diện sai mục đích tệp, sai thứ tự bước tác động hoặc không tìm thấy node mạng đích.
- **Đối soát nhất quán**: Giúp hội đồng CAB đối chiếu chéo giữa kịch bản chi tiết (`MOP.xlsx`), hướng dẫn tham số (`GUIDE.docx`), điều kiện an toàn (`Checklist.xlsx`) và kết quả test (`Formtest.xlsx`).
- **Tương thích ngược**: Bộ parser AutoCAB hỗ trợ cả định dạng gốc theo mẫu và các biến thể tiền tố tên tệp (`Form file ...`).

---

## 2. Cấu Trúc Thư Mục Chuẩn Cho Một Gói CR

Mỗi gói hồ sơ CR được lưu trữ trong một thư mục riêng biệt với quy tắc đặt tên:
`VNM.BO.<DOMAIN>.<LAYER>.<ACTION_DESCRIPTION>`

Ví dụ: `VNM.BO.IPBN.PE2G_PEPSTN.JUN.Shutdown cstm1 interface/`

Bên trong thư mục phải chứa đầy đủ **4 tệp chuẩn**:

```
[Thư mục gói CR]/
├── Form file MOP.xlsx          # 1. Kịch bản tác động chi tiết (11 sheet chuẩn)
├── Form file  GUIDE.docx       # 2. Hướng dẫn thực hiện & tham số đầu vào
├── Form file Checklist.xlsx    # 3. Bảng kiểm tra điều kiện an toàn
└── Form file Formtest.xlsx     # 4. Kịch bản & kết quả kiểm thử nghiệp vụ
```

> **Ghi chú**: Tên tệp có thể đặt theo mẫu `Form file ...` hoặc đặt tên trực tiếp `MOP.xlsx`, `GUIDE.docx`, `Checklist.xlsx`, `Formtest.xlsx`. Parser AutoCAB tự động nhận diện cả hai cách đặt tên này.

---

## 3. Đặc Tả Chi Tiết Từng Tệp Chuẩn

### 3.1. Kịch bản tác động — `Form file MOP.xlsx`
Workbook bắt buộc phải có đầy đủ **11 sheet chuẩn**:

| STT | Tên Sheet | Vai trò nghiệp vụ | Dữ liệu quan trọng cần điền |
|:---:|:---|:---|:---|
| 1 | `MOP` | Bìa và danh mục tổng quan | STT, Danh sách kịch bản |
| 2 | `MOP info` | Thông tin định danh CR | Cột `Mã MOP` (E4), `Tên MOP` (F4), `Người viết`, `Mục đích thay đổi` |
| 3 | `Affected Nodes ` | Danh sách thiết bị chịu ảnh hưởng | Cột `Tên node tác động` (C4+), `Khu vực phục vụ`, `Node mạng liên quan` |
| 4 | `Tools` | Công cụ phần mềm & phần cứng | GatePro, Compare it, SSH terminal |
| 5 | `Change Executors` | Danh sách nhân sự thực hiện | Họ tên, đơn vị, vai trò, chữ ký |
| 6 | `Materials & Devices` | Vật tư thiết bị thay thế | SFP, card mạng, cáp nhảy (hoặc ghi N/A) |
| 7 | `Expediency` | Phương tiện di chuyển | Xe ứng cứu, thời gian, địa điểm |
| 8 | `Check Before Change` | Kiểm tra trước thay đổi | Cột: `STT`, `Node mạng`, `Lệnh thực hiện`, `Tham số`, `Kết quả mong muốn` |
| 9 | `Execute` | Các bước thực hiện thay đổi | Cột: `STT`, `Node mạng`, `Lệnh thực hiện`, `Kết quả mong muốn`, `Thời gian` |
| 10 | `Check After Change` | Kiểm tra sau thay đổi | Cột: `STT`, `Node mạng`, `Lệnh thực hiện`, `Tham số`, `Kết quả mong muốn` |
| 11 | `IP KPI checking` | Giám sát KPI chuyên sâu | Băng thông IPMS, CPU/RAM usage (Huawei, Cisco, Juniper) |

### 3.2. Hướng dẫn thực hiện — `Form file  GUIDE.docx`
- Chứa các tham số đầu vào, biến cấu hình, tài khoản phân quyền và sơ đồ kết nối.
- Mục A: Thông số kịch bản và điều kiện chuẩn bị.
- Mục B: Hướng dẫn chi tiết từng bước cho kỹ sư ca trực.

### 3.3. Checklist an toàn — `Form file Checklist.xlsx`
- Gồm sheet `Sheet1` với các cột chuẩn:
  - `Node`: Tên thiết bị cần kiểm tra.
  - `Lệnh`: Lệnh CLI kiểm tra trạng thái (`show ...`, `display ...`).
  - `Kết quả mong muốn`: Giá trị bình thường của hệ thống.
  - `Kết quả`: Kết quả thực tế đo được (OK / NOK).

### 3.4. Biểu mẫu kiểm thử — `Form file Formtest.xlsx`
- Chứa kịch bản test case dịch vụ sau khi tác động và kịch bản nghiệm thu sau khi rollback:
  - Test luồng dữ liệu thoại / data / IP transit.
  - Tỉ lệ rớt gói và độ trễ.
  - Xác nhận của các đơn vị thụ hưởng dịch vụ.

---

## 4. Công Cụ Kiểm Tra Tuân Thủ

Trước khi nộp hồ sơ CR lên hệ thống hoặc nạp vào thư mục dự án, bạn có thể chạy công cụ thẩm định tự động:

```bash
# Kiểm tra gói hồ sơ
./scripts/validate_cr_package.sh "/đường/dẫn/đến/thư_mục_CR"

# Hoặc xuất kết quả JSON cho CI/CD
./scripts/validate_cr_package.sh "/đường/dẫn/đến/thư_mục_CR" --json
```

Nếu thiếu bất kỳ tệp nào trong bộ 4 tệp hoặc sai cấu trúc sheet, script sẽ cảnh báo chi tiết từng điểm cần bổ sung.
