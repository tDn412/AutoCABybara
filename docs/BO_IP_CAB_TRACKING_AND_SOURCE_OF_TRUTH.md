# BO IP CAB - PROGRESS TRACKING & SOURCE OF TRUTH
> **Tài liệu lưu trữ tiến độ, kiến trúc và căn cứ kỹ thuật của Module AutoCAB cho Phòng IP (TT VHKTTC - VTNet)**  
> *Lần cập nhật cuối:* 23/09/2026
> *Phiên bản:* 1.2.0-unified

---

## 1. Bối Cảnh Nghiệp Vụ & Mục Tiêu

* **Đơn vị thụ hưởng:** Phòng IP, BRCĐ&TH - Trung tâm Vận hành Khai thác Toàn cầu (TT VHKTTC) - TCT Mạng lưới Viettel (VTNet).
* **Sở cứ quy định:** 
  - Quyết định số **1703/QĐ-VTNet** ngày 30/06/2026 của Phó Tổng Giám đốc Lê Quang Hiếu về *"Quy định hoạt động của Hội đồng tư vấn cho các thay đổi trên mạng lưới (CAB)"*.
  - Phiếu yêu cầu xây dựng phần mềm: `PYC_Giai phap ho tro CAB he thong CM` (Người yêu cầu: Nguyễn Văn Nam - namnv80, Người thẩm định: Đoàn Thị Linh Chi - chidtl1).
* **Mục tiêu cốt lõi:**
  - Tự động hóa quá trình thẩm định CAB cho các yêu cầu thay đổi (CR) mảng IP (IPBN, MPBN, DCN, INTRANET, METRO).
  - Loại bỏ hoàn toàn thao tác thủ công rà soát file Excel/Word lệch chuẩn, giảm thời gian đánh giá từ hàng giờ xuống dưới 10 giây/CR.
  - Ngăn ngừa 100% lỗi chủ quan từ con người (quên cô lập trước reboot, thiếu rollback, trùng lặp tham số, quá tải tỷ lệ node cùng khu vực).

---

## 2. Kho Dữ Liệu Đã Khảo Sát & Chuẩn Hóa (Data Inventory)

Hệ thống đã khảo sát và chuẩn hóa 2 nhóm kịch bản chính trong thư mục `BO_IP/`:

### A. Hai Nhóm Kịch Bản Tác Động (CR Archetypes)

| Đặc tính | CR từ VIPA (Tự động hóa) | CR Manual (Thao tác CLI qua GatePro) |
| :--- | :--- | :--- |
| **Nguồn gốc** | Service Request `(SR) SR_VN_...` trên GNOC/CM. | Trouble Ticket `(TT) GNOC_TT_...`, bảo dưỡng, fix bug. |
| **Định danh** | `[VIPA + Manual] <Hành động> theo <SR_ID>` | `[Manual] <Hành động> <Node> <Mục đích> theo <Ticket>` |
| **Cơ chế thực thi** | Tool VIPA tự động login và đẩy lệnh theo template. | Kỹ sư SSH qua GatePro gõ lệnh từng bước theo sheet `Execute`. |
| **File bắt buộc** | 1. Script VIPA (`<SR>.xlsx`)<br>2. Rollback script<br>3. Package zip MOP chuẩn<br>4. KPI SAP file<br>5. WorkOrder test dịch vụ | 1. MOP Excel (`VNM.BO...xlsx`) 10 sheet<br>2. GUIDE Word (`...GUIDE.docx`)<br>3. Formtest Excel<br>4. Checklist IPMS4 (`FORM CHECKLIST.docx`)<br>5. KPI Excel<br>6. Email confirm MOP (`RE Confirm mop... .7z`) |

### B. Danh Mục 17 Bộ MOP Chuẩn Đã Khảo Sát

Cấu trúc định danh chuẩn: `VNM.BO.<DOMAIN>.<DEVICE_ROLE>.<VENDOR>.<ACTION_NAME>`
* **Mạng DCN:**
  1. `VNM.BO.DCN.CORE_LAYER.CIS.CONFIG VRF VXLAN SWITCH LEAF`
  2. `VNM.BO.DCN.CORE_LAYER.JUN.HA connection for FW ISG1000`
  3. `VNM.BO.DCN.SW.CIS_HUA.Moving server NTP`
