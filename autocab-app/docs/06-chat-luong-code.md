# Kiểm chất lượng code

Trang này giúp bạn đưa `make check` về xanh: format, lint, kiểm kiểu, test cho cả backend Python và frontend Vue. `make check` xanh là điều kiện để đội AIOps nhận bàn giao.

**Trong trang này**

1. [Chạy kiểm sau mỗi lần sửa](#chay-kiem)
2. [Viết Python đúng luật Ruff, basedpyright, pytest](#kiem-python)
3. [Viết frontend đúng luật ESLint, vue-tsc, vitest](#kiem-frontend)
4. [Đọc `make check` để sửa bước đỏ](#make-check)
5. [Viết đủ test](#viet-test)

### Trước khi bắt đầu

- Bạn đã chạy được app mẫu theo [Bắt đầu nhanh](README.md#bat-dau-nhanh) và đã chạy `make install`.
- Bạn đã đọc [Viết backend](03-backend.md) và [Viết frontend](05-frontend.md): trang này kiểm các luật ở hai trang đó.

> [!NOTE]
> Cấu hình nằm trong starter: `Makefile` (phần chung) và `mk/<backend>.mk` (phần riêng backend, cùng tên đích), `backend-*/pyproject.toml`, `web/eslint.config.js`. Cấu hình chép từ portal, cùng luật.

---

<a id="chay-kiem"></a>
## 1. Chạy kiểm sau mỗi lần sửa

Ba lệnh dưới format code, chạy mọi bước kiểm và chạy test với database thật. Chạy sau mỗi lần sửa thì lỗi nhỏ, dễ sửa; để tới lúc bàn giao thì lỗi dồn lại.

### Bước 1. Format và sửa lỗi lint tự động

```sh
make fmt      # auto-fix format and fixable lint errors
```

### Bước 2. Chạy toàn bộ bước kiểm

```sh
make check    # lint + type + test + OpenAPI check + bundle check; must be green
```

**Kết quả:** dòng cuối là `check: ok`. Bước nào đỏ, xem [Đọc `make check`](#make-check).

### Bước 3. Chạy test tích hợp (nếu app có database)

```sh
make test-int # tests against a real PostgreSQL (needs make up)
```

> [!IMPORTANT]
> `make check` đỏ thì đội AIOps không nhận bàn giao. Không tắt luật, không thêm `# noqa` hay `# type: ignore` để cho qua. Nếu một luật thật sự không hợp, ghi vào [checklist bàn giao](08-ban-giao.md#handover) để đội xem.

---

<a id="kiem-python"></a>
## 2. Viết Python đúng luật Ruff, basedpyright, pytest

Backend FastAPI và Django dùng chung một bộ công cụ và một khối cấu hình. Một kiểu code cho mọi repo thì đội AIOps đọc, sửa app của bạn như đọc app của chính đội.

### Bước 1. Dùng đúng khối cấu hình

Starter có khối này trong `backend-*/pyproject.toml` (FastAPI; Django khác ở `include` và cấu hình pytest-django):

```toml
[tool.ruff]
line-length = 100
target-version = "py313"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "SIM", "RUF", "T20", "TID"]

[tool.ruff.lint.flake8-tidy-imports]
ban-relative-imports = "all"

[tool.basedpyright]
pythonVersion = "3.13"
include = ["src", "tests"]
typeCheckingMode = "standard"

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q -m 'not integration'"
markers = ["integration: needs PostgreSQL from deploy/compose.yml (make test-int)"]
```

### Bước 2. Thêm phần riêng cho Django (chỉ Django)

- Test bằng `pytest` + `pytest-django`, không dùng `manage.py test`, để hai đường cùng một lệnh.
- basedpyright cần gói type mới hiểu ORM như `Model.objects`. Starter dùng `django-types`, `djangorestframework-types`, `celery-types` (nhóm `dev` trong `backend-django/pyproject.toml`). Đã thử `django-stubs`: basedpyright báo 5 lỗi trên cùng code, nên không dùng.
- basedpyright của Django kiểm `config`, `core`, `notes`, `tests`, `manage.py`, `gunicorn.conf.py`; thêm app Django mới thì thêm tên thư mục vào `include` và `known-first-party` của Ruff.
- `make check` của Django thêm `python manage.py makemigrations --check --dry-run` và kiểm `openapi.json` khớp code.

### Bước 3. Viết code theo quy ước

- Tên biến, hàm, bảng, cột, log bằng tiếng Anh; file `.py` chỉ ASCII ([Giới hạn của môi trường chạy](03-backend.md#gioi-han)).
- Import tuyệt đối: `from stations.service import approve`, không `from .service import approve`.
- Log bằng `logging.getLogger(__name__)`, không `print`.
- ID đặt theo nghiệp vụ: `station_id`, `report_date`, không `id`, `uid` trơn trong log và DTO.

### Tham chiếu: công cụ Python

| Công cụ | Cấu hình | Vì sao |
| --- | --- | --- |
| **Ruff** (format + lint) | dòng 100; luật `E,F,I,B,UP,SIM,RUF,T20,TID`; `ban-relative-imports = "all"` | một kiểu code cho mọi repo; `T20` chặn `print`, `TID` chặn import tương đối |
| **basedpyright** | `typeCheckingMode = "standard"`, Python 3.13 | bắt lỗi kiểu trước khi chạy |
| **pytest** | `tests/unit` chạy mặc định; `tests/integration` có marker `integration` | test tích hợp cần database, tách ra để `make check` nhanh |

---

<a id="kiem-frontend"></a>
## 3. Viết frontend đúng luật ESLint, vue-tsc, vitest

Frontend kiểm bằng ba công cụ và ba luật ESLint riêng của đội. Ba luật này giữ mọi app trong portal cùng màu, cùng bộ thư viện, và chỉ dùng gói có trên Nexus.

### Bước 1. Chạy từng công cụ khi cần

| Công cụ | Lệnh | Kiểm gì |
| --- | --- | --- |
| **ESLint** | `npm run lint` | luật Vue + TypeScript, và 3 luật riêng của đội (dưới) |
| **vue-tsc** | `npm run typecheck` | type của `.vue` và `.ts`, kể cả type sinh từ `openapi.json` |
| **vitest** | `npm run test` | unit test component, hàm |

### Bước 2. Chỉ import thư viện trong danh sách

Thư viện được import trong code app (danh sách `ALLOWED_PACKAGES` của `web/eslint.config.js`): `vue`, `vue-router`, `@tanstack/vue-query`, `@vueuse/core`, `openapi-fetch`, `reka-ui` (chỉ trong `components/ui/`), `class-variance-authority`, `clsx`, `tailwind-merge`, `vue-sonner`. Icon qua `~icons/lucide/<tên>`. Starter cài sẵn đúng các gói này (`web/package.json`).

`markdown-it` và `dompurify` (hiện văn bản Markdown an toàn) được đội cho phép nhưng starter chưa cài và chưa có trong danh sách ESLint: cần thì `npm install --save-exact`, thêm tên vào `ALLOWED_PACKAGES` và ghi vào [checklist bàn giao](08-ban-giao.md#handover). Thư viện khác cũng ghi vào checklist để đội duyệt.

### Tham chiếu: 3 luật riêng

Nguồn: `web/eslint.config.js`.

| Luật | Chặn | Vì sao |
| --- | --- | --- |
| `aiops/no-hex-color` | mã màu hex ngoài `src/brand/` | màu chỉ qua token ([Viết frontend](05-frontend.md)) |
| `aiops/allowed-imports` | import thư viện ngoài danh sách | không thêm thư viện UI, icon, state lạ; mọi gói phải có trên Nexus |
| `no-inline-comments` | comment cuối dòng | comment đặt dòng riêng |

---

<a id="make-check"></a>
## 4. Đọc `make check` để sửa bước đỏ

`make check` chạy lần lượt các bước trong bảng dưới. Biết bước nào hỏng vì sao thì sửa đúng chỗ, không phải đoán.

### Tham chiếu: các bước của `make check`

Theo `Makefile` và `mk/<backend>.mk` của starter.

| Bước | Lệnh bên trong | Hỏng khi |
| --- | --- | --- |
| lint Python | `ruff check .`, `ruff format --check .`, `basedpyright` | sai format, sai luật, sai kiểu |
| lint web | `eslint .`, `vue-tsc -b` | mã hex, import lạ, comment cuối dòng, sai kiểu |
| migration (Django, cùng bước lint Python) | `manage.py makemigrations --check --dry-run` | đổi model mà chưa tạo migration |
| test | `pytest tests/unit`, `vitest run` | test đỏ; có test kiểm file `.py` chỉ ASCII, mọi slug lỗi có tiêu đề, mọi biến có trong `.env.example` |
| OpenAPI | sinh lại `openapi.json` + type TS vào thư mục tạm, so với bản đã commit | đổi API mà quên `make openapi` |
| bundle | `vite build` rồi quét `dist/` tìm URL `http(s)://` ra ngoài | bundle có link CDN, font, ảnh Internet |

> [!TIP]
> Bước OpenAPI đỏ gần như luôn do quên `make openapi` sau khi đổi API. Bước này in `openapi-check: openapi.json is stale, run make openapi`; chạy `make openapi` rồi commit cả `openapi.json` và `web/src/api/schema.d.ts`.

### Tham chiếu: các đích `make` khác

| Đích | Làm gì |
| --- | --- |
| `make init BACKEND=fastapi\|django NAME=<id> [DEST=<dir>]` | biến starter thành repo app (chạy một lần) |
| `make install` | `uv sync` + `npm ci`; ngoài mạng công ty thêm `WHEELHOUSE=<thư mục>` |
| `make fmt` | `ruff format`, `ruff check --fix`, `eslint --fix` |
| `make test-int` | `pytest -m integration` với PostgreSQL thật (cần `make up`; Django cần cả Redis) |
| `make openapi` | sinh `openapi.json` và `web/src/api/schema.d.ts`; commit cả hai |
| `make up` / `make down` | bật / tắt PostgreSQL (Django: thêm Redis) bằng Docker |
| `make migrate` | tạo bảng (FastAPI: file SQL; Django: `manage.py migrate`) |
| `make seed` | nạp 8 ghi chú mẫu (FastAPI: `tests/fixtures/notes_seed.sql`; Django: `loaddata notes/fixtures/notes_seed.json`) |
| `make run` | backend + Vite ở chế độ dev; Django thêm Celery worker và beat ([Chạy thử trên máy mình](07-chay-cuc-bo.md#chay-tung-phan)) |
| `make run-api`, `make run-web` | chỉ API hoặc chỉ Vite |
| `make hatchet-up` / `make hatchet-down` (FastAPI) | bật / tắt hatchet-lite local, ghi token vào `.run/hatchet.env` |
| `make run-worker` (FastAPI) | worker Hatchet (cần `make hatchet-up`) |
| `make run-celery`, `make run-beat` (Django) | chỉ Celery worker hoặc chỉ beat |
| `make help` | liệt kê mọi đích của backend đang dùng |

**Kết quả** của `make help` (FastAPI, vài dòng cuối):

```text
  run-api         API on http://127.0.0.1:8000 (+ /livez /readyz on HEALTH_PORT) with reload
  run-worker      Hatchet worker (needs make hatchet-up); health on port 8082
  hatchet-up      Start hatchet-lite (gRPC :7277, UI :8288) and write a token to .run/hatchet.env
  hatchet-token   Create a Hatchet API token (never printed) in .run/hatchet.env
  hatchet-down    Stop the local Hatchet (volumes kept; the token stays valid)
  schedules-sync  Apply deploy/$(ENV)/schedules.yaml to Hatchet (DRY_RUN=1 to preview)
```

---

<a id="viet-test"></a>
## 5. Viết đủ test

Bảng dưới là mức test tối thiểu cho mỗi loại code. Đội AIOps dựa vào test để sửa app sau bàn giao mà không làm hỏng chỗ khác.

### Tham chiếu: test cần có

| Loại | Tối thiểu |
| --- | --- |
| Unit backend | mỗi service có test; mỗi endpoint có test 200, 401 (không header), 403 (sai nhóm), 422 (dữ liệu sai) |
| Tích hợp | migration chạy được trên database trống; repository đọc/ghi thật |
| Việc nền | chạy hai lần cùng khoá → lần hai không làm lại ([Viết việc nền](04-task.md)) |
| Dữ liệu bẩn | header nhóm có mục rỗng, dấu phẩy thừa; chuỗi tiếng Việt có dấu; số âm, ngày sai |
| Frontend | hàm định dạng, component có logic; trạng thái lỗi/rỗng/có dữ liệu |

> [!WARNING]
> Test không gọi hệ thống thật ngoài app (DCIM, LLM, Netchat). Giả bằng `httpx.MockTransport` hoặc `respx`.

---

## Bước tiếp theo

- [Chạy thử trên máy mình](07-chay-cuc-bo.md): bật database, đăng nhập giả, chạy từng phần để debug.
- [Bàn giao app](08-ban-giao.md): checklist 10 mục, bắt đầu từ `make check` xanh.
