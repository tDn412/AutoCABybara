# Viết app cho AIOps platform

Hướng dẫn này giúp bạn viết một app web nội bộ chạy trên AIOps platform: backend Python, frontend Vue, chạy được trên máy bạn. Viết xong, bạn bàn giao source code cho đội AIOps. Đội AIOps đưa app lên cụm, nối đăng nhập và hiện app trên portal.

**Trong trang này**

- [Tổng quan](#tong-quan)
- [Cách app chạy trên platform](#cach-app-chay-tren-platform)
- [Bắt đầu nhanh](#bat-dau-nhanh)
- [Cấu trúc repo](#cau-truc-repo)
- [Những gì platform đã làm sẵn cho bạn](#nhung-gi-platform-da-lam-san-cho-ban)
- [Bước tiếp theo](#buoc-tiep-theo)

<a id="tong-quan"></a>
## Tổng quan

Bạn chọn một trong hai backend, frontend luôn là Vue:

| Backend | Việc nền | Dùng khi |
| --- | --- | --- |
| **Django 5.2 + Django REST Framework** | Celery | bạn quen Django, cần ORM |
| **FastAPI** | worker Hatchet | người dùng cần chạy tay hoặc hẹn giờ tác vụ trên trang Tác vụ của portal |

Frontend: **Vue 3 + Vite + TypeScript**, dùng khung trang và màu chung của đội.

Phần bạn làm và phần đội AIOps làm tách nhau rõ:

| Bạn làm | Đội AIOps làm |
| --- | --- |
| Viết API, việc nền, giao diện | Tạo database, Redis, secret trên cụm |
| Viết test, chạy `make check` cho xanh | Build image, CI/CD, manifest Kubernetes |
| Chạy thử trên máy mình, viết model quyền `authz/model.fga` | Nối đăng nhập (Keycloak), tạo store OpenFGA trên cụm |
| Điền checklist bàn giao | Đưa lên cụm thử, hiện app trên portal |

Chọn backend chi tiết hơn ở [Chọn stack](01-stack.md).

<a id="cach-app-chay-tren-platform"></a>
## Cách app chạy trên platform

Người dùng không vào thẳng app. Mọi request đi qua **gateway** của platform. Gateway bắt người dùng đăng nhập, rồi gửi request tới app kèm 3 header cho biết người đó là ai.

```text
Trình duyệt
   │
   ▼
Gateway ── đăng nhập, xoá header giả, thêm:
   │          x-aiops-username: nguyen.van.a
   │          x-aiops-groups:   aiops-users
   │          x-aiops-sub:      3f2a9c…
   ▼
App của bạn
   ├── web/      Vue: giao diện
   └── backend/  Django hoặc FastAPI: /api/v1/...  ──▶ PostgreSQL
                     └── việc nền: Celery hoặc Hatchet
```

Trên portal, app hiện trong một khung (iframe) bên phải sidebar của portal.

Hệ quả cho code của bạn:

- App **không** có trang đăng nhập và **không** lưu mật khẩu. Backend chỉ đọc 3 header.
- App chạy trong mạng kín: không gọi Internet, không tải font hay script từ CDN.
- App chỉ trả JSON ở `/api/v1/...`; giao diện là Vue, không dùng Django template.

<a id="bat-dau-nhanh"></a>
## Bắt đầu nhanh

Phần này dựng một app mẫu chạy trên máy bạn trong khoảng 10 phút.

### Trước khi bắt đầu

Máy bạn cần có:

- Docker (có `docker compose`);
- [uv](https://docs.astral.sh/uv/) (tự tải Python 3.13 nếu máy chưa có) và `python3` của hệ thống;
- Node.js 22 trở lên;
- file `aiops-app-starter-<version>.zip` do đội AIOps gửi (ví dụ `aiops-app-starter-0.1.0.zip`).

Zip có starter, sổ tay này (thư mục `docs/`) và thư mục `wheelhouse/` chứa wheel của các lib `aiops-*`. Máy trong mạng công ty cài gói qua Nexus. Máy ngoài mạng công ty dùng `wheelhouse/` và thêm `WHEELHOUSE=wheelhouse` vào các lệnh `make` (bước 2). Chi tiết ở [Dùng tài nguyên có sẵn → Cài gói](02-tai-nguyen.md#cai-goi).

### Bước 1. Tạo repo từ starter

```sh
unzip aiops-app-starter-0.1.0.zip
cd aiops-app-starter-0.1.0
make init BACKEND=django NAME=peak-shaving DEST=../peak-shaving
cp -r wheelhouse ../peak-shaving/      # chỉ cần khi máy ngoài mạng công ty
cd ../peak-shaving
git init
```

`BACKEND` nhận `django` hoặc `fastapi`. `make init` giữ lại thư mục backend bạn chọn, xoá thư mục còn lại cùng file compose của nó, và đổi `app-starter` thành `NAME` trong mọi file. `DEST` tạo app ở thư mục mới và để starter nguyên vẹn, nên bạn dùng lại được cùng zip cho app sau. `docs/`, `AGENTS.md` và `STARTER_VERSION` đi theo app; `wheelhouse/` nằm trong `.gitignore` nên không lọt vào commit.

`NAME` là id của app: chữ thường, số và dấu gạch ngang, 3–40 ký tự, mở đầu bằng chữ, ví dụ `peak-shaving`. Id này dùng làm tên gói, tiền tố key Redis và đường dẫn app trên portal. Chọn một lần, không đổi.

**Kết quả:**

```text
python3 scripts/init.py --backend="django" --name="peak-shaving"
init: peak-shaving (django) ready in /home/nguyen.van.a/peak-shaving
init: next: make install && make check (dependencies are installed again)
```

### Bước 2. Cài gói và kiểm

```sh
make install
make check
# máy ngoài mạng công ty:
make install check WHEELHOUSE=wheelhouse
```

**Kết quả:** dòng cuối của `make check` là `check: ok` (lint, type, test, OpenAPI, bundle đều qua). Nếu một bước đỏ ngay trên app vừa khởi tạo, báo đội AIOps.

### Bước 3. Chạy app

```sh
cp configs/.env.local.example configs/.env.local
make up
make migrate seed
make run
```

`make up` bật PostgreSQL, OpenFGA (và Redis nếu dùng Django) bằng Docker, rồi nạp model quyền mẫu. Máy ngoài mạng công ty chạy `make up REGISTRY_PREFIX=docker.io/` và thêm `WHEELHOUSE=wheelhouse` vào `make migrate seed run`. `make seed` nạp 8 ghi chú mẫu. `make run` chạy backend và Vite cùng lúc; với Django còn chạy Celery worker và Celery beat.

> [!NOTE]
> Với FastAPI, `make run` không chạy worker Hatchet, để trang mẫu lên nhanh. Cần thử việc nền thì chạy `make hatchet-up` (một lần) rồi `make run-worker` ở terminal khác. Chi tiết ở [Chạy thử trên máy mình](07-chay-cuc-bo.md#chay-viec-nen).

### Bước 4. Mở trang mẫu

Mở `http://127.0.0.1:5173/` (địa chỉ Vite in ra trong terminal).

**Kết quả:** trang "Ghi chú" hiện 8 ghi chú mẫu, góc trên hiện user `an`, nhóm `team-aiops` và `aiops-users`. Đây là user giả, đặt trong biến `DEV_IDENTITY` của `configs/.env.local`, vì máy bạn không có gateway để gửi header thật.

Thử gọi API bằng header của user khác:

```sh
curl -s -H 'x-aiops-username: nguyen.van.a' -H 'x-aiops-groups: aiops-users, ,team-aiops,' \
     http://127.0.0.1:8000/api/v1/me
```

```json
{"username":"nguyen.van.a","groups":["aiops-users","team-aiops"]}
```

Header có header thật thì `DEV_IDENTITY` không dùng. Khoảng trắng và mục rỗng trong `x-aiops-groups` bị bỏ.

Bạn đã có một app chạy được. Từ đây, sửa code trong `backend-django/` (hoặc `backend-fastapi/`) và `web/`.

<a id="cau-truc-repo"></a>
## Cấu trúc repo

```text
peak-shaving/
├── backend-django/        # hoặc backend-fastapi/
├── web/                   # Vue 3 + Vite + TypeScript
├── configs/
│   ├── .env.example       # mọi biến môi trường; secret để trống
│   ├── .env.local.example # chép thành .env.local
│   └── .env.local         # giá trị trên máy bạn; không commit
├── deploy/                # compose.yml (PostgreSQL), compose.redis.yml (Django)
│                          # hoặc compose.hatchet.yml (FastAPI) để chạy local
├── mk/<backend>.mk        # lệnh riêng của backend, cùng tên đích
├── openapi.json           # sinh từ code bằng make openapi; commit
├── Makefile               # install, check, test, test-int, run, openapi
├── HANDOVER.md            # checklist bàn giao, điền trước khi gửi
└── AGENTS.md              # luật cho agent (Claude Code, OpenCode) nếu bạn dùng
```

Các lệnh `make` hay dùng:

| Lệnh | Làm gì |
| --- | --- |
| `make install` | cài gói Python và npm |
| `make check` | lint, type, test, kiểm OpenAPI, kiểm bundle; phải xanh trước khi bàn giao |
| `make test-int` | test với PostgreSQL thật (cần `make up`) |
| `make up` / `make down` | bật / tắt dịch vụ Docker |
| `make migrate` / `make seed` | tạo bảng / nạp dữ liệu mẫu |
| `make run` | chạy backend và Vite ở chế độ dev (Django: thêm Celery worker và beat) |
| `make openapi` | sinh lại `openapi.json` và type TypeScript sau khi đổi API |
| `make help` | liệt kê mọi lệnh |

Chi tiết từng lệnh ở [Kiểm chất lượng code](06-chat-luong-code.md).

<a id="nhung-gi-platform-da-lam-san-cho-ban"></a>
## Những gì platform đã làm sẵn cho bạn

Trước khi tự viết một thứ, kiểm bảng dưới.

| Bạn cần | Dùng | Hướng dẫn |
| --- | --- | --- |
| Biết ai đang gọi API | 3 header `x-aiops-*` | [Backend → Đọc user](03-backend.md#doc-user) |
| Log JSON, trace | lib `aiops-observability` | [Backend → Ghi log](03-backend.md#ghi-log) |
| `/livez`, `/readyz` | lib `aiops-core` | [Backend → Health check](03-backend.md#health-check) |
| Gọi LLM nội bộ | lib `aiops-llm` | [Dùng tài nguyên có sẵn](02-tai-nguyen.md) |
| Gửi tin Netchat, đọc DCIM | lib `aiops-netchat`, `aiops-dcim` | [Dùng tài nguyên có sẵn](02-tai-nguyen.md) |
| Khung trang, màu, font, component | `web/` của starter | [Viết frontend](05-frontend.md) |

<a id="buoc-tiep-theo"></a>
## Bước tiếp theo

1. [Chọn stack](01-stack.md): Django hay FastAPI, bảng đối chiếu hai bên.
2. [Viết backend](03-backend.md): đọc user, kiểm quyền, trả lỗi, ghi log.
3. [Viết việc nền](04-task.md): Celery hoặc Hatchet, chạy lại không làm trùng.
4. [Viết frontend](05-frontend.md): khung trang, màu, nhúng trong portal.
5. [Bàn giao app](08-ban-giao.md): checklist 10 mục.

Câu hỏi nhanh: [Tra cứu](tra-cuu.md).

Ngoài phạm vi hướng dẫn này: registry app, CI/CD, manifest Kubernetes, Keycloak, OpenFGA trên cụm, cụm lab. Đó là việc của đội AIOps sau khi nhận bàn giao.