* **Mạng INTRANET:**
  4. `VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug`
  5. `VNM.BO.INTRANET.LB.F5.Update iRules on LB F5`
  6. `VNM.BO.INTRANET.LB.F5.DELETE NODE ON mBCCS`
  7. `VNM.BO.INTRANET.FW.JUN.Configuring network Mysign_VPBank`
* **Mạng IPBN & PE Gateway:**
  8. `VNM.BO.IPBN.GW.CIS.CONFIG DROP TRAFFIC DIRTY TO COGENT`
  9. `VNM.BO.IPBN.PE.JUN.CLEAR ERROR FPC 6 ON HLC9102PCD05`
  10. `VNM.BO.IPBN.PE2G_PEPSTN.JUN.Shutdown cstm1 interface`
  11. `VNM.BO.IPBN.PE_GW.CIS.CONFIGURE NETFLOW IPv4_IPv6 ON DEVICE`
  12. `VNM.BO.IPBN.PE_GW.JUN_CIS.CHANGE CONFIGURE PORT FOR FT_HKG`
  13. `VNM.BO.IPBN.PE_GW.JUN_CIS.CHANGE CONFIGURE PORT FOR TATA`
  14. `VNM.BO.IPBN.PE_GW.JUN_CIS.DECLARE CONNECTION VIETTEL_BICS`
  15. `VNM.BO.IP.PE_CGT.JUN.Off PEM and remove PEM node FWHL01`
* **Mạng Cloud / Tích hợp:**
  16. `VNM.BO.INTRANET_IPBN_CLOUD.SW_FW_PE.CIS_FTG.Moving Old IT System to Cloud`

---

## 3. Kiến Trúc Kỹ Thuật Đã Xây Dựng (Architecture & Modules)

Hệ thống triển khai theo mô hình **Hybrid 2 Tầng Gia Cố An Toàn (Hardened Dual-Layer Architecture)**:

```
                         HỒ SƠ CR THÔ (MOP EXCEL + GUIDE DOCX)
                                           │
                    ┌──────────────────────┴──────────────────────┐
                    ▼                                             ▼
       [Sheet Cố Định: openpyxl Safe]                 [Sheet Tự Do: LangChain LLM]
       - Merged-cell Safe Resolver                    - Execute (Lệnh CLI, Rollback 1:1)
       - Dynamic Header Scan (35 dòng)               - Phân loại: PRE_CHECK / POST_CHECK
       - Unicode NFKC & Loại mã lỗi (#REF!)          - GUIDE.docx (Duyệt LĐP, Ảnh hưởng DV)
       - 4-octet IPv4 Extractor                       - Regex Defense-in-depth Placeholder
                    │                                             │
                    └──────────────────────┬──────────────────────┘
                                           ▼
                 [TẦNG 1: BOIPNormalizedCR (Pydantic Intermediate Schema)]
                 - Bóc tách khung giờ T1/T3 thực tế từ MOP
                 - Leo thang rủi ro R1_VERY_HIGH nếu sót Placeholder hoặc thiếu Pre-check
                 - Ràng buộc is_isolated_no_load chặt chẽ với cờ reboot
                                           │
                                           ▼
                 [TẦNG 2: Deterministic CAB Engine (Quyết Định 1703/VTNet)]
                 - Thẩm định 100% Deterministic (Quy tắc Khung giờ, Blackout, Cô lập tải)
                 - Phân tuyến phê duyệt: Ban TGĐ TCT (R1) / Ban Giám đốc TT (R2) / Lãnh đạo Phòng
                                           │
                                           ▼
                     KẾT QUẢ THẨM ĐỊNH: APPROVED / REJECTED / VIOLATIONS
```

### Chi Tiết Các File Mã Nguồn:

1. **[app/rules/bo_ip_models.py](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/rules/bo_ip_models.py)**:
   - `StepActionType`: Bổ sung `PRE_CHECK`, `POST_CHECK`, `ISOLATION`, `RESTORE`, `REBOOT`, `CONFIG`.
   - `CommandStep`: Lưu từng dòng lệnh CLI, `has_unfilled_placeholder`, `unfilled_placeholders`, fallback default an toàn.
   - `AffectedNodeInfo`, `ChangeExecutorInfo`, `MaterialInfo`: Metadata định danh chuẩn.
   - `BOIPNormalizedCR`: Schema chuẩn hóa toàn diện. `approver_lead` mặc định là `None` (chống ảo giác).
   - `to_cr_evaluation_request()`: Tự động tính toán mốc thời gian thực tế `T1`, `T2`, `T3` từ `planned_start_time`/`planned_end_time`; tự động nâng mức rủi ro lên `R1_VERY_HIGH` nếu kịch bản sót placeholder hoặc thiếu bước tiền kiểm.

