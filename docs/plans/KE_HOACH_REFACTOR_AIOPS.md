# Kế hoạch đưa AutoCAB lên AIOps platform

Đích: AutoCAB (CAB Studio + chat Tổng quan) chạy như một app của AIOps platform, dựng từ `aiops-app-starter` 0.2.0 theo hướng dẫn `GUIDE_REFACTOR/aiops-guideline/docs/guide/lap-trinh-vien-gon/`, qua được `make check` và `make test-int`, có `HANDOVER.md` đủ 10 mục.

Nguyên tắc: kết quả đánh giá không đổi. Cùng một CR, app mới phải cho cùng `advisory.evaluation` (phát hiện, mức độ, kết luận) như `cloud-impact-lab` ở cùng `ENGINE_VERSION`. Refactor không tăng `ENGINE_VERSION`.

## 1. Hiện trạng (đo ngày 18/11/2026)

| Hạng mục | `cloud-impact-lab` | Starter yêu cầu |
| --- | --- | --- |
| Python | 3.12.3 | 3.13, uv, gói ghim trên Nexus |
| Code backend | 160 file `.py`, ~23.700 dòng; 20 router, 48 GET + 54 POST | `modules/<x>/{router,service,repo,dto,task}.py`, API dưới `/api/v1` |
| Chữ tiếng Việt trong `.py` | 96/160 file có ký tự ngoài ASCII (prompt, câu kết luận, thông điệp luật) | `.py` chỉ ASCII; chữ cho người dùng ở `messages.vi.toml` |
| Database | SQLite (`autocab.db`, `advisor.db`), 29 bảng, `CREATE TABLE IF NOT EXISTS` trong code | PostgreSQL qua `aiops-postgres`, migration SQL đánh số, chỉ tiến |
| File hồ sơ CR | docx/xlsx trên đĩa `data/` | starter không có kho file: cần quyết (xem mục 6) |
| Việc nền | `AdvisorWorker` poll hàng đợi SQLite, `BackgroundTasks`, `ThreadPoolExecutor` | Hatchet task, idempotent theo khoá nghiệp vụ |
| Danh tính, quyền | Không có: ai vào cũng làm được mọi việc | header `x-aiops-*` + OpenFGA, kiểm trong service |
| Lỗi | `HTTPException(detail=...)` | `problem+json`, `urn:aiops:problem:<slug>`, có `source` khi hệ thống ngoài lỗi |
| Frontend | Vanilla JS: CAB ~3.000 dòng JS/HTML, CSS 2.800 dòng, dashboard/chat ~650 dòng, Cytoscape vendored | Vue 3 + TS + `@aiops/brand` 0.1.0, TanStack Query, type sinh từ OpenAPI |
| Hệ thống ngoài | LLM gateway, Neo4j (lab), GNOC/DCIM/VIPA mock, NetChat stub, MCP JSON-RPC | khai trong `HANDOVER.md` mục 7; NetChat qua `aiops-netchat` |
| Biến môi trường | ~100 biến `AUTOCAB_*` + `LLM_*` | mỗi biến một dòng trong `configs/.env.example`, có comment |
| Test | 79 file test, ~460 ca, pytest | unit (không DB) + integration (Postgres, OpenFGA thật); Ruff, basedpyright, vue-tsc |

## 2. Cách làm

- Repo mới: `make init BACKEND=fastapi NAME=autocab DEST=../autocab-app`. Chọn FastAPI vì code hiện tại là FastAPI + Pydantic 2; Django phải viết lại cả lớp dữ liệu sang ORM.
- Chuyển dần từng module, `cloud-impact-lab` vẫn chạy song song cho tới khi app mới qua bộ so khớp (mục 5). Không sửa logic đánh giá trong lúc chuyển; lỗi logic phát hiện được ghi lại, sửa ở `cloud-impact-lab` trước rồi mới chép sang.
- Phần lõi không phụ thuộc HTTP (`advisor/`, `rules/`, `mop/`, `parsers/`, `impact/` phần dùng cho CAB, `cr/brief.py`, `kb/`, `knowledge/`) chép gần nguyên vào `core/` hoặc gói con `autocab/engine/`, chỉ đổi import và tách chữ tiếng Việt. Phần đổi nhiều là router, lưu trữ, việc nền và frontend.
- Ngoài phạm vi: Topology lab (Neo4j, `/topology`, hyperscale, `graph/`, `adapters/`, `samples/`). Đang tắt được bằng `AUTOCAB_LAB_ENABLED`, CAB Studio không dùng. Ghi vào `HANDOVER.md` là chưa đưa lên.

## 3. Ánh xạ module

