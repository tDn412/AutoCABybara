# BÁO CÁO TỔNG HỢP TOÀN DIỆN: NGHIÊN CỨU HYPERSCALE, HẠ TẦNG DCIM & KẾ HOẠCH PHÁT TRIỂN HỆ THỐNG AUTOCAB

> **Đơn vị thực hiện:** Nhóm Kỹ sư Nghiên cứu & Phát triển AutoCAB (Cloud Impact Lab)  
> **Phiên bản tài liệu:** v3.0-LTS  
> **Cập nhật lần cuối:** 09/09/2026  
> **Phạm vi ứng dụng:** Trung tâm Vận hành Mạng lưới (NOC), Hội đồng Phê duyệt Thay đổi (CAB/BO), Hạ tầng Đám mây & Viễn thông Nội bộ Viettel.

---

## MỤC LỤC
1. [TỔNG HỢP KẾT QUẢ NGHIÊN CỨU HYPERSCALE (AWS, AZURE, GCP, OCI)](#1-tổng-hợp-kết-quả-nghiên-cứu-hyperscale)
2. [PHÂN TÍCH ĐẶC THÙ HẠ TẦNG DCIM NỘI BỘ & BÀI TOÁN CHURN RATE](#2-phân-tích-đặc-thù-hạ-tầng-dcim-nội-bộ--bài-toán-churn-rate)
3. [NGHIÊN CỨU CÁC TRƯỜNG HỢP BIÊN NGUY HIỂM: STP CHANGE EDGE CASES](#3-nghiên-cứu-các-trường-hợp-biên-nguy-hiểm-stp-change-edge-cases)
4. [TỔNG HỢP TIẾN ĐỘ THIẾT KẾ UI/UX & TÍCH HỢP DASHBOARD GOOGLE STITCH](#4-tổng-hợp-tiến-độ-thiết-kế-uiux--tích-hợp-dashboard-google-stitch)
5. [ĐỀ XUẤT KẾ HOẠCH PHÁT TRIỂN TIẾP THEO (NEXT-PHASE ROADMAP)](#5-đề-xuất-kế-hoạch-phát-triển-tiếp-theo-next-phase-roadmap)

---

## 1. TỔNG HỢP KẾT QUẢ NGHIÊN CỨU HYPERSCALE

Qua khảo sát các hệ thống của AWS, Microsoft Azure, Google Cloud và Oracle Cloud (OCI), xu hướng công nghệ giám sát và đánh giá rủi ro hạ tầng hiện đại (2024–2026) hội tụ vào công thức:

$$\text{Mô hình Đồ thị Phụ thuộc (Property Graph)} + \text{GNN / Causal Discovery} + \text{GenAI / GraphRAG}$$

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│              KIẾN TRÚC PHÂN TÍCH TÁC ĐỘNG TẠI CÁC HYPERSCALER TOÀN CẦU           │
├───────────────────┬──────────────────────────────────────────────────────────────┤
│ AMAZON (AWS)      │ Neptune Graph + GraphStorm (GNN) + Bedrock (GenAI RCA)       │
│                   │ • Dự báo lưu lượng backbone khi bảo trì đường truyền mạng.    │
│                   │ • Giảm thời gian chẩn đoán sự cố (MTTD) từ hàng giờ xuống giây.│
├───────────────────┼──────────────────────────────────────────────────────────────┤
│ MICROSOFT AZURE   │ Service Fabric Hierarchical Health Model + Multi-signal Corr │
│                   │ • Lan truyền trạng thái sức khỏe theo đồ thị thứ bậc.        │
│                   │ • Phát hiện sớm sự cố dây chuyền (Cascading failures).       │
├───────────────────┼──────────────────────────────────────────────────────────────┤
│ GOOGLE CLOUD      │ BigQuery Graph (GQL) + Causal-Graph Network RCA + Twins      │
│                   │ • Bản sao số (Digital Twin) mô phỏng gián đoạn "What-If".    │
│                   │ • Gom cụm cảnh báo an ninh thành câu chuyện sự cố có nghĩa.   │
├───────────────────┼──────────────────────────────────────────────────────────────┤
│ ORACLE (OCI)      │ Graph Event Monitoring + Node Failure Prediction GNN         │
│                   │ • Huấn luyện GNN trên đồ thị sự kiện để tự động nắn ngưỡng.   │
└───────────────────┴──────────────────────────────────────────────────────────────┘
```

### Điểm đột phá về thuật toán: Granger Causality (Nhân quả Granger)
* **Vấn đề "Bão cảnh báo" (Alert Storms):** Khi một switch hoặc DB gặp sự cố, hàng trăm dịch vụ đồng loạt báo động. Phép tương quan (Correlation) thông thường không thể phân biệt đâu là nguyên nhân, đâu là triệu chứng.
* **Giải pháp:** Thuật toán thống kê chuỗi thời gian Granger Causality chứng minh sự kiện $X$ diễn ra trước giúp dự đoán biến động của $Y$, từ đó dựng nên **Đồ thị Nhân quả (Causal Graph)** chỉ thẳng vào nút gốc gây lỗi (Root Cause).

---

## 2. PHÂN TÍCH ĐẶC THÙ HẠ TẦNG DCIM NỘI BỘ & BÀI TOÁN CHURN RATE

Dựa trên dữ liệu thực tế trích xuất từ NetBox CMDB của AutoCAB:
* **Hạ tầng vật lý:** 3 Datacenter Sites (Hà Nội, Đà Nẵng, TP.HCM), 4 Racks, 35 Baremetal Hosts (Dell PowerEdge, HP ProLiant, Cloud Pool).
* **Điện toán ảo:** 122 Virtual Machines (VMs), 168 Service Modules/Instances.
* **Dịch vụ nghiệp vụ (Core Services):** 18 Services (BCCS, Payment Process, SMSGW, Web Thi Online, chuỗi SeedImpact).
* **Lưu trữ & Dữ liệu:** 14 Databases (Oracle RAC 11g/19c, MariaDB, PostgreSQL, Apache Hive), 6 Redis Sentinel Caches.
* **Phụ thuộc & Thay đổi:** 23 Hard/Soft Dependencies, 22 Change Requests (CRs).

### Đánh giá Churn Rate (Tỷ lệ biến động đồ thị):
1. **Dịch vụ nghiệp vụ (Core Services): Churn Rate $\approx 0\%$**
   * Đây là hạ tầng Private Cloud / On-premise nội bộ phục vụ sản xuất kinh doanh viễn thông, **không cho thuê ra ngoài**.
   * Không có hiện tượng Tenant Churn (khách hàng tạo rồi hủy VM liên tục như AWS/Azure).
   * Quan hệ phụ thuộc (Service $\rightarrow$ DB Oracle, Service $\rightarrow$ Redis) là tĩnh và xác định qua cấu hình NetBox.
2. **Nơi duy nhất có biến động (Dynamic Churn):**
   * **Bảo trì máy chủ (CR Execution):** Khi có CR reboot host (ví dụ: `CR-001`, `CR-002`), các VM được Live Migrate sang Host khác $\rightarrow$ cạnh `(VM)-[HOSTED_ON]->(Host)` thay đổi tạm thời.
   * **Số lượng bản sao khả dụng (Quorum Health):** Dịch vụ yêu cầu tối thiểu 2/3 replicas để hoạt động. Hai CR bảo trì 2 host chứa 2 replica chạy cùng lúc sẽ gây vỡ Quorum.
3. **Ý nghĩa với AutoCAB:**
   * Không lo bị "bão hòa cạnh" (40–70% churn rate) làm sập đồ thị.
   * Phương pháp **Đồ thị Xác định (Deterministic Graph) + Luật kiểm tra Quorum** đạt độ chính xác gần như 100%, vượt trội so với các mô hình Machine Learning xác suất đoán mò.

---

## 3. NGHIÊN CỨU CÁC TRƯỜNG HỢP BIÊN NGUY HIỂM: STP CHANGE EDGE CASES

Khi thực hiện CR thay đổi cấu hình mạng hoặc thiết bị chuyển mạch (Switch/Router):

### A. Spanning Tree Protocol (L2 Datacenter Switching)
1. **Root Bridge Hijacking:** Switch mới đưa vào mạng có MAC nhỏ hơn hoặc Priority vô tình thấp hơn Core Switch $\rightarrow$ Toàn bộ L2 hội tụ lại, dồn lưu lượng qua switch biên yếu $\rightarrow$ Nghẽn cổ chai toàn mạng.
2. **Unidirectional Link Failure (Cáp đứt 1 chiều):** Sợi quang hỏng chiều TX, chiều RX còn sáng. Cổng Blocking không nhận được BPDU $\rightarrow$ tự mở sang Forwarding $\rightarrow$ **Tạo Loop L2 vĩnh viễn (Broadcast Storm)** làm sập switch trong vài giây.
3. **Bão TCN & CAM Table Churn:** Access port cắm máy chủ flap liên tục nhưng quên bật `PortFast` $\rightarrow$ Phát TCN BPDU làm toàn bộ switch hạ thời gian lưu MAC từ 300s xuống 15s $\rightarrow$ Unknown Unicast Flooding ngốn sạch băng thông.
4. **Hội tụ chậm 802.1D làm vỡ Quorum Cluster:** Rơi về STP cổ điển khiến thời gian Listening + Learning kéo dài 30–50 giây. Trong khi đó, timeout heartbeat của etcd, MariaDB Galera, Redis Sentinel chỉ từ 5–10 giây $\rightarrow$ **Cụm dịch vụ vỡ Quorum và tự cô lập (Fence node) hàng loạt.**

### B. Signal Transfer Point (Báo hiệu Viễn thông SS7 / SIGTRAN)
1. **Global Title (GT) Routing Loops:** Sai lệch bảng dịch GT khiến bản tin vị trí thuê bao/SMS chuyển tiếp vòng tròn giữa các STP Gateway.
2. **SCTP Multihoming Asymmetric Flap:** Cặp đường truyền dự phòng của giao thức SCTP bị firewall chặn nhầm bản tin Heartbeat khi chuyển mạch.
3. **MTP3 Linkset Buffer Overflow:** Khi cô lập (drain) 1 node STP để bảo trì, lưu lượng chuyển sang node còn lại làm tràn bộ đệm hàng đợi bản tin.

---

## 4. TỔNG HỢP TIẾN ĐỘ THIẾT KẾ UI/UX & TÍCH HỢP DASHBOARD GOOGLE STITCH

Hệ thống đã được hiện đại hóa toàn diện sang **Pure Light Theme** chuẩn Enterprise SaaS, tích hợp trực tiếp kết quả thiết kế từ Google Stitch:

1. **Brand Guidelines Viettel chuẩn xác:**
   * Màu Đỏ Viettel (`#EE0033`): Điểm nhấn thương hiệu, logo VT, nút hành động chính, tab kích hoạt, cảnh báo khẩn.
   * Màu Xanh Công nghệ (`#0B192C`): Sử dụng cho các huy hiệu trạng thái vững chắc.
   * Nền sáng sạch (`#F8F9FA`) và Card trắng (`#FFFFFF`) viền xám mảnh (`#E2E8F0`): Chống mỏi mắt cho kỹ sư trực ca 24/7.
   * Chữ xám than đậm (`#0F172A` / `#1E293B`): Đảm bảo chuẩn tương phản cao WCAG AAA.
2. **Tab 1: Dashboard Giám sát (Overview Console - `/monitoring`):**
   * 4 KPI Cards: Uptime 99.98%, 35 Hosts / 122 VMs, Thanh đo tải CPU 68.4% / RAM 74.2%, 4 CRs chờ CAB.
   * Biểu đồ Băng thông Mạng SVG thời gian thực 24h (Inbound 84.6 Gbps / Outbound 62.1 Gbps) với vạch ngưỡng an toàn 100 Gbps.
   * Biểu đồ tròn Donut phân bổ 2,240 vCPU giữa K8s Microservices (42%), Core BCCS (30%), DB (18%), Redis (10%).
   * Bảng Cảnh báo NOC Feed thời gian thực với bộ lọc mức độ nghiêm trọng (Critical, Warning, Normal).
3. **Tab 2: Quản lý Thành phần DCIM (Component Explorer):**
   * Danh mục phân loại: Services, Hosts, VMs, Databases, Caches, CRs, Sites & Racks.
   * Tìm kiếm tức thì và lọc theo Team sở hữu.
   * **Slide-over Drawer bên phải (Width 620px):** Trượt ra khi bấm vào bất kỳ thành phần nào, hiển thị thông số phần cứng, cam kết SLA, và sơ đồ quan hệ phụ thuộc Topology trực tiếp (`DEPENDS_ON: Hard`, `USES: Soft`).
4. **Đồng bộ hóa trang chủ AutoCAB (`/`):**
   * Chuyển đổi toàn bộ Hàng đợi BO, Phân tích Xung đột, Linter MOP, Hyperscale Lab và đồ thị Cytoscape sang giao diện Sáng đồng nhất.

---

## 5. ĐỀ XUẤT KẾ HOẠCH PHÁT TRIỂN TIẾP THEO (NEXT-PHASE ROADMAP)

Để đưa AutoCAB từ sản phẩm thử nghiệm (Lab Prototype) trở thành **Hệ thống Quản trị Rủi ro Thay đổi Tự động Cấp Tập đoàn (Enterprise Automated CAB Platform)**, đề xuất lộ trình phát triển 4 giai đoạn cụ thể:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LỘ TRÌNH PHÁT TRIỂN HỆ THỐNG AUTOCAB                            │
├───────────────┬────────────────────────────────────────────────────────────────────────┤
│ GIAI ĐOẠN 1   │ NÂNG CẤP ENGINE XUNG ĐỘT QUORUM & STP NETWORK GUARDRAILS              │
│ (Q3 / 2026)   │ • Thuật toán Temporal Overlap phát hiện vỡ Quorum khi xếp lịch bảo trì.│
│               │ • Bộ luật Linter bắt các lỗi STP (Root Guard, PortFast, MLAG pair).    │
├───────────────┼────────────────────────────────────────────────────────────────────────┤
│ GIAI ĐOẠN 2   │ TÍCH HỢP ĐỒ THỊ NHÂN QUẢ (GRANGER CAUSALITY) & TELEMETRY STREAM        │
│ (Q4 / 2026)   │ • Kết nối Prometheus / Kafka để lấy metrics CPU, RAM, Network realtime.│
│               │ • Tự động suy luận nhân quả Granger để phân biệt nguyên nhân & triệu chứng.│
├───────────────┼────────────────────────────────────────────────────────────────────────┤
│ GIAI ĐOẠN 3   │ AGENTIC CAB COPILOT & FORMAL VERIFICATION CHO MOP                      │
│ (Q1 / 2027)   │ • AI Agent tự động rà soát file MOP (Word/PDF), bắt lỗi Smart Quotes.   │
│               │ • Kiểm chứng tính đối xứng giữa lệnh thực thi và lệnh Rollback.        │
├───────────────┼────────────────────────────────────────────────────────────────────────┤
│ GIAI ĐOẠN 4   │ SẢN PHẨM HÓA & TRIỂN KHAI VẬN HÀNH 24/7 (ENTERPRISE PRODUCTION)        │
│ (Q2 / 2027)   │ • Tích hợp NetBox Webhook tự động cập nhật đồ thị khi có thay đổi.     │
│               │ • Đăng nhập tập trung Viettel SSO, phân quyền kỹ sư BO / CAB Lead.    │
└───────────────┴────────────────────────────────────────────────────────────────────────┘
```

### Chi tiết các gói công việc trọng tâm:

#### Trụ cột 1: Lõi Thuật toán & Kiểm chứng Toán học (Formal Logic Engine)
* **Thuật toán Temporal Windowing:** Xây dựng bộ giải xếp lịch tự động dời thời gian (Auto-Stagger Schedule) cho các CR bị trùng tài nguyên, đảm bảo khoảng cách giãn cách tối thiểu 60 phút giữa các node trong cùng cụm HA.
* **Quy tắc STP Guardrail:** Đưa 6 kịch bản rủi ro L2/L3 vào engine kiểm tra điều kiện tiên quyết: Nếu MOP có lệnh can thiệp switch core mà không có bước kiểm tra `portfast` hoặc can thiệp đồng thời vào 2 switch của cặp vPC $\rightarrow$ **Hệ thống tự động từ chối phê duyệt (Hard Block)**.

#### Trụ cột 2: Phân tích Dữ liệu Chuỗi thời gian (AIOps & Granger Causality)
* **Telemetry Ingestion Pipeline:** Xây dựng bộ adapter kết nối Kafka/Prometheus thu thập thông số mạng và độ trễ giao dịch.
* **Causal Graph Engine:** Áp dụng kiểm định Granger trên các đột biến tải để xác định chính xác ảnh hưởng lan truyền theo thời gian thực, hỗ trợ đánh giá rủi ro hồi tố (Post-mortem Analysis).

#### Trụ cột 3: Trợ lý Thẩm định Thông minh (Agentic MOP Copilot)
* **Bộ tiền xử lý MOP chuyên dụng:** Tự động phát hiện các ký tự đặc biệt nguy hiểm (En-dash `--` thành `–`, Smart quotes `“...”`), placeholder chưa điền (`<IP_SWITCH>`, `<PORT>`).
* **Kiểm tra tính đối xứng của Kế hoạch Rollback:** So khớp tự động giữa lệnh thi công và lệnh cứu hộ (ví dụ: tắt cổng nào thì lệnh rollback phải bật đúng cổng đó, tránh tình trạng bất đối xứng).

#### Trụ cột 4: Hạ tầng & Trải nghiệm Người dùng Sản phẩm (Productization)
* **Đồng bộ hóa NetBox Event-Driven:** Thiết lập Webhook từ NetBox CMDB về AutoCAB để đồ thị tri thức luôn phản ánh đúng 100% hiện trạng trung tâm dữ liệu mà không cần chạy batch thủ công.
* **Báo cáo Thẩm định Xuất bản tự động:** Xuất biên bản họp CAB (CAB Minutes) dưới dạng PDF/HTML chuẩn form mẫu quản trị nội bộ chỉ với 1 cú click chuột.
