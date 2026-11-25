# AGENTS.md — AutoCAB

> Đọc file này trước mọi task. Đây là quy ước giữa người và agent; làm đúng như ghi.

## 1. AutoCAB là gì

Công cụ hỗ trợ BO thẩm định Change Request (CAB) cho mạng viễn thông. Đọc hồ sơ CR (MOP, GUIDE, Checklist, Formtest, thông tin GNOC), chạy luật QĐ 1703 và kiểm tra deterministic, tính ảnh hưởng mạng từ DCIM, rà soát bằng LLM có trích nguồn, rồi đưa ra kết luận gợi ý (Đề xuất trả / Cần BO xác nhận / Đề xuất duyệt). BO luôn là người quyết.

Giao diện: `/cab/` CAB Studio (thẩm định từng CR), `/` chat Tổng quan trên mọi CR, `/queue` hàng đợi CR.

Repo: `github.com/tDn412/AutoCABybara` (private), nhánh chính `main`.

## 2. Cài đặt trên máy mới

Cần: Linux hoặc macOS (Windows dùng WSL2), `git`, Python 3.12 (3.11 trở lên chạy được; Dockerfile dùng 3.12) kèm `venv`. Không cần Docker, Neo4j hay database server: dữ liệu là SQLite trong `data/`.

```bash
git clone https://github.com/tDn412/AutoCABybara.git autocab
cd autocab
./scripts/setup.sh            # venv + gói + .env + data/ + chạy test và golden (~7 phút)
./scripts/start_autocab.sh    # chạy nền ở http://127.0.0.1:8000 ; dừng: ./scripts/stop_autocab.sh
```

`setup.sh` chạy lại được: giữ `.venv` và `.env` đã có. Thêm `--skip-tests` để bỏ bước test. Trên Ubuntu thiếu venv thì `sudo apt install python3.12 python3.12-venv`.

Sau khi chạy lần đầu, danh sách CR trống. Mở `/cab/` và bấm đồng bộ, hoặc:

```bash
curl -s -X POST http://127.0.0.1:8000/api/sync -H 'x-cab-demo: 1' -H 'Origin: http://127.0.0.1:8000'
```

Lệnh này nạp các thư mục `CR_*` trong `cab-assistant/` vào `data/autocab.db`.

### Biến môi trường (`.env`, mẫu đầy đủ ở `.env.example`)

| Biến | Bắt buộc | Ý nghĩa |
| --- | --- | --- |
| `LLM_BASE_URL`, `LLM_MODEL_NAME`, `LLM_API_KEY` | Không | Gateway LLM tương thích OpenAI. Để trống thì bước rà soát AI tự bỏ qua; mọi phần deterministic vẫn chạy |
| `AUTOCAB_DCIM_SOURCE`, `AUTOCAB_GNOC_SOURCE`, `AUTOCAB_VIPA_SOURCE` | Không | `mock` (mặc định, dữ liệu giả lập trong repo) hoặc `off` |
| `AUTOCAB_EMBEDDING_SOURCE` | Không | `off` (mặc định, chỉ BM25), `http`, `mock` |
| `AUTOCAB_LLM_MAX_CONCURRENCY`, `AUTOCAB_LLM_INTERACTIVE_SLOTS`, `AUTOCAB_LLM_IDLE_TIMEOUT`, `AUTOCAB_LLM_MAX_SECONDS` | Không | Giới hạn và timeout gọi LLM (xem 4.6) |
| `AUTOCAB_CR_DB`, `AUTOCAB_ADVISOR_DB`, `AUTOCAB_ARTIFACT_DIR` | Không | Đường dẫn DB/artifact; mặc định trong `data/` |

`.env` chứa khoá thật: không commit (đã có trong `.gitignore`).

### Docker (tuỳ chọn)

```bash
docker compose up -d --build     # một service, cổng 127.0.0.1:${API_PORT:-8000}
```

### Lỗi hay gặp