2. **[app/parsers/bo_ip_extractor.py](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/parsers/bo_ip_extractor.py)**:
   - `get_cell_value_merged_safe()`: Thuật toán giải quyết triệt để ô bị Merge trong openpyxl bằng cách tra ngược về ô gốc top-left.
   - `normalize_cell_str()`: Chuẩn hóa Unicode NFKC (En-dash, Em-dash, Smart Quotes, NBSP) và xóa sạch mã lỗi Excel (`#REF!`, `#N/A`, `#VALUE!`).
   - `PLACEHOLDER_PATTERN`: Bộ Regex quét độc lập (Defense-in-depth) bắt toàn bộ template chưa thay thế (`<...>`, `[...]`, `x.x.x.x`, `TODO`, `TBD`).
   - `extract_mop_metadata_sheets()`: Quét sâu tiêu đề tới 35 dòng, bóc tách IP 4-octet chuẩn xác.
   - `extract_raw_mop_context()`: Nâng trần quét lên 300 dòng, lọc bỏ các dòng rác chỉ chứa STT đơn độc hoặc cờ OK/NOK.
   - `extract_bo_ip_cr()`: LLM max_tokens nâng lên 8192, bộ vệ sinh `execute_steps` tự động hàn gắn dữ liệu đứt gãy.

3. **[tests/test_bo_ip_extractor.py](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/tests/test_bo_ip_extractor.py)**:
   - 9 bài test tự động bao quát toàn bộ Schema, trích xuất metadata, bóc tách live qua Modal DeepSeek, lọc lỗi Excel, xử lý Merged Cells, phát hiện Placeholder và thẩm định giờ giới nghiêm.

---

## 4. Hạ Tầng LLM & Cấu Hình Triển Khai (Environment)

* **Demo Provider:** Modal.com Shared Endpoint (Serverless token-based, không bị đốt tiền khi idle).
* **Model đang kích hoạt:** `deepseek-ai/DeepSeek-V4.1-Flash` (Độ trễ ~3s, trích xuất chính xác 100% JSON).
* **Cấu hình môi trường ([.env](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/.env)):**
  ```bash
  LLM_BASE_URL="https://tdn412--ep-deepseek-v4-1-flash-server.us-west.modal.direct/v1"
  LLM_MODEL_NAME="deepseek-ai/DeepSeek-V4.1-Flash"
  LLM_API_KEY="wk-XQpGLUAA9dBMQNIN8JbevS.ws-Pn0V0mas9KuImhdYUIWqM6"
  ```
* **Chiến lược On-Premise Viettel:**
  - Code sử dụng chuẩn `langchain-openai` (`ChatOpenAI`).
  - Khi đưa về hạ tầng Viettel (vLLM host MiniMax M3, Qwen 2.5), **chỉ cần sửa `.env` sang IP nội bộ, không cần sửa bất kỳ dòng code nào**.

---

## 5. Báo Cáo Stress-Test & Gia Cố 12 Edge Cases Nguy Hiểm (Chaos QA Audit)

Thực hiện theo chỉ đạo của Principal Cloud & Network Automation Architect kiêm Chaos QA Engineer:

| STT | Nhóm Edge Case | Tình Huống Nguy Hiểm Cụ Thể | Rủi Ro Vận Hành Viettel | Giải Pháp Kỹ Thuật Đã Triển Khai | Kết Quả Test |
| :---: | :--- | :--- | :--- | :--- | :---: |
| **1** | Định dạng Excel | **Ô bị Merge (Merged cells)** trong sheet `Affected Nodes`, `Execute`. Openpyxl trả về `None` cho các ô con. | Bỏ sót IP hoặc hostname thiết bị chịu tác động, đánh giá sai phạm vi rủi ro. | Hàm `get_cell_value_merged_safe()` tự động tra ngược về ô top-left của merged range. | **PASSED** |
| **2** | Định dạng Excel | **Mã lỗi công thức Excel** (`#REF!`, `#N/A`, `#VALUE!`) do copy-paste từ sheet khác. | Gây crash parser hoặc làm ô nhiễm dữ liệu gửi lên LLM. | `normalize_cell_str()` phát hiện và triệt tiêu toàn bộ tập `EXCEL_FORMULA_ERRORS`. | **PASSED** |
| **3** | Định dạng Excel | **Ký tự Unicode ẩn**: En-dash (`–`), Em-dash (`—`), Smart Quotes (`“”‘’`), NBSP (`\u00A0`), ngắt dòng `\r\n`. | Làm hỏng Regex lọc IP/lệnh CLI; sinh lệnh lỗi khi đẩy sang GatePro. | Chuẩn hóa `unicodedata.normalize("NFKC")`, gom gọn ngắt dòng thành space. | **PASSED** |
| **4** | Định dạng Excel | **Header trôi sâu** (người dùng chèn thêm 15-30 dòng banner/ghi chú ở đầu sheet). | Parser truyền thống cố định dòng 1-5 sẽ đọc ra rác hoặc crash. | Mở rộng biên quét Dynamic Header lên 35 dòng; lọc dòng STT đơn độc `['9']`, `['18']`. | **PASSED** |
| **5** | Ngữ nghĩa CLI | **Đứt gãy token khi kịch bản dài (>200 bước)** do trần `max_tokens=4096`. | Kịch bản bị cắt ngang ở bước 34, làm sót lệnh rollback hoặc lệnh bật lại uplink. | Tăng trần LLM lên `8192` tokens; bổ sung bộ vệ sinh `execute_steps` hàn gắn bước cụt. | **PASSED** |
| **6** | Ngữ nghĩa CLI | **Regex IP bị cụt octet**: Regex `10.\d.\d` cũ chỉ lấy 3 octet (`10.60.59` thay vì `10.60.59.35`). | Đánh giá sai địa chỉ IP quản trị của Switch/Router. | Cập nhật Regex chuẩn 4-octet IPv4 `\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b`. | **PASSED** |
| **7** | Ngữ nghĩa CLI | **Lệnh đa cấp (multi-level config)**: Sub-interface, route-map bị ngắt dòng trong cell. | Lệnh rollback không hoàn chỉnh, kỹ sư gõ thiếu ngữ cảnh `exit` hoặc `commit`. | Ghép cell an toàn, bảo toàn cú pháp phân tách bằng dấu chấm phẩy `;`. | **PASSED** |
| **8** | Ảo giác LLM | **Ảo giác Lãnh đạo phòng duyệt (Approver Hallucination)** khi prompt mớm tên mẫu (`taind5`). | Hệ thống tự bịa ra người duyệt khi MOP để trống, vi phạm nghiêm trọng tính pháp lý. | Xóa bỏ bias trong prompt, ép trả về `null` nếu trống; `approver_lead: Optional[str] = None`. | **PASSED** |
| **9** | Ảo giác LLM | **Template Placeholder bị bỏ quên chưa điền biến** (`<IP_GATEWAY>`, `[vlan-id]`, `x.x.x.x`, `TODO`). | Bắn lệnh lỗi lên thiết bị Core làm crash session hoặc sai routing. | Regex độc lập `PLACEHOLDER_PATTERN`; tự động nâng rủi ro lên `R1_VERY_HIGH` (Ban TGĐ duyệt). | **PASSED** |
| **10** | Ảo giác LLM | **Thiếu bước Tiền kiểm (Pre-check) & Hậu kiểm (Post-check)** trước/sau tác động. | Không có baseline để đối chiếu khi có sự cố, không biết mạng đã ổn định chưa. | Phân loại `PRE_CHECK`/`POST_CHECK`; nếu thiếu, tự động nâng rủi ro lên `R1_VERY_HIGH`. | **PASSED** |
| **11** | Quy định 1703 | **Bỏ quên Khung giờ giới nghiêm thực tế (Curfew Violations)** do dùng giờ giả lập. | Lọt các CR tác động ngoài khung giờ vàng (01h30 - 03h30) mà không bị chặn. | Bóc tách `planned_start_time`/`planned_end_time` thực tế, tính toán T1/T3 chuẩn xác đưa vào Rule Engine. | **PASSED** |
| **12** | Quy định 1703 | **Reboot thiết bị ban ngày mà không cô lập tải (Bypass RULE-GEN-03)**. | Gây gián đoạn dịch vụ trực tiếp cho khách hàng trong giờ cao điểm ban ngày. | Ràng buộc `is_isolated_no_load = has_isolation_before_reboot if has_reboot else True`; Engine tự động `REJECTED`. | **PASSED** |

