# AutoCAB Standard Templates (Biểu Mẫu Chuẩn Hóa)

Thư mục này chứa toàn bộ các biểu mẫu chuẩn hóa cho quá trình thẩm định thay đổi mạng viễn thông AutoCAB. Mọi hồ sơ CR lập thủ công (Manual) sau này sẽ tuân thủ nghiêm ngặt bộ mẫu này để đảm bảo parser đọc tự động 100% không cảnh báo.

---

## 1. Cấu trúc thư mục

```
templates/
├── cr_package_manual/                       # Bộ 4 file mẫu chuẩn cho gói CR Manual
│   ├── Form file MOP.xlsx                   # 1. Kịch bản MOP (11 sheet chuẩn)
│   ├── Form file  GUIDE.docx                # 2. Hướng dẫn thực hiện & tham số đầu vào
│   ├── Form file Checklist.xlsx             # 3. Bảng kiểm tra điều kiện an toàn
│   └── Form file Formtest.xlsx              # 4. Biểu mẫu kiểm thử sau thay đổi / rollback
└── reports/                                 # Mẫu báo cáo nghiệm thu & thẩm định
    └── Mau bao cao - tieng Viet_TT tai cong ty.doc # Mẫu báo cáo nghiệm thu CAB
```

---

## 2. Chi tiết bộ 4 file mẫu `cr_package_manual/`

| STT | Tên file chuẩn | Định dạng | Mục đích & Ý nghĩa nghiệp vụ | Sheet / Cấu trúc bắt buộc |
|:---:|:---|:---:|:---|:---|
| **1** | `Form file MOP.xlsx` | `.xlsx` | Kịch bản chi tiết thực hiện thay đổi mạng | 11 sheet chuẩn: `MOP`, `MOP info`, `Affected Nodes `, `Tools`, `Change Executors`, `Materials & Devices`, `Expediency`, `Check Before Change`, `Execute`, `Check After Change`, `IP KPI checking` |
| **2** | `Form file  GUIDE.docx` | `.docx` | Tài liệu hướng dẫn thao tác & thông số | Bảng tham số đầu vào, điều kiện tiên quyết, checklist an toàn |
| **3** | `Form file Checklist.xlsx` | `.xlsx` | Bảng kiểm tra trước và sau tác động | Cột: `Node`, `Lệnh`, `Kết quả mong muốn`, `Kết quả` |
| **4** | `Form file Formtest.xlsx` | `.xlsx` | Test case kiểm thử dịch vụ | Các kịch bản test nghiệp vụ sau tác động và phương án rollback |

---

## 3. Quy tắc đặt tên cho các CR thực tế

Khi lập hồ sơ CR thực tế từ bộ mẫu:
1. Tạo thư mục đặt tên theo quy ước BO IP: `VNM.BO.<DOMAIN>.<LAYER>.<ACTION_DESCRIPTION>` (Ví dụ: `VNM.BO.IPBN.PE.JUN.UPDATE_INTERFACE/`).
2. Sao chép 4 file từ `templates/cr_package_manual/` vào thư mục này.
3. Điền nội dung vào các sheet tương ứng mà không xóa các sheet mặc định.
4. AutoCAB Parser sẽ tự động nhận diện và phân tích toàn bộ các bước kiểm tra, tác động, rollback và node mạng.