| Triệu chứng | Nguyên nhân / cách sửa |
| --- | --- |
| `ensurepip is not available` | thiếu gói venv: `sudo apt install python3.12-venv` |
| `/cab/` không có CR | chưa đồng bộ: chạy lệnh `curl ... /api/sync` ở trên |
| Test golden báo khác | đã đổi logic đánh giá: xem 4.6 "Bộ golden" |
| Cổng 8000 bận | `PORT=8010 ./scripts/start_autocab.sh` |
| `AutoCAB is already running` | `./scripts/stop_autocab.sh` rồi chạy lại |

### `autocab-app/` (app cho AIOps platform, đang chuyển đổi)

Thư mục riêng, dựng từ starter của đội AIOps; xem `docs/plans/KE_HOACH_REFACTOR_AIOPS.md`. Cần `uv` (`pip install --user uv`), Python 3.13 (`uv python install 3.13`), Node 22.22+, Docker. Trong mạng công ty (có Nexus): `make install && make check`. Ngoài mạng: chép thư mục `wheelhouse/` từ zip starter vào `autocab-app/` rồi `make install check WHEELHOUSE=wheelhouse`; `make up` thêm `REGISTRY_PREFIX=docker.io/`. Đọc `autocab-app/AGENTS.md` trước khi sửa.

## 3. Tech stack

| Lớp | Công nghệ | Ghi chú |
| --- | --- | --- |
| Backend | FastAPI 0.116 + Uvicorn | Entry: `app/main.py` |
| Dữ liệu | Pydantic v2.11 | `model_validator`, `field_validator`; không dùng `@validator` |
| Lưu trữ | SQLite | `data/autocab.db`, `data/advisor.db` (không commit) |
| Test | pytest 8.4 + `fastapi.testclient.TestClient` | `pytest.ini` |
| Đọc Office | python-docx 1.2, openpyxl 3.1 | `app/parsers/`, `app/compat/` |
| Frontend | Vanilla JS + CSS | `app/static/` — không framework, không bundler |

## 4. Cấu trúc repo

```
.
├── AGENTS.md, README.md, requirements.txt, pytest.ini, Dockerfile, docker-compose.yml, .env.example
├── app/
│   ├── main.py              # app factory, đăng ký router
│   ├── config.py
│   ├── api/                 # router; CAB Studio: cab_*.py
│   ├── advisor/             # chu trình đánh giá 5 bước, service, worker, versions.py (ENGINE_VERSION)
│   ├── rules/               # luật QĐ 1703 deterministic
│   ├── mop/                 # parser, linter, command_risk, crosscheck MOP
│   ├── parsers/, compat/    # đọc hồ sơ Office (MOP/GUIDE/Checklist/Formtest), GNOC
│   ├── cr/                  # kho CR, detail (cache parse), brief 5W1H
│   ├── intake/              # phân loại tệp hồ sơ
│   ├── capabilities/        # mỗi chức năng 1 module + registry.py (REST, tool chat, tool MCP)
│   ├── connectors/          # hệ thống ngoài, có mock: dcim, schedule (GNOC), vipa, netchat, embedding
│   ├── context/             # CRContext cho LLM
│   ├── knowledge/, kb/      # RAG BM25/lai; kho tri thức chung (phản hồi BO)
│   ├── chat/, channels/     # chat theo CR / Tổng quan; MCP
│   ├── llm/                 # gateway LLM dùng chung
│   ├── storage/, notify/, overview/, samples/
│   ├── text/                # chữ tiếng Việt: messages.vi.toml, parser_terms.vi.toml, prompts/
│   ├── experimental/        # module ngoài luồng chính (xem README trong đó)
│   └── static/              # cab/ (CAB Studio), dashboard/, shared/, vendor/
├── tests/                   # ~640 ca test (pytest đếm); golden/ (bộ so khớp); experimental/; fixtures/
├── scripts/                 # setup, start/stop, golden, benchmark, backup; experimental/
├── cab-assistant/           # 15 CR mẫu (13 CR thật + 2 ca dựng), đầu vào của test và golden
├── BO_IP/                   # hồ sơ CR mẫu định dạng BO_IP (test, preset)
├── data/                    # runtime (gitignored) + benchmarks/cases (16 CR cấy lỗi) + cab_rules_1703.json
├── docs/                    # xem docs/README.md
├── templates/               # bộ 4 file mẫu hồ sơ CR Manual
└── autocab-app/             # app cho AIOps platform (đang chuyển đổi)
```

