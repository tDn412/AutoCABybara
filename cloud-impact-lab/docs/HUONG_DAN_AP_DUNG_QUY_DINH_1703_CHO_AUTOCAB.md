# HƯỚNG DẪN TÍCH HỢP VÀ ÁP DỤNG QUY ĐỊNH CAB 1703/QĐ-VTNET VÀO HỆ THỐNG AUTOCAB

> **Căn cứ pháp lý:** Quyết định số 1703/QĐ-VTNet ngày 30/06/2026 của Tổng Giám đốc Tổng Công ty Mạng lưới Viettel (do Phó Tổng Giám đốc - Thiếu tá Lê Quang Hiếu ký ban hành).  
> **Văn bản thay thế:** Quyết định số 2682/QĐ-VTNet ngày 13/09/2024.  
> **Đối tượng áp dụng:** Toàn bộ các Trung tâm, Phòng ban, Chi nhánh và Đơn vị trực thuộc VTNet tham gia công tác lập kế hoạch, thẩm định, phê duyệt và giám sát tác động thay đổi (CR) trên mạng lưới viễn thông và hạ tầng CNTT toàn cầu.

---

## 1. TỔNG QUAN VÀ TRIẾT LÝ THIẾT KẾ TRONG AUTOCAB

Hệ thống **AutoCAB** (`cloud-impact-lab`) được xây dựng nhằm giải quyết bài toán cốt lõi: **Tự động hóa hoàn toàn quy trình thẩm định rủi ro và phê duyệt thay đổi mạng lưới**, loại bỏ lỗi chủ quan của con người, ngăn ngừa tuyệt đối sự cố đứt gãy dịch vụ diện rộng (blast radius), và đảm bảo tuân thủ 100% các điều khoản nghiêm ngặt của **Quy định 1703/QĐ-VTNet**.

### 1.1. Nguyên tắc "Zero AI Hallucination" trong chốt chặn an toàn CAB
- **Deterministic First (Quy tắc tiền định là tuyệt đối):** Các quy định giới nghiêm thời gian (curfew), ngày chặn cắt cước (blackout dates), tỷ lệ đồng thời (< 10%), và cô lập cặp Active/Standby được thực thi bởi **Deterministic Rule Engine thuần túy bằng code Python (`DeterministicCABEngine`)**. AI/LLM tuyệt đối không được tự ý can thiệp hoặc nới lỏng các quy tắc này.
- **AI Augmented (AI làm trợ lý thông minh):** AI chỉ tham gia vào các khâu:
  1. Phân tích ngữ nghĩa MOP (MOP Linter phát hiện lỗi cú pháp, lệnh phá hủy không hồi quy).
  2. Truy vấn đồ thị ngữ nghĩa (Graph RAG giải trình chuỗi phụ thuộc dịch vụ).
  3. Soạn thảo báo cáo tóm tắt thẩm định tiếng Việt phục vụ các cấp Lãnh đạo phê duyệt nhanh.

---

## 2. KIẾN TRÚC TÍCH HỢP VÀ DỮ LIỆU ĐẦU VÀO

Hệ sinh thái quy định 1703 đã được số hóa và chuẩn hóa vào mã nguồn AutoCAB qua 4 tầng dữ liệu:

```mermaid
graph TD
    A["Văn bản gốc: QĐ 1703/QĐ-VTNet (23 trang scan)"] --> B["Số hóa toàn văn: docs/QUY_DINH_CAB_1703_VTNET.md"]
    B --> C1["Machine-readable JSON: data/cab_rules_1703.json"]
    B --> C2["Machine-readable YAML: data/cab_rules_1703.yaml"]
    C1 --> D["Mô hình hóa Pydantic v2: app/rules/cab_models.py"]
    D --> E["Bộ máy thẩm định tiền định: app/rules/cab_deterministic_engine.py"]
    E --> F1["Pillar 1: MOP Linter"]
    E --> F2["Pillar 2: Graph Engine"]
    E --> F3["Pillar 3: Temporal Conflict Detector"]
    E --> F4["Pillar 4: Executive Dashboard"]
```