| Module mới (`modules/`) | Lấy từ | API chính |
| --- | --- | --- |
| `me` (có sẵn) | — | `GET /me` thêm `can_review`, `can_admin` |
| `crs` | `api/cab_crs.py`, `cr/repository.py`, `cr/detail.py`, `intake/`, `api/cab_import.py` | danh sách CR, chi tiết, nhập gói hồ sơ |
| `jobs` | `api/cab_jobs.py`, `advisor/worker.py`, `advisor/evaluation.py` | tạo job, trạng thái, sự kiện, xuất log |
| `reviews` | `api/cab_reviews.py`, shadow mode | quyết định BO, `shadow-report` |
| `ai` | `api/cab_ai.py`, `capabilities/scenario_review.py`, `storage/llm_cache.py` | rà soát kịch bản, ý kiến LLM |
| `brief` | `cr/brief.py`, `cr/general_info.py` | thông tin chung GNOC, tóm tắt 5W1H |
| `capabilities` | `capabilities/registry.py`, `capabilities/*`, `connectors/*` | REST theo registry, giữ nguyên cơ chế 1 module + 1 mục |
| `chat` | `chat/service.py`, `chat/workspace.py` | `POST /chat`, `/chat/stream` (SSE) |
| `kb` | `kb/`, `knowledge/`, `api/cab_kb.py` | phản hồi BO, áp dụng chung, tìm kiếm |
| `mcp` | `channels/mcp.py` | `/mcp/autocab`, `/mcp/vipa` |
| `core/llm.py` | `llm/gateway.py` | giữ nguyên giới hạn đồng thời, stream, idle timeout |

Router mỏng (đọc request → service), service giữ luật và kiểm quyền, repo chứa toàn bộ SQL của module.

## 4. Các giai đoạn

Mỗi giai đoạn kết thúc khi `make check` xanh và test của giai đoạn đó pass.

### GĐ0. Chuẩn bị (2–3 ngày)

- Hỏi đội AIOps các câu ở mục 6; không bắt đầu GĐ3 khi chưa có câu trả lời về kho file và LLM.
- Tạo repo từ starter, chạy trang mẫu, `make check` xanh trên máy.
- Chạy `cloud-impact-lab` trên Python 3.13 (`uv venv -p 3.13`), sửa chỗ vỡ nếu có. Kiểm `python-docx`, `openpyxl`, `numpy` có trên Nexus.
- Dựng bộ so khớp: script xuất `advisory.evaluation` của 13 CR thật (`scripts/measure_pipeline.py`) và 16 CR cấy lỗi (`scripts/benchmark_layers.py`) với LLM tắt, ra JSON chuẩn hoá (bỏ id, thời gian). Đây là "đáp án" cho mọi giai đoạn sau.

Xong khi: có repo `autocab-app` chạy trang mẫu; có file đáp án cho 29 CR.

### GĐ1. Tách chữ tiếng Việt khỏi `.py` (3–5 ngày, làm trên `cloud-impact-lab`)

- Prompt LLM chuyển ra `prompts/*.md` (hoặc `.txt`), nạp lúc chạy; câu kết luận, thông điệp luật QĐ 1703, nhãn bước chuyển ra `messages.vi.toml` theo khoá tiếng Anh.
- Regex, từ khoá nhận dạng tiếng Việt trong parser (tên cột MOP, mục GNOC) đưa vào file dữ liệu `.toml` hoặc viết bằng escape `\uXXXX`. Ưu tiên file dữ liệu vì đọc được.
- Thêm test ASCII giống starter.

Làm ở đây trước, vì tách xong thì phần lõi chép sang repo mới được nguyên vẹn, và so khớp chạy ngay trên code cũ.

Xong khi: 0 file `.py` có ký tự ngoài ASCII; bộ so khớp 29 CR trùng 100% với đáp án; 460 test cũ pass.

### GĐ2. Lõi đánh giá vào repo mới (3–4 ngày)

- Chép `advisor/`, `rules/`, `mop/`, `parsers/`, `cr/brief.py`, `kb/context_features.py`, `knowledge/`, phần CAB của `impact/` và `capabilities/blast_radius.py` vào `src/autocab/engine/`.
- Đổi import sang tuyệt đối (Ruff `ban-relative-imports`), sửa lỗi Ruff và basedpyright. Không đổi hành vi.
- `config.py` đổi sang `pydantic-settings`, mọi biến vào `configs/.env.example`.
- Chép test thuần logic (không HTTP, không DB) vào `tests/unit/`.

Xong khi: unit test lõi pass; chạy lõi trên 29 CR (đọc file từ đĩa) trùng đáp án.

### GĐ3. Lưu trữ PostgreSQL (4–6 ngày)

