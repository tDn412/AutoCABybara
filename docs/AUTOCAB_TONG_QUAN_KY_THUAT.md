# AutoCAB — Tổng quan kỹ thuật, phương pháp và tiêu chí đánh giá

> Tài liệu tự học lại hệ thống. Viết theo code hiện tại (ENGINE_VERSION `2026.10.16.1`, 16/10/2026).
> Đề tài: *Retrieval-Augmented Change Review and Topology-Aware Risk Assessment for Hyperscale Networks*.

---

## 1. Hệ thống làm gì (một đoạn)

Mỗi CR (Change Request) mạng IP gồm thông tin trên GNOC + hồ sơ đính kèm (MOP Excel, Guide/Checklist/Formtest Word).
AutoCAB **kéo CR**, **bóc tách hồ sơ**, rồi chấm qua nhiều "cổng":

1. **Kiểm tra MOP bằng code** (lint, thiếu rollback/kiểm tra, lệnh nguy hiểm, cú pháp theo hãng).
2. **Đối soát QĐ 1703** bằng **bộ luật deterministic** trên dữ kiện có nguồn.
3. **Ảnh hưởng mạng (blast radius)** trên tô-pô DCIM + **trùng lịch** với CR khác.
4. **LLM** rà soát từng đầu việc, tóm tắt 5W1H, chat hỏi đáp — **luôn phải trích nguồn**, trích sai thì bị loại.

Nguyên tắc cốt lõi: **luật và dữ liệu nguồn quyết định đạt/không đạt; LLM chỉ gợi ý; BO là người phê duyệt.**

---

## 2. Công nghệ (technology stack)

| Lớp | Công nghệ | Ghi chú |
|---|---|---|
| Backend | Python 3.12, FastAPI 0.116, Uvicorn | `cloud-impact-lab/app/main.py` |
| Kiểu dữ liệu | Pydantic v2 | mọi endpoint có `response_model` |
| Lưu trữ | SQLite (`data/autocab.db`, `data/advisor.db`), raw SQL | không ORM |
| Đọc hồ sơ | openpyxl (MOP .xlsx), python-docx (Guide .docx) | `app/compat/bo_parser.py`, `app/parsers/` |
| LLM | GLM-5.2 qua gateway nội bộ, giao thức OpenAI-compatible | `app/llm/gateway.py` (retry, stream, giới hạn đồng thời, tool calling) |
| Truy hồi (RAG) | **BM25 tự viết**, gấp dấu tiếng Việt | `app/knowledge/index.py`; chưa dùng embedding vì gateway không có endpoint embedding |
| Đồ thị tô-pô | Đồ thị trong bộ nhớ (dict Python) từ DCIM mock | `app/connectors/dcim.py`; Neo4j chỉ còn ở "topology lab" (tuỳ chọn) |
| Realtime | Server-Sent Events (SSE) | bản đồ tác động `/api/impact-map/stream`, chat `/api/chat/stream` |
| Giao thức tích hợp | MCP (JSON-RPC 2.0 qua HTTP) | `/api/mcp/autocab`, `/api/mcp/vipa` |
| Frontend | Vanilla JS + CSS, Cytoscape.js | `app/static/cab/` (CAB Studio), `app/static/dashboard/` (chat Tổng quan) |
| Kiểm thử | pytest (535 test), node test (*.cjs) | `.venv/bin/pytest tests/ -q` |

**Vì sao không dùng Neo4j cho bản chính:** tô-pô cần cho thẩm định nhỏ (vài trăm–vài nghìn node/khu vực), truy vấn
là lan truyền theo phụ thuộc → đồ thị trong bộ nhớ đủ nhanh (~0,1 s tính lại toàn bản đồ). Hướng mở rộng cho mạng
hàng chục nghìn thiết bị: PostgreSQL làm nguồn sự thật + rustworkx (đồ thị trong bộ nhớ) + Batfish (mô phỏng
cấu hình/định tuyến); Neo4j chỉ làm bản sao chỉ-đọc để khám phá.

---

## 3. Kiến trúc mã nguồn