## 5. Quy ước

### 5.1 API
- Prefix `/api/`; mỗi module trong `app/api/` là một `APIRouter`, đăng ký trong `app/main.py`.
- Khai báo `response_model=` cho endpoint mới; lỗi bằng `HTTPException(detail=...)`, không để exception gốc lộ ra client.
- POST của CAB Studio đi qua `common._check_post_origin` (header `x-cab-demo: 1`, origin localhost).

### 5.2 Pydantic
- v2: `model_validator(mode='after')`, `field_validator`, `model_config`. Schema đặt ở `schemas.py` cạnh router/service.

### 5.3 SQLite
- Context manager, raw SQL có tham số, không ORM, không để connection rò.

### 5.4 Chữ tiếng Việt
- File `app/**/*.py` chỉ ASCII (`tests/test_ascii_source.py` kiểm). Câu cho người dùng ở `app/text/messages.vi.toml`, gọi `msg("khoa", **tham_so)`; prompt ở `app/text/prompts/`, gọi `prompt("ten")`; từ khoá/regex parser ở `app/text/parser_terms.vi.toml` (`term`, `terms`). Thêm khoá mới thì thêm vào file dữ liệu; test kiểm mọi khoá được gọi đều tồn tại.

### 5.5 Test
- `TestClient(app)` (chạy lifespan); `tests/conftest.py` tự chuyển DB/artifact sang `tmp_path`. Mỗi test tự dọn, không phụ thuộc thứ tự.

### 5.6 Frontend
- `app/static/cab/*.js` (`app.js` khung, `autocab-ui.js` tiến trình/AI), CSS ở `ac-theme.css`, không inline style, `fetch()` thuần.
- Đổi asset CAB Studio thì tăng `?v=` trong `app/static/cab/index.html` (dashboard: `app/static/dashboard/*.html`).