### 2.1. Vị trí các tài nguyên số hóa trong Repo
1. **Toàn văn văn bản tiếng Việt chuẩn:** [`docs/QUY_DINH_CAB_1703_VTNET.md`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/docs/QUY_DINH_CAB_1703_VTNET.md)  
   Bao gồm: 4 Chương, 16 Điều, Phụ lục I (KPI), Phụ lục II (Checklist 13 mục), Phụ lục III (Chi tiết 7 mảng kỹ thuật), Phụ lục IV (Ma trận phân cấp phê duyệt).
2. **Cơ sở dữ liệu quy tắc máy đọc:**  
   - [`data/cab_rules_1703.json`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/data/cab_rules_1703.json)
   - [`data/cab_rules_1703.yaml`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/data/cab_rules_1703.yaml)
3. **Mô hình kiểu dữ liệu mạnh:** [`app/rules/cab_models.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/rules/cab_models.py)
4. **Bộ máy thẩm định tự động:** [`app/rules/cab_deterministic_engine.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/rules/cab_deterministic_engine.py)
5. **Bộ kiểm thử tự động 27 kịch bản:** [`tests/test_cab_deterministic_engine.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/tests/test_cab_deterministic_engine.py)

---

## 3. ÁNH XẠ CÁC QUY TẮC CỦA QĐ 1703 VÀO 4 TRỤ CỘT AUTOCAB

### 3.1. Trụ Cột 1: MOP Linter (Thẩm tra Phương án Thi công)
Phụ lục II (Mục 1, 2, 3, 5, 8) và Phụ lục III (Lưu ý chung số 14, 15) yêu cầu mọi MOP phải có cấu trúc chuẩn xác và kịch bản Rollback khả thi.

| Yêu cầu QĐ 1703 | Module AutoCAB xử lý | Cơ chế kiểm tra |
| :--- | :--- | :--- |
| **Tiến trình thời gian 4 mốc (T0 <= T1 < T2 < T3)** | `cab_deterministic_engine.py` (`_verify_time_sequence`) | Chặn đứng (`BLOCKING`) nếu mốc thời gian đảo lộn hoặc T3 vi phạm curfew |
| **Rollback SLA OCS Rating <= 10 phút** | `cab_deterministic_engine.py` (`_check_rollback_sla`) | Kiểm tra thời lượng rollback khai báo. Nếu > 10m -> Chặn (`RULE-ROLLBACK-OCS-RATING`) |
| **Rollback SLA Bankplus / VTPay <= 30 phút** | `cab_deterministic_engine.py` (`_check_rollback_sla`) | Kiểm tra thời lượng rollback. Nếu > 30m -> Chặn (`RULE-ROLLBACK-BANKPLUS`) |
| **Tính thuận nghịch Bijective Rollback 1-1** | `app/mop_linter/` (`test_mop_linter.py`) | Phân tích AST từng lệnh tác động trong MOP, bắt buộc phải có lệnh Rollback đối ứng |
| **Thử nghiệm LAB trước khi Pilot (Gạch đầu dòng 14)** | `cab_deterministic_engine.py` (`_check_first_node_and_scale`) | Bắt buộc `has_lab_verification = True` nếu `is_first_node_or_pilot = True` |

### 3.2. Trụ Cột 2: Dynamic Multi-Layer Dependency Graph
Quy định 1703 nhấn mạnh việc xác định chính xác phạm vi ảnh hưởng (Blast Radius) và không làm mất dự phòng của các dịch vụ trọng yếu.

| Yêu cầu QĐ 1703 | Module AutoCAB xử lý | Cơ chế kiểm tra |
| :--- | :--- | :--- |
| **Quy tắc Cặp dự phòng Active/Standby (Mục 1, Gạch 3)** | `cab_deterministic_engine.py` & `app/graph/` | Cấm tác động đồng thời 2 node trong cặp (`RULE-GEN-01-PAIR`). Chỉ làm 1 node, theo dõi ổn định rồi làm node kia khác ngày |
| **Bắt buộc Switchover Test cho node dự phòng** | `cab_deterministic_engine.py` (`_check_active_standby_rules`) | Phát cảnh báo `RULE-GEN-01-SWITCHOVER` nếu chưa xác nhận switchover test hoạt động tốt |
| **Kiểm tra Quorum dịch vụ Viễn thông / CNTT** | `app/graph/propagation.py` & `test_quorum_loss` | Ngăn chặn việc làm giảm số replica tối thiểu (`minimum_available_replicas`) của cụm OCS, DB, Billing |
| **Bảo vệ đường truyền SAN Storage Dual-Fabric** | `app/graph/` (`test_storage_propagation.py`) | Không cho phép bảo dưỡng đồng thời Fabric A và Fabric B gây mất kết nối toàn bộ LUN lưu trữ |

### 3.3. Trụ Cột 3: Multi-CR Temporal Conflict Detector
Đây là trái tim của việc điều phối xung đột giữa hàng chục CR diễn ra trong cùng một đêm tác động toàn mạng.

| Yêu cầu QĐ 1703 | Module AutoCAB xử lý | Cơ chế kiểm tra |
| :--- | :--- | :--- |
| **Tỷ lệ đồng thời node AGG, CT < 10% cùng khu vực** | `_check_concurrency_and_blast_radius` | Chặn (`RULE-CONCURRENCY-AGG-CT`) nếu tổng số node AGG/CT cùng tác động trong đêm >= 10% tổng số node khu vực |
| **Tỷ lệ đồng thời tham số BSC/RNC < 10% khu vực** | `_check_concurrency_and_blast_radius` | Chặn (`RULE-CONCURRENCY-WIRELESS-BSC`) nếu tỷ lệ tác động >= 10% |
| **Ngày chặn cắt cước Blackout Days (10, 15, 20, 21, 25, 28)** | `_check_billing_blackout_dates` | Chặn tuyệt đối tác động AAA, BRAS (`RULE-BLACKOUT-BILLING`). Cảnh báo Payment, Bankplus, ProBSS, Toll, DCN |
| **Diễn tập mạng Core bắt đầu sau 01:00** | `_check_domain_time_windows` | Chặn (`RULE-TIME-CORE-REHEARSAL`) nếu T1 < 01:00 |
| **Tác động Core mức cao kết thúc trước 01:30** | `_check_domain_time_windows` | Chặn (`RULE-TIME-CORE-HIGH`) nếu T2 hoặc T3 > 01:30 |
| **Vendor Nokia (BSC/RNC) kết thúc trước 01:00** | `_check_domain_time_windows` | Chặn (`RULE-VENDOR-NOKIA-BSC`) nếu T3 > 01:00 do thời gian ỨCTT lâu |
| **OCS bảo dưỡng kết thúc trước 01:30** | `_check_domain_time_windows` | Chặn (`RULE-TIME-OCS-MAINTENANCE`) nếu T3 > 01:30 |
| **Hệ thống CNTT Mức 1 kết thúc trước 03:30** | `_check_domain_time_windows` | Chặn (`RULE-TIME-IT-CRITICAL`) nếu T3 > 03:30 |
| **Khởi động lại Truyền hình (HE, MSN, OTT) trong 01:00 - 02:30** | `_check_domain_time_windows` | Chặn (`RULE-TIME-TV-REBOOT`) nếu T1 hoặc T2 nằm ngoài khung giờ này |
| **Cơ điện tổng trạm: 100% ban đêm, cấm ban ngày** | `_check_daytime_restrictions` | Chặn đứng (`RULE-ELECTRO-POWER-NIGHT`) không có ngoại lệ |

### 3.4. Trụ Cột 4: Executive CAB Dashboard & Live Telemetry Gate
Hỗ trợ các mốc lịch trình hàng ngày và quy trình phân cấp thẩm định:

```
[12:00] QLTĐ gửi DS CR toàn mạng  -->  AutoCAB tự động quét Conflict & Blackout
[14:00] Hạn chót bổ sung CR KD   -->  AutoCAB tái tính toán Blast Radius
[14:00-16:00] Họp CAB tập trung   -->  Dashboard trình chiếu ma trận rủi ro & node vi phạm
[16:00] Chốt biên bản trên ONE.PM -->  Khóa kế hoạch đêm
[17:00] Hạn chót duyệt 2 cấp      -->  Tự động định tuyến (Ban TGĐ / Giám đốc TT / Lãnh đạo Phòng)
[17:30] QLTĐ gửi báo cáo TCT     -->  Xuất báo cáo tự động
[19:00] Công bố DS tác động đêm  -->  Kích hoạt Telemetry Pre-flight Gates
```

- **Pre-flight Telemetry Gate:** Trước giờ T1 15 phút, hệ thống tự động kiểm tra tham số vật lý (suy hao quang BER/optical attenuation, CRC error rate). Nếu phát hiện suy hao vượt ngưỡng, hệ thống lập tức tạm dừng CR và kích hoạt cảnh báo tới On-call Engineer.

---

## 4. HƯỚNG DẪN LẬP TRÌNH VÀ SỬ DỤNG API

### 4.1. Khởi tạo và Đánh giá CR bằng Python SDK
Các kỹ sư phát triển có thể gọi trực tiếp `DeterministicCABEngine`:

```python
from datetime import datetime
from app.rules import (
    DeterministicCABEngine,
    CREvaluationRequest,
    TimeWindow,
    CoreSafeguards,
    DomainType,
    RiskLevel,
    CABDecision,
)

# 1. Khởi tạo tiến trình thời gian chuẩn T0 - T3
tw = TimeWindow(
    t0_schedulable=datetime(2026, 7, 12, 0, 30),
    t1_execution_start=datetime(2026, 7, 12, 1, 0),      # 01:00
    t2_post_check_done=datetime(2026, 7, 12, 1, 25),     # 01:25 (< 01:30)
    t3_work_end=datetime(2026, 7, 12, 1, 30),            # 01:30
)

# 2. Khởi tạo CR Request
request = CREvaluationRequest(
    cr_id="CR-20260712-CORE-001",
    title="Nâng cấp phần mềm node mạng HLR Core",
    domain=DomainType.MOBILE_CORE,
    target_nodes=["HLR-HNI-01"],
    target_region="MIEN_BAC",
    risk_level=RiskLevel.R2_HIGH,
    time_window=tw,
    core_safeguards=CoreSafeguards(
        uses_uctt_resources=False,
        changes_sizing=False,
        is_mandatory_success_cr=False,
    ),
    is_active_standby_pair=True,
    simultaneous_active_standby=False, # Chỉ làm 1 node
    switchover_tested=True,            # Đã test switchover
    concurrent_nodes_in_region=1,
    total_nodes_in_region=20,          # Tỷ lệ 5% < 10%
    rollback_duration_minutes=15,
)

# 3. Thẩm định qua Engine
result = DeterministicCABEngine.evaluate(request)

# 4. Kiểm tra kết quả
if result.is_blocked:
    print(f"CR BỊ TỪ CHỐI: {result.decision}")
    for violation in result.violations:
        print(f"[-] {violation.rule_id}: {violation.message} (Ref: {violation.regulatory_ref})")
else:
    print(f"CR ĐƯỢC CHẤP THUẬN: {result.decision}")
    print(f"Cấp phê duyệt yêu cầu: {result.approval_level_required}")
```

### 4.2. Xử lý mã lỗi và vi phạm thường gặp

| Mã Quy Tắc | Nguyên Nhân | Cách Khắc Phục Theo QĐ 1703 |
| :--- | :--- | :--- |
| `RULE-TIME-SEQ-01` | Mốc T0, T1, T2, T3 không tuân thủ thứ tự tuần tự | Điều chỉnh lại MOP đảm bảo `T0 <= T1 < T2 < T3` |
| `RULE-ELECTRO-POWER-NIGHT` | Tác động cơ điện nguồn tổng trạm vào ban ngày | Chuyển 100% sang khung giờ ban đêm (00:00 - 05:00) |
| `RULE-BLACKOUT-BILLING` | Tác động AAA, BRAS vào đêm 10, 15, 20, 21, 25, 28 | Dời lịch sang các đêm khác ngoài chu kỳ chặn cắt cước |
| `RULE-CONCURRENCY-AGG-CT` | Số lượng AGG/CT tác động cùng lúc >= 10% khu vực | Chia nhỏ CR, giảm số lượng thiết bị tác động đồng thời |
| `RULE-GEN-01-PAIR` | Tác động đồng thời cả 2 node trong cặp Active/Standby | Tách thành 2 CR riêng biệt thực hiện khác ngày |
| `RULE-GEN-02` | Tác động tính năng mới/pilot nhưng chưa thử nghiệm LAB | Bổ sung biên bản thử nghiệm thành công trên LAB trước |
| `RULE-CORE-SIZING-DOC` | Thay đổi cấu hình sizing nhưng thiếu văn bản ký duyệt | Đính kèm văn bản ký duyệt giữa Đơn vị phát triển và TTKTTC |
| `RULE-CORE-ECAB-CONTACT` | CR bắt buộc thành công nhưng thiếu đầu mối BO ECAB | Chỉ định rõ tên và số điện thoại kỹ sư BO ECAB trực đêm |

---

## 5. MA TRẬN PHÂN CẤP PHÊ DUYỆT TỰ ĐỘNG (Điều 5.2 & Phụ lục IV)

AutoCAB tự động gán nhãn thẩm quyền phê duyệt chính xác dựa trên thuộc tính CR:

```
+-----------------------------------------------------------------------------------------+
|                                  BAN TỔNG GIÁM ĐỐC TCT                                  |
|                 (Phó Tổng Giám đốc Lê Quang Hiếu chủ trì & phê duyệt)                   |
|  - Cáp/thiết bị truyền dẫn trục quốc gia, quốc tế                                       |
|  - Cơ điện tổng trạm khu vực                                                            |
|  - IP Core lớp P, IGW, POP, RR                                                          |
|  - Core di động CS, PS, CNTT đặc biệt quan trọng (Mức 1 / > 1 triệu thuê bao)          |
+-----------------------------------------------------------------------------------------+
                                           |
                                           v
+-----------------------------------------------------------------------------------------+
|                              BAN GIÁM ĐỐC TRUNG TÂM VHKTTC                              |
|                 (Ban Giám đốc Trung tâm Vận hành Khai thác Toàn cầu)                   |
|  - Truyền dẫn DWDM huyện, tỉnh, cáp trục liên tỉnh                                      |
|  - Cơ điện tổng trạm tỉnh, quốc tế, vệ tinh                                             |
|  - IP từ phân lớp AGG, CT, PE, BRAS, DNS CĐBR, FW, CGNAT                                |
|  - Vô tuyến BSC, RNC; Hệ thống CNTT rất quan trọng (Mức 2)                              |
+-----------------------------------------------------------------------------------------+
                                           |
                                           v
+-----------------------------------------------------------------------------------------+
|                                LÃNH ĐẠO PHÒNG BO CHUYÊN MẢNG                            |
|                            (Trưởng/Phó phòng BO/BO3 chủ trì)                            |
|  - Các tác động rủi ro Trung bình (Mức 3)                                               |
|  - Thiết bị truy nhập, phụ trợ không ảnh hưởng trực tiếp đến lõi dịch vụ                |
+-----------------------------------------------------------------------------------------+
                                           |
                                           v
+-----------------------------------------------------------------------------------------+
|                                DANH SÁCH THƯỜNG TRÌNH                                   |
|  - Rủi ro Thấp (Mức 4), đã thỏa mãn toàn bộ 100% điều kiện an toàn CAB                 |
+-----------------------------------------------------------------------------------------+
```

---

## 6. KẾ HOẠCH BẢO TRÌ VÀ CẬP NHẬT QUY TẮC

### 6.1. Quy Trình Quản Lý Vòng Đời & Cập Nhật Quy Tắc CAB (Rule Lifecycle Management SOP)

Nhằm duy trì tính kỷ luật, chính xác tuyệt đối và ngăn ngừa hiện tượng sai lệch chính sách (policy drift) hoặc nới lỏng rào chắn an toàn mạng lưới theo thời gian, quy trình cập nhật quy tắc CAB vào hệ thống AutoCAB được chuẩn hóa thành 5 giai đoạn nghiêm ngặt:

```
[Văn bản mới/Sửa đổi QĐ 1703]
               │
               ▼
[Giai đoạn 1: Tiếp nhận & Phân tích Tác động Pháp lý]
               │
               ▼
[Giai đoạn 2: Số hóa Schema & Định danh SemVer] (data/cab_rules_1703.json)
               │
               ▼
[Giai đoạn 3: Cập nhật Deterministic Engine & Viết Unit Test] (app/rules/ & tests/)
               │
               ▼
[Giai đoạn 4: Automated CI Rule Regression Pipeline] (100+ Golden CR Testcases)
               │
               ▼
[Giai đoạn 5: Phê duyệt 3 cấp & Triển khai Staging -> Production]
```

#### 6.1.1. Luồng Tiếp Nhận & Phân Tích Tác Động Pháp Lý
1. **Nguồn văn bản hợp lệ:** Chỉ chấp nhận các văn bản có hiệu lực pháp lý do Tổng Giám đốc hoặc Phó Tổng Giám đốc Tập đoàn / Tổng Công ty ký ban hành (hoặc chỉ đạo khẩn bằng văn bản chính thức của Trưởng ban chỉ đạo sự cố).
2. **Đối soát sai biệt (Delta Analysis):** 
   - Đội ngũ kỹ sư AutoCAB đối soát văn bản mới với `docs/QUY_DINH_CAB_1703_VTNET.md` để lập bảng so sánh (Delta Table):
     + Quy tắc mới bổ sung (New Rules).
     + Quy tắc sửa đổi tham số (Modified Parameters: ví dụ điều chỉnh giờ curfew từ 01:30 sang 02:00 hoặc tỷ lệ đồng thời từ 10% xuống 5%).
     + Quy tắc bãi bỏ hoặc thay thế (Deprecated Rules).
   - Mọi quy tắc thêm mới bắt buộc phải gán `rule_id` duy nhất và trích dẫn số hiệu điều khoản (`regulatory_ref`).

#### 6.1.2. Định Danh Phiên Bản Semantic Versioning (SemVer) Cho Bộ Quy Tắc
Bộ quy tắc CAB tuân thủ chuẩn SemVer `MAJOR.MINOR.PATCH` gắn liền với định danh văn bản pháp lý:
- **MAJOR (`v2.0.0`):** Thay thế toàn diện văn bản quy định (ví dụ: QĐ 1703 thay thế hoàn toàn QĐ 2682). Cần review lại toàn bộ kiến trúc engine và ma trận phê duyệt.
- **MINOR (`v1.1.0`):** Bổ sung thêm mảng kỹ thuật mới, checklist mới (ví dụ: bổ sung Checklist 5G SA Core hoặc Cloud Native OpenShift), hoặc thay đổi ngưỡng rủi ro.
- **PATCH (`v1.0.1`):** Hiệu chỉnh câu chữ thông điệp cảnh báo, cập nhật số điện thoại đầu mối BO ECAB, sửa lỗi logic nhỏ không ảnh hưởng đến điều kiện chặn.

Mỗi phiên bản rule được lưu trữ bất biến (immutable tag) trong Git và có snapshot tương ứng trong thư mục `data/versions/`.

#### 6.1.3. Pipeline Kiểm Thử Hồi Quy Tự Động (Automated Rule Regression CI Pipeline)
Trước khi bất kỳ thay đổi nào trong `app/rules/` được đưa vào nhánh `main`, hệ thống CI bắt buộc chạy qua **Golden Benchmark Dataset**:
1. **Tập dữ liệu kiểm định chuẩn (100+ Golden CRs):** Bao gồm 100 kịch bản CR đã được phân loại kết quả chuẩn (Ground Truth) từ các sự cố mạng lưới trong lịch sử VTNet.
2. **Kiểm tra Zero-False-Negative Gate:** Tuyệt đối không được xảy ra tình trạng một CR nguy hiểm (ví dụ: restart node Core quá 01:30 hoặc vi phạm đêm chặn cước) chuyển từ `REJECTED` thành `APPROVED`.
3. **Kiểm tra tương thích ngược:** Toàn bộ test suite cũ (`pytest tests/`) phải duy trì tỷ lệ đạt 100%.

#### 6.1.4. Cơ Chế Can Thiệp Khẩn & Rollback Quy Tắc (Fail-Safe Rule Rollback)
Trong trường hợp phát hiện quy tắc mới gây tắc nghẽn diện rộng cho các CR bảo dưỡng thông thường (False Positive nghiêm trọng):
- Hệ thống hỗ trợ cờ cấu hình `FEATURE_FLAG_CAB_RULESET_VERSION` cho phép chuyển ngay lập tức về ruleset phiên bản trước đó trong thời gian $< 60$ giây mà không cần redeploy toàn bộ backend.
- Việc kích hoạt cờ rollback khẩn cấp bắt buộc phải có xác nhận số từ Trưởng phòng BO chuyên mảng và ghi log kiểm toán không thể xóa (`audit_log`).

#### 6.1.5. Ma Trận Phân Quyền Phê Duyệt Cập Nhật Quy Tắc (Rule Change Governance)

| Loại thay đổi quy tắc | Người đề xuất | Thẩm định kỹ thuật | Cấp phê duyệt bắt buộc |
| :--- | :--- | :--- | :--- |
| **Bổ sung / Sửa đổi quy tắc Mức 1 (Curfew, Blackout, Concurrency <10%)** | Đội ngũ AutoCAB Lead | Trưởng phòng Quản lý Tác động / Vận hành | **Phó Tổng Giám đốc VTNet** |
| **Bổ sung Checklist nghiệp vụ mảng mới (Mục 6.x)** | Kỹ sư BO chuyên mảng | Đội ngũ AutoCAB Lead | **Ban Giám đốc Trung tâm VHKTTC** |
| **Cập nhật nội dung mô tả, khuyến nghị, template biên bản CAB** | Kỹ sư vận hành | Kỹ sư kiểm thử AutoCAB | **Lãnh đạo Phòng BO chuyên mảng** |

---

### 6.2. Cam Kết Chất Lượng & Nguyên Tắc Bất Biến (Immutability Constraints)

1. **Đảm bảo 100% test cases pass trước khi release:** Mọi commit vào hệ thống quy tắc phải vượt qua kiểm thử tự động với tỷ lệ đạt tuyệt đối 100%.
2. **Không đưa vào bất kỳ quy tắc nào không có xuất xứ điều khoản cụ thể:** Mọi vi phạm trong `RuleViolation` đều phải có thuộc tính `regulatory_ref` chỉ rõ trang, điều, phụ lục trong văn bản QĐ 1703 hoặc văn bản sửa đổi tương đương.
3. **Minh bạch hóa lý do từ chối:** Khi từ chối một CR, hệ thống phải cung cấp đầy đủ: Điều luật vi phạm, bằng chứng thông số thực tế, và hướng dẫn khắc phục cụ thể để kỹ sư thi công có thể sửa đổi và trình lại nhanh nhất.