```
GNOC ─┐      ┌─ app/compat/gnoc_source.py      (mock: compat/fixtures/gnoc_api_mock.json)
DCIM ─┼─►  app/connectors/  dcim.py, dcim_live.py (mock: connectors/fixtures/dcim_mock.json)
Lịch ─┤                     schedule.py          (lịch CR từ GNOC mock)
VIPA ─┘                     vipa.py              (chỉ lệnh đọc), netchat.py (stub 501)
          │
          ▼
   app/context/cr_context.py   CRContext: GNOC + MOP (kịch bản → đầu việc → bước, có ô nguồn) + Guide
          │
          ▼
   app/capabilities/           MỖI CHỨC NĂNG = 1 MODULE + 1 dòng trong registry.py
     overview.py        tổng quan + QĐ 1703 + đối chiếu GNOC–MOP–Guide
     blast_radius.py    ảnh hưởng mạng
     scenario_review.py rà soát kịch bản (code + LLM)
     impact_map.py      bản đồ mọi CR theo đêm
     registry.py        → tự sinh: REST API, tool cho chat, tool MCP
          │
          ├─► app/chat/service.py     vòng tool-calling + kiểm chứng trích dẫn (chat theo CR)
          ├─► app/chat/workspace.py   chat Tổng quan trên mọi CR
          ├─► app/channels/mcp.py     MCP cho hệ thống khác
          └─► app/static/             giao diện
```

Ngoài ra pipeline "job AutoCAB" cũ hơn ở `app/advisor/service.py` chạy tuần tự các cổng
`POLICY → CAB_RULES → LINT → LLM → IMPACT → COORDINATION → AI_REVIEW` và lưu kết quả có phiên bản.

Mỗi nguồn ngoài **bật/tắt bằng `AUTOCAB_<TÊN>_SOURCE=off`**; khi có API thật chỉ thay connector.

---

## 4. Phương pháp

### 4.1 Bóc tách hồ sơ CR
- MOP Excel được đọc thành **kịch bản → đầu việc (unit) → bước**; mỗi bước giữ `phase`
  (`before` / `change` / `after` / `rollback`), node, IP, lệnh, kết quả mong đợi và **ô nguồn** (vd `Execute!E58`).
- Đầu việc được phân loại: PRECHECK, POSTCHECK, NODE_GROUP (tác động).
- Mô tả GNOC được cắt theo mẫu 6 mục (5W1H: What/Why/Where/When/Who/How) — `app/cr/brief.py`.
- Kết quả parse cache theo revision file (kích thước + mtime) — `app/cr/detail.py`.

### 4.2 Chấm QĐ 1703 (deterministic, không dùng LLM)
- Văn bản QĐ 1703 đã số hoá thành bộ luật (`data/cab_rules_1703.yaml/json`,
  `app/rules/cab_deterministic_engine.py`).
- **Dữ kiện đầu vào** được gom từ nhiều nguồn, mỗi dữ kiện nhớ nguồn của nó:
  - GNOC: mốc T0–T3, lần đầu / đã LAB, Mục 9–13 (safeguards), mức rủi ro, số thuê bao…
  - DCIM: node thuộc cặp HA nào, số node cùng loại trong khu vực, số node tác động đồng thời.
  - VIPA: đã từng switchover chưa.
  - BO xác nhận tay (nếu có) — ghi đè.
- Mỗi nhóm trả 1 trạng thái: **Đạt / Vi phạm / Cần BO trả lời (thiếu dữ kiện) / Không áp dụng**.
- Vì là luật nên **chạy lại bao nhiêu lần cũng cùng kết quả**, kiểm toán được.