### 5.7 Backend CAB Studio, LLM, phiên bản đánh giá
- **Router:** `app/api/cab_crs.py`, `cab_jobs.py`, `cab_reviews.py`, `cab_ai.py`, `cab_static.py`; `cab_compat.py` chỉ gom router. Hàm dùng chung ở `cab_common.py`, gọi qua module (`common._detail(...)`) nên test patch `app.api.cab_common.<tên>`. Body request ở `app/api/cab_schemas.py`.
- **Xem CR:** `app/cr/detail.py` parse file Office một lần mỗi revision (cache theo kích thước/mtime). Không gọi `load_bundle` trong đường request; dùng `detail.folder_bundle` / `detail.parsed_source`. Job polling dùng `detail.current_state`.
- **LLM:** mọi lời gọi qua `app/llm/gateway.py` (`settings()`, `chat()`, `post_json()`); không tự đọc `LLM_*`. Giới hạn đồng thời `AUTOCAB_LLM_MAX_CONCURRENCY`; lời gọi có người chờ dùng suất riêng `AUTOCAB_LLM_INTERACTIVE_SLOTS` (mặc định 1). Gateway tự stream, chỉ huỷ khi im lặng quá `AUTOCAB_LLM_IDLE_TIMEOUT` (60 s) hoặc quá `AUTOCAB_LLM_MAX_SECONDS` (600 s); không đặt timeout tổng ngắn. Bộ đếm: `GET /api/health/llm`. Test patch `app.llm.gateway.time.sleep`.
- **Phiên bản đánh giá:** `ENGINE_VERSION` trong `app/advisor/versions.py`. Phải tăng khi đổi phát hiện, mức độ, verdict, prompt hoặc kết quả parse; không tăng khi refactor/comment/log.
- **Bộ golden:** `scripts/golden_evaluation.py --check` (đánh giá của 29 CR: 13 CR thật trong `cab-assistant/`, 16 CR cấy lỗi trong `data/benchmarks/cases/`, LLM tắt) và `--check-prompts` (prompt gửi LLM của 3 CR, LLM giả). Refactor phải giữ cả hai `ok`. Chỉ chạy `--write` / `--write-prompts` khi cố ý đổi kết quả, kèm tăng `ENGINE_VERSION` và ghi lý do trong commit.
- **Chu trình đánh giá 5 bước (`app/advisor/evaluation.py`):** job chạy `DOCS, LINT, CAB_RULES, IMPACT, UNIT_REVIEW, AI_REVIEW` (`app/api/cab_jobs.py`); kết quả ở `advisory.evaluation` = 5 bước (Hồ sơ, Kịch bản MOP, Ảnh hưởng & lịch, QĐ 1703, Rà soát AI), mỗi bước có độ phủ + số đếm; `problems` gộp theo nguyên nhân; `conclusion` (Đề xuất trả / Cần BO xác nhận / Đề xuất duyệt, câu hỏi cho BO, cấp chủ trì CAB theo vai trò DCIM — QĐ 1703 Điều 5 mục 2). Phát hiện của LLM không bao giờ làm kết luận thành "đề xuất trả"; lỗi chặn chỉ dựa trên dữ liệu giả lập (DCIM/lịch demo) thành "Cần BO xác nhận". Gán nhãn pha bằng LLM (`LLM`) không chạy mặc định. Muốn đổi AI ở bước nào thì đo trước bằng `scripts/benchmark_layers.py` (16 CR cấy lỗi) và `scripts/measure_pipeline.py` (13 CR thật).
- **QĐ 1703:** văn bản ở `docs/standards/QUY_DINH_CAB_1703_VTNET.md`, được `app/advisor/policy.py` đọc lúc chạy; luật ở `data/cab_rules_1703.json`. Đổi đường dẫn thì sửa `policy.py` và `versions.py`.
- **Shadow mode:** quyết định BO lưu `machine_at_decision` (kèm `conclusion`); xem `GET /api/shadow-report` hoặc `scripts/shadow_report.py`.
- **Capability & kết nối ngoài:** chức năng mới = 1 module trong `app/capabilities/` + 1 mục trong `registry.py` (tự có REST, tool chat, tool MCP `/api/mcp/autocab`). Dữ liệu CR lấy qua `CRRuntime` (`capabilities/runtime.py`). Hệ thống ngoài đi qua `app/connectors/`, luôn có mock bật/tắt bằng `AUTOCAB_<TÊN>_SOURCE=off`: GNOC (`compat/gnoc_source.py`), DCIM/NIMS (`connectors/dcim.py`, dữ liệu sinh bởi `scripts/build_demo_topology.py`), VIPA (`connectors/vipa.py`, chỉ lệnh đọc, MCP `/api/mcp/vipa`), NetChat (stub). Kết quả LLM lưu qua `app/storage/llm_cache.py`; mọi nhận định LLM phải trích nguồn có thật và bị loại nếu không khớp.
- **Ảnh hưởng mạng:** `capabilities/blast_radius.py` suy loại tác động từ lệnh (nhãn INFERRED), lan truyền theo "khe" provider (cặp HA = 1 khe), phát hiện SPOF/cả cặp HA/lệch tên/không có trên DCIM/liên kết chưa xác minh/trùng lịch. Dữ kiện cặp HA, số node khu vực đi vào luật QĐ 1703. Đổi logic này phải tăng `ENGINE_VERSION`. Không dùng Neo4j (topology lab Neo4j đã tách thành dự án riêng `autocab-topology`).
- **Chat Tổng quan (`/`):** `app/chat/workspace.py`, `POST /api/chat` và `/api/chat/stream` (SSE). Tool riêng: `list_crs`, `find_crs_by_device`, `search_knowledge`.
- **Kho tri thức (đang xây, `docs/plans/KE_HOACH_PHAT_TRIEN_KHO_TRI_THUC.md`):** `app/kb/context_features.py`, phản hồi BO vào `kb_verdicts` / `kb_applicability` (chỉ thêm dòng) qua `app/api/cab_kb.py`. Tìm kiếm lai (`HybridIndex`, `connectors/embedding.py`) có nhưng mặc định tắt; đo bằng `scripts/eval_retrieval.py`. Phần rerank đang dở ở nhánh `wip/rerank-embedding`.
- **Tóm tắt 5W1H:** `POST /api/crs/{id}/general-info` (append-only); `app/cr/brief.py` cắt mục và kiểm tra chéo bằng code; `app/cr/general_info.py` cho LLM rút gọn có trích nguồn. Cảnh báo mới thì thêm test trong `tests/test_cr_brief.py`.
- **Thử nghiệm:** code ngoài luồng chính để ở `app/experimental/`, `scripts/experimental/`, `tests/experimental/`, mỗi thư mục có README ghi từng file làm gì, cần gì, vì sao chưa vào luồng chính.