- Viết migration `0001`… cho 29 bảng hiện tại, gom theo module. Bỏ bảng không còn dùng (kiểm từng bảng bằng grep trước khi bỏ; ví dụ `cr_legacy_id_map`, `schema_migrations` cũ). Thêm `CHECK`/`NOT NULL` theo luật dữ liệu đang kiểm trong code; giờ dùng `timestamptz`.
- Mỗi module một `repo.py` (Protocol + bản Pg), SQL dùng `%(x)s`. Bảng append-only (`kb_verdicts`, `kb_applicability`, `cr_general_info`, `cr_review_events`) chỉ có INSERT.
- File hồ sơ CR lưu theo phương án chọn ở mục 6.
- Script chuyển dữ liệu SQLite → Postgres (một lần, chạy lại được), kèm đếm dòng từng bảng trước/sau.
- Test integration cho mỗi repo; nhớ thêm bảng vào `DROP TABLE` của `empty_db` và tên migration vào `test_migrations_on_empty_schema`.

Xong khi: `make test-int` pass; dữ liệu `data/autocab.db` hiện tại chuyển sang đủ số dòng.

### GĐ4. API, danh tính, phân quyền (5–7 ngày)

- Viết router theo bảng mục 3, prefix `/api/v1`, `operation_id` cho mọi route, `responses=PROBLEM_RESPONSES`. Lỗi đổi sang `Problem.*`; lỗi LLM, GNOC, DCIM trả kèm `source`.
- Model OpenFGA (`authz/model.fga`):
  - `viewer`: mọi người vào được app (xem CR, xem kết quả, chat).
  - `reviewer` (BO): chạy job, nhập thông tin chung, ghi quyết định, phản hồi KB. Gồm `admin`.
  - `admin`: nhập gói hồ sơ, sửa tiêu chí, xoá.
  - Tên nhóm thật cho từng vai hỏi đội AIOps / đơn vị.
- Người ghi quyết định, phản hồi lấy từ `CurrentUser`, không lấy từ body. Dữ liệu cũ không có người ghi thì để `legacy`.
- `/me` trả `can_review`, `can_admin`, `null` khi OpenFGA lỗi.
- Chat SSE: giữ `StreamingResponse`, khai trong OpenAPI dạng `text/event-stream`.
- MCP: giữ JSON-RPC, gọi qua header danh tính như mọi route.
- Test mỗi route: ca 401, ca 403, ca OpenFGA sập (503) cho route ghi; chép các test API cũ sang `make_client()` + `dependency_overrides`.

Xong khi: test API pass; `make openapi` đã chạy; mọi endpoint CAB Studio đang dùng có bản `/api/v1`.

### GĐ5. Việc nền bằng Hatchet (3–4 ngày)

- Job đánh giá thành Hatchet task `autocab_evaluate`. Payload: `cr_id`, `revision`, `identity.to_dict()`. Khoá idempotent: `(cr_id, input_hash, ENGINE_VERSION)`, lưu trong bảng job, dùng lease như mẫu `note_resends`.
- Tiến trình từng bước (`advisory_step_progress`, `advisory_events`) vẫn ghi vào Postgres để frontend poll; worker `check` lại quyền trước khi ghi.
- `ThreadPoolExecutor` cho rà soát AI theo đầu việc giữ trong task, giới hạn bởi `AUTOCAB_LLM_MAX_CONCURRENCY`. Lưu ý giới hạn này tính theo tiến trình; nhiều worker thì giới hạn tổng nhân lên, cần đặt lại hoặc chuyển sang giới hạn của Hatchet.
- Warmup impact map ở `main.py` chuyển thành task chạy một lần lúc worker khởi động.
- Log: một dòng INFO `task_run_finished` mỗi lượt, không ghi nội dung CR.

Xong khi: chạy job qua Hatchet trên 29 CR trùng đáp án; chạy lại cùng job không tạo kết quả trùng.

### GĐ6. Frontend Vue (8–12 ngày)

Trang, theo thứ tự làm:

1. `queue`: danh sách CR (thay `/queue`), trạng thái job.
2. `cr-detail`: 5 bước đánh giá, vấn đề gộp theo nguyên nhân, kết luận, câu hỏi cho BO; nút chạy job và ghi quyết định theo `can_review`.
3. `brief`: dán thông tin GNOC, tóm tắt 5W1H có trích nguồn.
4. `scenario`: rà soát kịch bản theo đầu việc.
5. `chat`: chat Tổng quan với SSE (dùng `fetch` + đọc stream qua base path của client `api`, không viết cứng `/api/v1`), lịch sử localStorage.
6. `impact-map`: Cytoscape. Kiểm gói `cytoscape` có trên Nexus và được ESLint cho phép; chưa có thì ghi vào `HANDOVER.md` và để trang này sau.