### 4.3 Blast radius (Topology-Aware Risk Assessment)
1. **Suy loại tác động từ lệnh** (`app/mop/command_risk.py`, regex theo hãng):
   `READ_ONLY`, `CONTEXT`, `REBOOT`, `DESTRUCTIVE`, `SERVICE_IMPACT`, `CONFIG`, `UNCLASSIFIED`.
   Ánh xạ sang hiệu ứng trên node (gắn nhãn INFERRED, kèm ô MOP làm bằng chứng):

   | Lớp lệnh | Hiệu ứng | Ý nghĩa |
   |---|---|---|
   | REBOOT, DESTRUCTIVE | NODE_UNAVAILABLE | Node mất dịch vụ |
   | SERVICE_IMPACT (shutdown, clear…) | SERVICE_DEGRADATION | Có thể gián đoạn |
   | CONFIG, UNCLASSIFIED | CONFIG_CHANGE | Rủi ro nếu cấu hình sai |
   | READ_ONLY | OBSERVABILITY_ONLY | Chỉ đọc, bỏ qua |

2. **Khớp node MOP với DCIM**: theo tên, nếu lệch thì theo IP (→ cảnh báo lệch tên), không thấy → "không có trên DCIM".
3. **Lan truyền theo "khe" provider**: dịch vụ phụ thuộc thiết bị; **một cặp HA = một khe** — khe chỉ mất khi *mọi*
   thành viên bị tác động gây gián đoạn (hoặc thành viên còn lại đang DOWN theo NMS). Lan tiếp dịch vụ → dịch vụ → khách hàng.
4. **Kết quả**: danh sách node, dịch vụ/khách hàng bị ảnh hưởng (có độ sâu, đường đi `via`), dịch vụ "còn dự phòng gánh", cảnh báo.
5. Dữ kiện HA / số node khu vực được **đưa ngược vào luật QĐ 1703** (nhóm HA, CONCURRENCY).

### 4.4 Trùng lịch (coordination)
`app/advisor/coordination.py`: so khung giờ CR với lịch các CR khác (GNOC); trùng giờ **và** cùng chạm thiết bị/dịch vụ → cảnh báo `SCHEDULE_CONFLICT`.

### 4.5 Rà soát kịch bản (code + LLM có kiểm chứng)
`app/capabilities/scenario_review.py`, prompt `scenario-review/2`.
1. **Lớp code** cho mỗi đầu việc: thiếu kiểm tra trước/sau, thiếu rollback, rollback quá ngắn, không có lệnh thay đổi, còn placeholder, lệnh nguy hiểm.
2. **Lớp LLM**: gửi tối đa 140 bước (đánh số S1…), danh sách phát hiện của code (để không lặp), hãng thiết bị, và
   `SHARED_CHECKS` (các node đã có kiểm tra chung của kịch bản — để LLM không báo thiếu sai).
   LLM trả JSON: `verdict` (OK / CAN_SUA / THIEU_THONG_TIN) + tối đa 8 `issues` loại
   `COMPLETENESS | FIT | SYNTAX | RISK`, mức `HIGH | MEDIUM | LOW`.
3. **Kiểm chứng**: mỗi issue phải có `ref` là bước có thật **và** `quote` chép nguyên văn từ lệnh/kết quả của bước đó
   (trừ issue "thiếu bước"). Sai → loại. Issue mâu thuẫn dữ liệu MOP (vd báo thiếu rollback trong khi có) → loại (`filter_contradicted`).
4. Kết quả lưu cache theo (đầu việc, hash input, prompt version, model) — `app/storage/llm_cache.py`; chạy sẵn trước giờ thẩm định.

### 4.6 Tóm tắt 5W1H
`app/cr/brief.py` cắt mục và **kiểm tra chéo bằng code** (thời gian trong mô tả vs khung CR, mức ảnh hưởng chữ vs cờ GNOC,
node trong mục Where vs node trong MOP…). `app/cr/general_info.py` cho LLM rút gọn; mỗi câu phải trích nguồn của chính mục đó.

### 4.7 RAG + Chat có công cụ (Retrieval-Augmented Change Review)
- **Chỉ mục**: mỗi đoạn văn có `ref` chính xác:
  - GNOC: `GNOC:thông tin CR`, `GNOC:mô tả/when`, `GNOC:node tác động`
  - MOP: nhóm 12 bước, ref ô đầu (`MOP:Execute!E42`), trong đoạn có ref từng ô
  - Guide: `GUIDE:<tên trường>`
  - QĐ 1703: cắt theo heading/≤1200 ký tự, ref dải dòng `QĐ1703:L120-140`
  - Chat Tổng quan: thêm tiền tố 6 số cuối CR, vd `603307/GNOC:mô tả/when`