## 6. Lệnh kiểm tra (chạy từ gốc repo sau mọi thay đổi)

```bash
.venv/bin/pytest tests/ -q                                   # phải 0 failed
.venv/bin/python scripts/golden_evaluation.py --check        # phải ok
.venv/bin/python scripts/golden_evaluation.py --check-prompts
.venv/bin/pytest tests/test_cr_brief.py -v                   # kiểm một module
curl -s http://127.0.0.1:8000/api/health | python3 -m json.tool
```

> Không coi task là xong khi pytest còn FAILED hoặc golden không ok.

## 7. Definition of Done

Mọi task có DoD rõ trước khi code:

```
Task: <tên ngắn>

Completion Criteria:
- [ ] Endpoint/function: <METHOD /api/path — input/output>
- [ ] Behavior: <logic, edge case>
- [ ] Error cases: <HTTP 4xx/5xx, message>
- [ ] Test trong tests/
- [ ] pytest tests/ -q → 0 failed; golden ok
- [ ] response_model khai báo (Pydantic v2)
- [ ] Không còn TODO/FIXME trong code mới

Out of Scope:
- <liệt kê>
```

## 8. Khi task thất bại

Coi thất bại là lỗ hổng của harness, không phải "model ngốc". Xác định lớp:

| Lớp | Ví dụ | Sửa harness |
| --- | --- | --- |
| L1 Specification | yêu cầu mơ hồ | viết lại DoD |
| L2 Context | agent không biết quy ước | cập nhật AGENTS.md |
| L3 Test | thiếu test cho edge case | thêm test |
| L4 Integration | mock sai | sửa fixture trong `tests/conftest.py` |
| L5 Environment | thiếu gói, lỗi import | sửa `requirements.txt`, `scripts/setup.sh`, mục 2 |

Ghi mỗi lần thất bại vào `docs/FAILURE_LOG.md` (ngày, task, lớp, triệu chứng, nguyên nhân, đã sửa harness gì). Mỗi thất bại phải dẫn tới ít nhất một thay đổi ở AGENTS.md, DoD, test hoặc fixture.

## 9. Quy trình

1. Đọc AGENTS.md và DoD.
2. Tìm file liên quan (mục 4).
3. Code theo quy ước (mục 5), viết/cập nhật test.
4. Chạy lệnh ở mục 6; fail thì xác định lớp (mục 8), sửa, chạy lại.
5. Pass thì báo kết quả, cập nhật `docs/FAILURE_LOG.md` nếu có sự cố.

## 10. File quan trọng

| File | Mục đích |
| --- | --- |
| `app/main.py` | app factory, đăng ký router, health |
| `app/advisor/versions.py` | `ENGINE_VERSION` |
| `app/advisor/evaluation.py` | 5 bước, gộp vấn đề, kết luận |
| `app/text/` | mọi chữ tiếng Việt và prompt |
| `tests/conftest.py` | cô lập DB/artifact |
| `scripts/golden_evaluation.py` | bộ golden |
| `scripts/setup.sh` | cài đặt máy mới |
| `docs/README.md` | mục lục tài liệu |
| `docs/FAILURE_LOG.md` | nhật ký thất bại |
