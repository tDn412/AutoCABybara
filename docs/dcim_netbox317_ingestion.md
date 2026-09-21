# DCIM / NetBox 3.1.7 Ingestion & AutoCAB Scope Specification

> **Tài liệu kỹ thuật nội bộ:** Hệ thống AutoCAB - Module Mạng IP & Tích hợp Hạ tầng DCIM  
> **Căn cứ pháp lý:** Quyết định số 1703/QĐ-VTNet ngày 30/06/2026 của Tổng Giám đốc VTNet  
> **File Word hoàn chỉnh (Times New Roman, chuẩn format văn bản):** [docs/dcim_netbox317_ingestion.docx](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/docs/dcim_netbox317_ingestion.docx)

---

## I. PHẠM VI VÀ MỤC TIÊU DỰ ÁN AUTOCAB (MẢNG IP)

### 1. Phạm Vi Kỹ Thuật (Scope)
Xây dựng công cụ tự động hóa toàn trình quy trình thẩm định, kiểm soát an toàn và ra quyết định CAB (Change Advisory Board), trước hết tập trung cho **mảng Mạng IP (Back Office IP - TT VHKTTC)**:
* **Phân mảng nghiệp vụ:** IPBN, MPBN, DCN, INTRANET, METRO và hạ tầng mạng kết nối dịch chuyển Cloud (Cloud/IT Interconnect).
* **Loại hình CAB/CR:** 
  * **CR Manual:** Kỹ sư thao tác CLI thủ công từng bước qua cổng bảo mật GatePro (rà soát bộ hồ sơ: MOP Excel 10 sheet, file thuyết minh GUIDE Word, Checklist IPMS, Formtest và KPI).
  * **CR VIPA:** Tác động tự động hóa đẩy cấu hình hàng loạt theo script template `.xlsx` và package đóng gói `.zip`.
* **Đối tượng thiết bị (Device Roles):** Switch (Leaf/Spine, Chassis Core, Access), Router biên và Gateway (PE, PE_GW, PE2G/PEPSTN), Tường lửa (Firewall HA), Cân bằng tải (Load Balancer F5 mBCCS) và các khối nguồn/card phần cứng (PEM, card FPC).
* **Nhà sản xuất (Vendors):** Cisco, Juniper, Huawei, F5 Networks và Fortinet.
* **Căn cứ pháp lý & Quy định:** Quyết định số **1703/QĐ-VTNet** ngày 30/06/2026 của Tổng Giám đốc VTNet về Quy định hoạt động của Hội đồng CAB.

### 2. Mục Tiêu Cốt Lõi (Objectives)
1. **Tự động hóa toàn trình quy trình thẩm định CAB:**
   * Chuẩn hóa và bóc tách dữ liệu kịch bản thô từ MOP Excel và GUIDE Word sang mô hình dữ liệu có cấu trúc (`BOIPNormalizedCR`).
   * Tự động thẩm tra các bước Tiền kiểm (Pre-check), Phương án thực thi (Execution), Phương án khôi phục (Rollback) và tiêu chuẩn đánh giá chỉ số dịch vụ (KPI) sau tác động.
   * Tự động đối chiếu quy tắc tiền định và xuất Biên bản thẩm định CAB (Minutes of Meeting) chuẩn format VTNet.
2. **Loại bỏ thao tác thủ công & Giảm tối đa thời gian đánh giá:**
   * Xử lý triệt để các dị tật định dạng file thực tế: ô bị Merge (Merged cells), mã lỗi công thức (`#REF!`, `#N/A`), ký tự Unicode ẩn (En-dash, Smart Quotes, NBSP), header trôi sâu hoặc kịch bản dài (>200 bước).
   * Rút ngắn thời gian thẩm định từ **hàng giờ xuống dưới 10 giây/CR**, giải phóng nguồn lực chuyên gia tại TT VHKTTC.
3. **Ngăn ngừa tuyệt đối các lỗi chủ quan của con người:**
   * **An toàn cô lập:** Chặn kịch bản có lệnh reboot/reload/restart nhưng quên shutdown uplink để cô lập tải trước đó.
   * **Bảo toàn khả năng phục hồi:** Bắt buộc 100% các bước cấu hình thay đổi phải có lệnh Rollback tương ứng 1:1, tuân thủ nghiêm ngặt SLA thời gian khôi phục dịch vụ.
   * **Làm sạch biến cấu hình:** Nhận diện và chặn đứng các kịch bản còn sót tham số template chưa điền biến (`<IP_GATEWAY>`, `[vlan-id]`, `x.x.x.x`, `TODO`, `TBD`).
   * **Kiểm soát mật độ rủi ro:** Giới hạn số node AGG/CT tác động đồng thời không vượt quá **10%** tổng số node cùng loại trong cùng một khu vực phục vụ (`KV1`, `KV2`, `KV3`).