- **Xếp hạng**: BM25 (k1=1.2, b=0.75), token hoá bỏ dấu (`đ→d`).
- **Agent**: LLM được cấp danh sách công cụ (OpenAI function calling), tự quyết định gọi gì, tối đa **5 vòng**:

  | Công cụ | Nguồn | Phạm vi |
  |---|---|---|
  | `get_cr_overview` | AutoCAB | thông tin CR, đầu việc, 10 nhóm QĐ 1703 |
  | `get_blast_radius` | DCIM | node, dịch vụ ảnh hưởng, cảnh báo |
  | `get_scenario_review` | AutoCAB | kết quả rà soát từng đầu việc |
  | `get_mop_steps` | MOP | bước của 1 đầu việc (lọc pha/node) |
  | `search_documents` / `search_knowledge` | hồ sơ + QĐ 1703 | BM25 |
  | `list_crs`, `find_crs_by_device` | AutoCAB | chỉ chat Tổng quan |
  | `vipa_get_node_info`, `vipa_run_show`, `vipa_get_running_config`, `vipa_get_last_backup` | VIPA (mô phỏng) | chỉ đọc |

- **Kiểm chứng trích dẫn**: mọi `[mã]` trong câu trả lời được so với tập ref mà công cụ đã trả về trong lượt đó.
  Có → xanh "đã xác minh"; không → đỏ "chưa xác minh". Chữ trong ngoặc không giống mã nguồn (vd `[Manual]`) không bị tính.
- **An toàn**: công cụ chỉ đọc, prompt cấm đề xuất lệnh thay đổi và cấm phê duyệt thay BO; nội dung tài liệu được coi là dữ liệu, không phải chỉ dẫn.

### 4.8 Bản đồ tác động
`app/capabilities/impact_map.py`: mọi CR có lịch, nhóm theo đêm, hiệu ứng node cache theo (CR, revision); khi DCIM/NMS
đổi (mô phỏng: node DOWN, thêm thiết bị) chỉ tính lại phần lan truyền rẻ rồi đẩy qua SSE. Hiển thị bằng Cytoscape.

### 4.9 Phiên bản và shadow mode
- `ENGINE_VERSION` (`app/advisor/versions.py`) phải tăng khi đổi logic/prompt/parse; kết quả cũ thành *stale*.
- Quyết định của BO lưu kèm `machine_at_decision` → `GET /api/shadow-report` so máy với người (dùng cho đánh giá tuần sau).

---

## 5. Tiêu chí đánh giá

### 5.1 10 nhóm tiêu chí QĐ 1703

| Nhóm | Tên | Luật tiêu biểu (rule_id) |
|---|---|---|
| TIME_SEQUENCE | Tiến trình thời gian T0–T3 | `RULE-TIME-SEQ-01`: bắt buộc T0 ≤ T1 < T2 < T3 (chặn) |
| DAYTIME | Giới hạn tác động ban ngày | `RULE-TIME-CORE-HIGH`, `RULE-TIME-IT-CRITICAL`, `RULE-TIME-TV-REBOOT`, `RULE-ELECTRO-POWER-NIGHT` |
| DOMAIN_WINDOW | Khung giờ theo mảng | `RULE-IP-PE-JUNIPER-2G`, `RULE-TIME-OCS-MAINTENANCE`, `RULE-VENDOR-NOKIA-BSC`, `RULE-TIME-CORE-REHEARSAL` |
| BILLING | Ngày chặn cắt cước | `RULE-BLACKOUT-BILLING` (+ cảnh báo sát ngày) |
| CONCURRENCY | Tỷ lệ tác động đồng thời | `RULE-CONCURRENCY-AGG-CT`, `…-WIRELESS-BSC`: số node đồng thời phải **< 10 %** số node khu vực |
| HA | Cặp dự phòng Active/Standby | `RULE-GEN-01-PAIR`: **Quy tắc 1 Node** — cấm tác động cả 2 node cùng lúc; `RULE-GEN-01-SWITCHOVER`: phải switchover kiểm tra dự phòng |
| PILOT | Thử nghiệm lần đầu & quy mô | `RULE-GEN-02`: lần đầu phải có LAB; `RULE-CORE-FIRST-SCALE`: Core lần đầu ≤ 1 triệu TB; `RULE-SCALE-RISK-LEVEL`: Core/>1 triệu TB phải mức rủi ro ≥ 3 |
| ROLLBACK | SLA rollback | `RULE-ROLLBACK-OCS-RATING`, `RULE-ROLLBACK-BANKPLUS` |
| SAFEGUARDS | Kiểm soát cốt lõi (Mục 9–13) | `RULE-CORE-UCTT-WO`, `RULE-CORE-SIZING-DOC`, `RULE-CORE-ECAB-CONTACT` |
| OCS_CHECKLIST | Checklist OCS Mục 6.1 | `RULE-OCS-6.1-*` |