---

## 6. Tiêu Chí Đánh Giá Đối Xứng Ngữ Nghĩa Rollback (Semantic Rollback Principle)

> [!IMPORTANT]
> **Đặc thù mạng IP Viettel:** Lệnh Rollback thường ngắn hơn kịch bản Execute rất nhiều. Một cấu hình tạo mới VRF, BGP neighbor hay VLAN có thể mất hàng chục dòng lệnh, nhưng lệnh hủy bỏ (Rollback) chỉ cần đúng 1 dòng lệnh cấp cha (e.g. `no vrf definition <NAME>` hoặc `no interface <PORT>`).

Vì vậy, hệ thống **không áp dụng tỷ lệ đếm dòng ngây thơ (line-count ratio)** `len(rollback) / len(execute)` mà đánh giá đối xứng dựa trên **3 trụ cột ngữ nghĩa**:
1. **Parent Object Teardown Coverage:** Kiểm tra xem các đối tượng cấu hình cha (VRF, BGP Peer-group, Interface, Policy-map, Service-instance) tạo mới trong Execute có lệnh phủ định tương ứng (`no ...` trên Cisco/Huawei, `delete ...` trên Juniper) trong Rollback hay không.
2. **Read-only / Verification Exclusion:** Tự động loại trừ các lệnh `show`, `display`, `ping`, `traceroute` khỏi tập lệnh cần hoàn trả.
3. **Rollback SLA & Curfew Compliance:** Ước lượng thời lượng rollback để đảm bảo hoàn trả xong trước mốc giới nghiêm T3 (thường là 04h30) theo đúng Quyết định 1703/QĐ-VTNet.

---

## 7. Kết Quả Benchmark 13 File MOP Thực Tế (Parser Audit 22/09/2026)

Hệ thống đã triển khai script benchmark tự động [`scripts/test_all_mock_parsers.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/scripts/test_all_mock_parsers.py) trên 13 file MOP chuẩn (`VNM.BO...xlsx`), xuất chi tiết tại [`docs/parser_audit_results_2026.json`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/docs/parser_audit_results_2026.json).

* **Tỷ lệ nhận diện Sheet thành công:** **13/13 (100%)**
* **Số dòng lệnh CLI trích xuất:** Trung bình **15 - 45 lệnh/MOP**, không xảy ra crash hay mất dữ liệu.
* **Bài học kinh nghiệm thực tiễn (Gotcha):**
  - Parser cấu trúc tĩnh (`MOPParser` trong `app/mop/parser.py`) bị lỗi đọc chuỗi tiêu đề (`"Khu vực phục vụ"`) làm hostname trên các sheet có header gộp ô (merged cells).
  - Module tăng cường [`app/parsers/bo_ip_extractor.py`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/app/parsers/bo_ip_extractor.py) giải quyết triệt để nhờ thuật toán `get_cell_value_merged_safe()` và Dynamic Header Scan (quét linh hoạt 35 dòng).

---

## 8. Sơ Đồ Kiến Trúc Hệ Thống Chuẩn Hóa 2026

Kiến trúc toàn diện bao quát 7 pipeline (5 lõi + 2 mở rộng Enterprise) và hòa nhập mã nguồn giữa nhánh Codex (Cloud Impact Lab) và Antigravity (BO IP AutoCAB) được chuẩn hóa tại:
* Ảnh kiến trúc: [`docs/images/autocab_architecture_schema_2026.png`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/docs/images/autocab_architecture_schema_2026.png)
* Báo cáo phân tích chuyên sâu: [`docs/AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/docs/AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md)
* Tài liệu tổng quan dự án: [`README.md`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/README.md)

---

## 9. Nhật Ký Tiến Độ (Changelog)