4. **Kiểm soát tuân thủ khung giờ giới nghiêm và ngày nhạy cảm (Bổ sung):**
   * **Chốt chặn khung giờ vàng:** Ràng buộc thời gian thực hiện ban đêm (tác động Core/PE nguy cơ cao phải hoàn thành trước **01h30**; hệ thống CNTT Mức 1 hoàn thành trước **03h30**; tuyệt đối cấm tác động ban ngày trên thiết bị chưa cô lập tải).
   * **Chốt chặn ngày chặn cước (Blackout Dates):** Nghiêm cấm tác động vào AAA, BRAS và hạn chế hạ tầng mạng vào các đêm chặn cắt cước tập trung (ngày 10, 15, 20, 21, 25, 28 và ngày áp chót tháng).
5. **Đảm bảo phân cấp thẩm quyền phê duyệt chuẩn xác theo ma trận rủi ro (Bổ sung):**
   * Tự động phân định thẩm quyền phê duyệt theo mức độ rủi ro và vị trí phần tử mạng theo Phụ lục IV - QĐ 1703:
     * **Cấp 1 (Ban TGĐ TCT - PTGĐ Lê Quang Hiếu chủ trì & phê duyệt):** Rủi ro Mức 1 ($R1$), mạng Core P, IGW quốc tế hoặc MOP sót placeholder/thiếu tiền kiểm.
     * **Cấp 2 (Ban Giám đốc TT VHKTTC / TT KTTC):** Rủi ro Mức 2 ($R2$), các node PE, AGG, CT, BRAS, Firewall.
     * **Cấp 3 (Lãnh đạo Phòng IP):** Rủi ro Mức 3, Mức 4 ($R3/R4$), các switch access nội bộ thông thường.

---

## II. TỔNG QUAN TÍCH HỢP HẠ TẦNG DCIM & NETBOX 3.1.7

NetBox 3.1.7 được AutoCAB lựa chọn làm **mô hình tham chiếu chuẩn (Reference Baseline)** để chuẩn hóa cấu trúc đồ thị không gian và phân tích vùng ảnh hưởng (Blast Radius). Nguồn dữ liệu thực tế (Production Source of Truth) kết nối trực tiếp từ hệ thống DCIM tùy biến của Viettel.

### Bảng Đối Chiếu Các Module NetBox Với Nghiệp Vụ AutoCAB

| Module NetBox | Đối tượng quản lý | Ý nghĩa nghiệp vụ trong AutoCAB |
| :--- | :--- | :--- |
| `dcim` | `Site`, `Rack`, `Device`, `Interface`, `Cable`, `PowerFeed` | Vị trí vật lý, tủ rack, phân vùng lỗi nguồn điện (Power failure domain) và thiết bị đích chịu tác động. |
| `virtualization` | `Cluster`, `VirtualMachine` | Kiểm kê máy ảo (VM), Container và năng lực tính toán phục vụ ứng dụng. |
| `ipam` | `IPAddress`, `Prefix`, `VLAN`, `Service` | Phân giải IP đích của MOP/CR sang đúng thiết bị, nhận diện cổng dịch vụ mở và phân đoạn VLAN. |
| `circuits` | `Circuit`, `Provider`, `CircuitType` | Xác định chuỗi phụ thuộc kết nối truyền dẫn đối tác bên ngoài (Cogent, Tata, BICS...). |
| `extras` | `CustomField`, `Tag`, `ConfigContext` | Lưu trữ thông tin chuyên biệt Viettel: đơn vị quản lý (Owner), chuỗi dịch vụ phụ thuộc, quy trình phê duyệt. |

---

## III. RANH GIỚI CHUYỂN ĐỔI (ADAPTER BOUNDARY) & KIẾN TRÚC ĐỘC LẬP

AutoCAB tuân thủ nguyên tắc kiến trúc: **Bộ máy quy tắc thẩm định tiền định (Deterministic Impact Rules) tuyệt đối không được phụ thuộc trực tiếp vào cấu trúc bảng hay tên trường dữ liệu của NetBox hoặc DCIM Viettel.**

![Hình 1: Sơ đồ kiến trúc ranh giới chuyển đổi Adapter và Luồng nạp dữ liệu DCIM vào AutoCAB](images/fig1_dcim_adapter_architecture.png)

```text
NetBox 3.1.7 hoặc Viettel DCIM Export
        │ (REST API / JSON / CSV)
        ▼
[app/adapters/netbox317.py (Adapter Layer)]
        │ (Normalized Graph Entities)
        ▼
[AutoCAB Canonical Topology (Neo4j Graph Database)]
        │ (Spatial & Dependency Cypher Query)
        ▼
[Deterministic Impact Engine (Quy tắc tiền định theo QĐ 1703)]
        │
        ▼
KẾT QUẢ THẨM ĐỊNH: APPROVED / REJECTED / REQUIRES_REVIEW
```

### Cấu Trúc Khung Chuyển Đổi Thực Tế (`app/adapters/netbox317.py`)