Mỗi vi phạm có `severity`, `evidence` (giá trị thực tế) và `regulatory_ref` (điều khoản).

### 5.2 Cảnh báo blast radius

| Mã | Mức | Khi nào |
|---|---|---|
| `SPOF_DISRUPTIVE` | HIGH | Node không có dự phòng bị tác động gây gián đoạn |
| `HA_BOTH_DISRUPTED` | HIGH | Cả 2 node một cặp HA bị tác động gây gián đoạn trong cùng CR |
| `PEER_DOWN` | HIGH | Node dự phòng đang DOWN theo NMS → không còn đường dự phòng |
| `CRITICAL_SERVICE` | HIGH | Dịch vụ quan trọng có thể gián đoạn |
| `SCHEDULE_CONFLICT` | HIGH | Trùng giờ với CR khác và cùng ảnh hưởng dịch vụ |
| `HA_BOTH_CONFIGURED` | MEDIUM | Đổi cấu hình cả 2 node của cặp HA (nên làm tuần tự) |
| `NAME_MISMATCH` | MEDIUM | Tên node trong MOP khác DCIM, chỉ khớp được theo IP |
| `NODE_NOT_IN_INVENTORY` | MEDIUM | Node không có trên DCIM |
| `UNVERIFIED_DEPENDENCY` | MEDIUM | Đường ảnh hưởng đi qua liên kết chưa xác minh |
| `LARGE_SCOPE` | MEDIUM | Phạm vi tác động lớn |