Luật: chỉ token và component `@aiops/brand`, không mã màu (bỏ `ac-theme.css`, `saas_theme.css`); đủ 4 trạng thái; nút xoá/trả có icon; ngày giờ qua `formatDateTime`. Test vitest cho mỗi trang và cập nhật `AppLayout.spec.ts`.

Xong khi: BO làm hết một vòng thẩm định trên app mới (nhập CR → chạy job → đọc 5 bước → ghi quyết định) không cần mở CAB Studio cũ; `bundle-check` xanh.

### GĐ7. So khớp, chạy song song, bàn giao (3–5 ngày + thời gian chạy song song)

- Chạy bộ so khớp 29 CR trên app mới, kèm LLM bật, so phần không phụ thuộc LLM.
- Chạy song song với `cloud-impact-lab` trên CR thật một khoảng thời gian (đề xuất 2 tuần), so `shadow-report` hai bên.
- Chuyển `scripts/` cần giữ (benchmark, measure, shadow_report, eval_retrieval, backup) thành lệnh CLI của app (`autocab <lệnh>`) đọc Postgres; script chỉ phục vụ lab bỏ lại.
- Điền `HANDOVER.md`: biến môi trường, hệ thống ngoài (LLM gateway, GNOC, DCIM/NIMS, VIPA, NetChat), bảng vai trò, dữ liệu cá nhân (tên người trong CR, người ghi quyết định), kết quả `make check` và `make test-int`.

Xong khi: so khớp 100% phần deterministic; `make check`, `make test-int` xanh; `HANDOVER.md` đủ 10 mục.

Tổng ước tính: 31–46 ngày công cho một người, chưa tính thời gian chạy song song và thời gian chờ đội AIOps trả lời.

## 5. Kiểm tra xuyên suốt

| Kiểm | Khi nào | Công cụ |
| --- | --- | --- |
| Kết quả đánh giá không đổi | cuối GĐ1, 2, 5, 7 | bộ so khớp 29 CR (GĐ0) |
| Test cũ còn pass | GĐ1 | `.venv/bin/pytest tests/ -q` ở `cloud-impact-lab` |
| Lint, type, OpenAPI, bundle | mọi lần sửa ở repo mới | `make check` |
| SQL, quyền thật | GĐ3 trở đi | `make test-int` |

## 6. Câu hỏi cho đội AIOps (cần trả lời trước GĐ3)

1. **File hồ sơ CR** (docx/xlsx, vài MB mỗi CR, ghi một lần đọc nhiều lần): platform có kho object (S3/MinIO) cho app không? Nếu không, lưu `bytea` trong Postgres có chấp nhận được không?
2. **LLM**: `AGENTS.md` của starter nhắc `aiops-llm` nhưng `pyproject.toml` không có. App dùng `aiops-llm` hay gọi thẳng gateway LLM hiện tại? Có giới hạn đồng thời ở phía platform không? Lời gọi dài tới 600 s có qua được proxy của cụm không?
3. **Nhóm người dùng**: tên nhóm (group) của BO, QLTD, quản trị trên gateway.
4. **GNOC, DCIM/NIMS, VIPA**: khi lên cụm có đích thật để mở không, hay giữ mock?
5. **Neo4j / Topology lab**: có cần đưa lên không. Kế hoạch này giả định là không.
6. Tài liệu `docs/` mà `AGENTS.md` của starter trỏ tới (`docs/03-backend.md`, `docs/libs/*`) không có trong starter; xin bản đầy đủ. Cũng cần làm rõ chỗ lệch: `APP_DEV_IDENTITY` hay `DEV_IDENTITY`, tên class màu `bg-base`/`text-subtle` (hướng dẫn) hay `bg-primary`/`text-muted-foreground` (`AGENTS.md`), starter 0.1.0 (zip, hướng dẫn) hay 0.2.0 (`STARTER_VERSION`).

## 7. Rủi ro

| Rủi ro | Cách giảm |
| --- | --- |
| Tách chữ tiếng Việt làm lệch prompt hoặc regex parser, kết quả đổi mà không ai thấy | làm GĐ1 trên code cũ, so khớp 29 CR trước khi chuyển repo |
| basedpyright/Ruff báo nhiều lỗi trên 23.700 dòng cũ | sửa theo module khi chép; không tắt luật (CI vẫn chạy) |
| Giới hạn đồng thời LLM theo tiến trình bị nhân lên khi có nhiều worker | đặt số worker = 1 lúc đầu, hoặc dùng concurrency của Hatchet |
| Thư viện (`cytoscape`, `numpy`, `python-docx`) không có trên Nexus | kiểm ở GĐ0, ghi `HANDOVER.md` |
| Dữ liệu cũ không có người ghi quyết định | gán `legacy`, ghi rõ trong `HANDOVER.md` |