| Dữ liệu đầu vào NetBox / Viettel DCIM | Thực thể Đồ thị Chuẩn hóa AutoCAB (Neo4j) |
| :--- | :--- |
| `sites[]` | Nút `Site` (Khu vực địa lý, trung tâm dữ liệu Hòa Lạc, An Đồn...) |
| `racks[]` | Nút `Rack` và quan hệ không gian: `Rack -LOCATED_IN-> Site` |
| `devices[]` | Nút `Host/NetworkDevice` và quan hệ vật lý: `Host -LOCATED_IN-> Rack` |
| `virtual_machines[]` | Nút `VM` và quan hệ ảo hóa: `VM -RUNS_ON-> Host` (khi có trường host) |
| `services[]` | Nút `ServiceInstance` và quan hệ chạy: `ServiceInstance -RUNS_ON-> VM/Host` |

---

## IV. MÔ HÌNH CHUỖI PHỤ THUỘC ĐA TẦNG & VÙNG ẢNH HƯỞNG (BLAST RADIUS)

Khi một thiết bị mạng IP (như Switch Leaf, Spine, hoặc Router PE) chịu tác động bảo dưỡng hoặc reload, sự cố tiềm ẩn có thể lan truyền dọc theo chuỗi phụ thuộc lên đến dịch vụ người dùng cuối. AutoCAB sử dụng đồ thị mạng để tính toán chính xác **Bán kính Vùng Ảnh Hưởng (Blast Radius)** và kiểm tra xem hệ thống có còn đường dẫn dự phòng (Active/Standby) an toàn hay không.

![Hình 2: Mô hình chuỗi phụ thuộc phân tầng từ Vị trí vật lý lên Dịch vụ nghiệp vụ và Lan truyền vùng ảnh hưởng](images/fig2_topology_blast_radius.png)

---

## V. YÊU CẦU MẪU DỮ LIỆU TỪ ĐƠN VỊ CHỦ QUẢN DCIM

Để huấn luyện và tinh chỉnh bộ Adapter tương thích hoàn toàn với hệ thống DCIM đang vận hành tại Viettel, nhóm phát triển AutoCAB đề nghị đơn vị chủ quản DCIM cung cấp các mẫu phản hồi API hoặc file trích xuất (đã được ẩn thông tin nhạy cảm) cho 8 nhóm dữ liệu:

| Dữ liệu DCIM cần cung cấp | Mục đích sử dụng của AutoCAB |
| :--- | :--- |
| `Device, Rack, Site` | Xác định vị trí vật lý, tủ rack, phân vùng lỗi (Failure domain) và giới hạn tỷ lệ node cùng khu vực (< 10%). |
| `Interface, Cable, PowerFeed` | Xây dựng đồ thị liên kết cáp quang/mạng, đường truyền SFP và đường nguồn dự phòng kép A+B. |
| `VM / Instance (Cloud)` | Phân giải IP và hostname đích của MOP/CR sang đúng máy ảo hoặc container. |
| `Service Mapping` | Ánh xạ dịch vụ kinh doanh nào (mBCCS, vOffice, OCS...) đang chạy trên instance/VM/host nào. |
| `IP Address & Subnet` | Đối chiếu địa chỉ IP quản trị và IP dịch vụ trong các dòng lệnh CLI của MOP. |
| `Owner / BO / Team` | Định tuyến phân luồng phê duyệt và quy trách nhiệm thẩm quyền CAB theo QĐ 1703. |
| `Dependency & Custom Fields` | Phân tích mức độ ảnh hưởng giữa các dịch vụ (Service -> Database, Storage SAN/NAS, Cache, Message Queue). |
| `Workflow & Status Fields` | Kiểm tra trạng thái node mạng (Active, Stale, Planned hay Retired) để ngăn chặn tác động nhầm. |

### Mẫu Văn Bản Đề Nghị Gửi Đơn Vị Quản Lý DCIM

> *"Em đã clone NetBox 3.1.7 để đọc mô hình tham chiếu baseline. Anh/chị cho em xin mẫu export hoặc API response (đã ẩn dữ liệu nhạy cảm) cho Device, VM/Instance, IP, Service, Rack/Site và Dependency được không ạ? Đồng thời, anh/chị cho em xin tài liệu mô tả các bảng/trường mà bên mình đã customize thêm để map từ Service -> Instance/VM -> Host/Device -> Rack/Site/Failure domain phục vụ bài toán tự động đánh giá vùng ảnh hưởng (Impact/Blast Radius) của Change Request theo Quyết định 1703/QĐ-VTNet."*

---

## VI. QUY TẮC AN TOÀN VẬN HÀNH SẢN XUẤT (PRODUCTION SAFETY RULES)

> [!CAUTION]
> **Quy tắc an toàn bất khả xâm phạm:**  
> Bất kỳ trường thông tin bắt buộc nào bị thiếu từ hệ thống DCIM (như không tìm thấy vị trí Rack, không rõ đường nguồn A/B, thiếu liên kết VM-Host) thì AutoCAB **BẮT BUỘC** phải sinh trạng thái `PARTIAL`, `UNKNOWN` hoặc `REQUIRES_REVIEW`.  
> **TUYỆT ĐỐI KHÔNG ĐƯỢC TỰ ĐỘNG CHUYỂN SANG TRẠNG THÁI XANH (GREEN/APPROVED) KHI THIẾU THÔNG TIN TOPOLOGY HẠ TẦNG.**