### 5.3 Kiểm tra MOP bằng code
- **Rà soát kịch bản**: `MISSING_PRECHECK`, `MISSING_POSTCHECK`, `MISSING_ROLLBACK`, `ROLLBACK_SHORT`, `NO_CHANGE_COMMAND`, `PLACEHOLDER`, `RISKY_COMMAND`.
- **Linter** (`app/mop/linter.py`): lệnh nguy hiểm (`rm -rf /`, `dd` vào ổ thô, flush firewall, reboot ngay, SQL UPDATE/DELETE không WHERE),
  cú pháp hỏng (ngoặc/nháy không cân, `\` thừa khoảng trắng), `shutdown` không có ngữ cảnh interface, placeholder chưa điền,
  thiếu post-check, thiếu rollback, rollback không đảo ngược đúng (portdisable↔portenable, stop↔start, shutdown↔no shutdown).
- **Nhận diện hãng**: cú pháp lệnh phải khớp hãng thiết bị trong DCIM (Cisco/Juniper/Huawei…).

### 5.4 Đối chiếu chéo GNOC – MOP – Guide
`GNOC_NODE_NOT_IN_MOP`, `MOP_NODE_NOT_IN_GNOC`, `MISSING_ATTACHMENT`, `GUIDE_TASK_COUNT` (số bước Guide vs số đầu việc);
tóm tắt 5W1H: `MISSING_SECTION`, `WHEN_TEXT_VS_CR_WINDOW`, `EXEC_OUTSIDE_CR_WINDOW`, `IMPACT_TEXT_VS_LEVEL`,
`IMPACT_TEXT_VS_FLAG`, `WHY_DIRECTIVE_ONLY`, `WHERE_NODE_NOT_IN_MOP`, `MOP_NODE_NOT_IN_WHERE`.

### 5.5 Trạng thái và màu trên giao diện
- Bước stepper / nhóm: **xanh** Đạt · **đỏ** Lỗi chặn/vi phạm · **vàng** Cảnh báo · **chàm** Cần BO trả lời.
- Hàng đợi CR (`/queue`): `BLOCKED` (Lỗi nghiêm trọng), `INCOMPLETE` (Thiếu dữ liệu), `STALE` (Cần chạy lại vì đổi phiên bản),
  `NOT_EVALUATED`, `RUNNING`, `JOB_FAILED`, `READY` (Sẵn sàng quyết định).
- Mỗi cổng: `COMPLETE`, `PARTIAL`, `NOT_EVALUABLE`, `FAILED`, `DISABLED`.

---

## 6. Đánh giá chính hệ thống (cách đo)

| Chỉ số | Hiện có | Cách đo |
|---|---|---|
| Tỉ lệ CR chấm đủ QĐ 1703 không cần hỏi BO | **10/15** | đếm CR không còn nhóm "Cần BO trả lời" |
| Đầu việc được rà soát tự động | **121** | tổng đầu việc 15 CR |
| Độ trễ dựng tổng quan + QĐ 1703 | **~1,5 s/CR** | không LLM |
| Độ trễ chat | 40 s – 4 phút | phụ thuộc gateway LLM (40–140 s/lượt) |
| Tỉ lệ trích dẫn xác minh được | 100 % trên các câu đã thử | cờ `verified` |
| Kiểm thử tự động | **535 passed** | pytest |
| **Precision / recall so với BO** | *chưa có* | cần tập nhãn — dùng shadow mode (`/api/shadow-report`) |

Các ca khó được cài có chủ đích trong mock để kiểm tra: cặp HA bị tác động cả hai (594869, 404408), SPOF reload
(FAIL_02, 48.321 KH), lần đầu chưa LAB (607719, 588913), trùng lịch (603307 ↔ 607719), peer DOWN, lệch tên node
(640213), node trùng IP trên DCIM (ca mơ hồ).

---

## 7. Giới hạn hiện tại (phải nói rõ khi báo cáo)

1. **GNOC, DCIM, lịch, VIPA, NMS là dữ liệu mô phỏng** (cùng cấu trúc, sinh bởi `scripts/build_demo_topology.py`); hồ sơ MOP/Guide là 15 CR thật.
2. Suy loại tác động từ lệnh là **heuristic regex** → có thể sai với lệnh lạ (rơi vào `UNCLASSIFIED` → coi như đổi cấu hình).
3. RAG là **lexical (BM25)**, chưa có embedding → yếu với câu hỏi diễn đạt khác từ ngữ văn bản.
4. Chưa có tập nhãn → chưa có precision/recall thực.
5. Gateway LLM chậm/không ổn định; chat lưu lịch sử ở trình duyệt (localStorage).
6. NetChat chỉ là stub (trả 501 tới khi có token).

---

## 8. Tra cứu nhanh

| Muốn xem | Ở đâu |
|---|---|
| Chạy server | `cd cloud-impact-lab && .venv/bin/python -m uvicorn app.main:app --port 8000` |
| Chạy test | `.venv/bin/pytest tests/ -q` |
| Chat Tổng quan | `http://127.0.0.1:8000/` |
| Hàng đợi CR | `/queue` |
| CAB Studio | `/cab/?cr=<ID>&tab=summary|review|nodes` |
| Bản đồ tác động | `/cab/impact-map.html?night=2026-10-24` |
| Sức khoẻ LLM | `GET /api/health/llm` |
| Văn bản QĐ 1703 | `docs/standards/QUY_DINH_CAB_1703_VTNET.md` |
| Bộ luật | `app/rules/cab_deterministic_engine.py`, `data/cab_rules_1703.yaml` |
| Quy ước code cho agent | `AGENTS.md` |
| Nhật ký lỗi | `docs/FAILURE_LOG.md` |