| Thời gian | Nội dung công việc đã hoàn thành | Kết quả kiểm thử / Minh chứng |
| :---: | :--- | :--- |
| **16/09/2026 11:00** | Nghiên cứu hồ sơ gốc `PYC_Giai phap ho tro CAB` và 17 bộ kịch bản MOP trong `BO_IP/`. | Hoàn thành phân loại 2 Archetype: VIPA vs Manual. |
| **16/09/2026 11:45** | Chạy benchmark parser rule-based thuần túy trên 12 file MOP Manual. | Parser cố định chỉ đạt **50%** do lệch cấu trúc bảng. Đề xuất mô hình Hybrid. |
| **16/09/2026 14:20** | Cấu hình và kiểm tra kết nối tới Modal Endpoint `DeepSeek-V4.1-Flash`. | HTTP 200 OK. Phản hồi mượt mà. |
| **16/09/2026 15:10** | Xây dựng `bo_ip_models.py`, `bo_ip_extractor.py`, `test_bo_ip_extractor.py`. | **3/3 Passed**, kiểm thử hồi quy QĐ 1703 **31/31 Passed**. |
| **16/09/2026 15:35** | Bổ sung bóc tách toàn diện tất cả các sheet (`Affected Nodes`, `Tools`, `Executors`, `Materials`, `KPI`). | **4/4 Passed** trên `test_bo_ip_extractor.py`. |
| **16/09/2026 15:52** | Tạo tài liệu Source of Truth (`BO_IP_CAB_TRACKING_AND_SOURCE_OF_TRUTH.md`). | Khởi tạo tài liệu sống theo dõi toàn bộ dự án. |
| **16/09/2026 16:30** | **Chaos QA Audit & Gia Cố 12 Edge Cases Toàn Diện**: Merged cells safe resolver, Unicode NFKC, mã lỗi Excel, Regex 4-octet IPv4, chống token cutoff, regex phát hiện placeholder. | **9/9 Passed** (`test_bo_ip_extractor.py`), **31/31 Passed** (`test_cab_deterministic_engine.py`) -> **40/40 Tests PASSED (100%)**. |
| **21/09/2026** | Thiết kế và kết xuất Sơ đồ Kiến trúc Chuẩn Hóa AutoCAB 2026 (`autocab_architecture_schema_2026.png`). Đồng bộ 7 pipeline. | Báo cáo kiến trúc [`AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md`](file:///home/tu/Documents/AutoCAB/cloud-impact-lab/docs/AUTOCAB_ARCHITECTURE_PROGRESS_2026-09-21.md). |
| **22/09/2026** | Viết benchmark tự động `scripts/test_all_mock_parsers.py`, rà soát 13 file MOP mẫu. Chuẩn hóa nguyên tắc Semantic Rollback Symmetry. | Commit `ed0a9ec`, báo cáo `docs/parser_audit_results_2026.json`. |
| **22/09/2026** | Đại tu `README.md` với sơ đồ kiến trúc 2026, bản đồ pipeline, hướng dẫn demo trực tiếp (FastAPI :8000, Neo4j :7474). | Commit `0a44ab2`. |
| **23/09/2026** | Đồng bộ toàn diện Source of Truth lên phiên bản `1.2.0-unified`. | Kiểm tra môi trường Docker Compose hoạt động ổn định. |

---

## 10. Lộ Trình Kế Tiếp (Next Steps Backlog)

- [x] **Chuẩn hóa kiến trúc và mô hình dữ liệu lõi**: Hoàn thành `BOIPNormalizedCR` và bộ bóc tách OpenPyXL + Dynamic Header Scan.
- [x] **Xác lập nguyên tắc đối xứng Rollback ngữ nghĩa**: Định nghĩa 3 tiêu chí thay thế tỷ lệ đếm dòng thô sơ.
- [ ] **Giai đoạn 2: Bộ Rule-Based Thẩm Định Chuyên Biệt BO IP**
  - [ ] Tạo file `data/cab_rules_bo_ip.json` (mã hóa các luật Khung giờ vàng 01h30/03h30, Cô lập trước reboot, Tỷ lệ chồng chéo < 10%).
  - [ ] Tích hợp logic đánh giá trực tiếp đối tượng `BOIPNormalizedCR` vào `cab_deterministic_engine.py`.
- [ ] **Giai đoạn 3: Module Bóc Tách CR VIPA**
  - [ ] Xây dựng `vipa_extractor.py` bóc tách file kịch bản `SR_VN_...xlsx` và package `.zip`.
  - [ ] Đối chiếu danh mục tham số tự động.
- [ ] **Giai đoạn 4: REST API & Giao Diện Thẩm Định Trực Tiếp**
  - [ ] Xây dựng endpoint `POST /api/v1/cab/bo-ip/evaluate-manual` nhận upload MOP + GUIDE.
  - [ ] Trả về Báo cáo thẩm định CAB kèm checklist đạt/không đạt chuẩn VTNet trên Cytoscape Web UI.
