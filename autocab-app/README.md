# autocab

Repo khởi tạo cho app web nội bộ trên AIOps platform: backend Python, frontend Vue, chạy được trên máy bạn. Bạn viết app từ đây rồi bàn giao source cho đội AIOps. Đội AIOps đưa app lên cụm, nối đăng nhập và hiện app trên portal.

Hướng dẫn đầy đủ (luật backend, frontend, việc nền, bàn giao) nằm trong sổ tay "Viết app cho AIOps platform" của đội AIOps. Trang này chỉ đủ để chạy app mẫu.

**Trong trang này**

- [Chọn backend](#chon-backend)
- [Bắt đầu nhanh](#bat-dau-nhanh)
- [Cấu trúc repo](#cau-truc-repo)
- [Lệnh hay dùng](#lenh-hay-dung)
- [App mẫu có gì](#app-mau-co-gi)
- [Bước tiếp theo](#buoc-tiep-theo)

<a id="chon-backend"></a>
## Chọn backend

Starter có hai backend. App thật chỉ giữ một; `make init` xoá cái còn lại.

| Backend | Việc nền | Dùng khi |
| --- | --- | --- |
| `django`: Django 5.2 + Django REST Framework | Celery + Redis | bạn quen Django, cần ORM |
| `fastapi`: FastAPI | worker Hatchet | người dùng cần chạy tay hoặc hẹn giờ tác vụ trên trang Tác vụ của portal |

Frontend luôn là `web/`: Vue 3 + Vite + TypeScript, màu và khung trang chung của đội.

<a id="bat-dau-nhanh"></a>
## Bắt đầu nhanh

Phần này dựng app mẫu "Ghi chú" trên máy bạn.

### Trước khi bắt đầu

- Docker (có `docker compose`);
- [uv](https://docs.astral.sh/uv/) (tự tải Python 3.13 nếu máy chưa có) và `python3` của hệ thống;
- Node.js 22 trở lên;
- file `aiops-app-starter-<version>.zip` do đội AIOps gửi. Zip có starter, sổ tay (`docs/`) và `wheelhouse/` (wheel của các lib `aiops-*`);
- máy ngoài mạng công ty: chép `wheelhouse/` vào gốc repo app, thêm `WHEELHOUSE=wheelhouse` vào mọi lệnh `make` có cài hoặc chạy Python, và `REGISTRY_PREFIX=docker.io/` vào `make up`.

### Bước 1. Tạo repo app

```sh
unzip aiops-app-starter-0.1.0.zip
cd aiops-app-starter-0.1.0
make init BACKEND=fastapi NAME=peak-shaving DEST=../peak-shaving
cp -r wheelhouse ../peak-shaving/      # chỉ cần khi máy ngoài mạng công ty
cd ../peak-shaving && git init
```

`NAME` là id của app: chữ thường, số, dấu gạch ngang, ví dụ `peak-shaving`. Id này thành tên gói Python, tiền tố log, đường dẫn app trên portal. Chọn một lần, không đổi.

**Kết quả:**

```text
init: peak-shaving (fastapi) ready in /home/an/peak-shaving
init: next: make install && make check (dependencies are installed again)
```

`DEST` tạo repo app ở thư mục mới và giữ nguyên starter, nên một zip dùng được cho nhiều app.

### Bước 2. Cài gói và kiểm

```sh
make install
make check
```

**Kết quả:** dòng cuối là `check: ok`. Nếu một bước đỏ ngay trên app mới khởi tạo, báo đội AIOps.

### Bước 3. Chạy app

```sh
cp configs/.env.local.example configs/.env.local
make up
make migrate seed
make run
```

`make up` bật PostgreSQL và OpenFGA (thêm Redis với Django) bằng Docker, rồi tạo store OpenFGA và ghi id vào `configs/.env.local` (`make fga-init`). `make seed` nạp 8 ghi chú mẫu. `make run` chạy backend và Vite cùng lúc; với Django còn chạy Celery worker và beat.

> [!NOTE]
> Với FastAPI, `make run` không chạy worker Hatchet, để trang mẫu lên nhanh. Cần thử việc nền thì chạy thêm `make hatchet-up` (một lần) rồi `make run-worker` ở terminal khác.

### Bước 4. Mở trang mẫu

Mở `http://127.0.0.1:5173/`.

**Kết quả:** trang "Ghi chú" hiện danh sách 8 ghi chú mẫu, góc trên hiện user `an`, nhóm `team-aiops`, `aiops-users`. Đây là user giả trong biến `DEV_IDENTITY` của `configs/.env.local`, vì máy bạn không có gateway gửi header đăng nhập.

Thử API bằng user khác:

```sh
curl -s -H 'x-aiops-username: nguyen.van.a' -H 'x-aiops-groups: aiops-users, ,team-aiops,' \
     http://127.0.0.1:8000/api/v1/me
```

```json
{"username":"nguyen.van.a","groups":["aiops-users","team-aiops"],"can_write":true,"sources":[{"name":"openfga","state":"ok","checked_at":"…","detail":null}]}
```

Bạn đã có một app chạy được. Từ đây sửa code trong `backend-*/` và `web/`.

<a id="cau-truc-repo"></a>
## Cấu trúc repo

```text
peak-shaving/
├── backend-fastapi/       # hoặc backend-django/
├── web/                   # Vue 3 + Vite + TypeScript
├── configs/
│   ├── .env.example       # mọi biến môi trường; secret để trống
│   └── .env.local.example # chép thành .env.local (không commit)
├── deploy/                # compose để chạy local
├── mk/<backend>.mk        # lệnh riêng của backend
├── openapi.json           # sinh từ code bằng make openapi
├── Makefile
├── HANDOVER.md            # checklist bàn giao, điền trước khi gửi
└── AGENTS.md              # luật cho agent (Claude Code, OpenCode) nếu bạn dùng
```

<a id="lenh-hay-dung"></a>
## Lệnh hay dùng

| Lệnh | Làm gì |
| --- | --- |
| `make install` | cài gói Python và npm từ file lock |
| `make check` | lint, type, test, kiểm OpenAPI, kiểm bundle; phải xanh trước khi bàn giao |
| `make fmt` | tự sửa format và lỗi lint sửa được |
| `make test-int` | test với PostgreSQL thật (cần `make up`) |
| `make up` / `make down` | bật / tắt dịch vụ Docker |
| `make migrate` / `make seed` | tạo bảng / nạp dữ liệu mẫu |
| `make run` | chạy app ở chế độ dev |
| `make openapi` | sinh lại `openapi.json` và type TypeScript sau khi đổi API |
| `make help` | liệt kê mọi lệnh |

> [!NOTE]
> Trong repo starter (trước `make init`), hai backend dùng chung database `autocab` và store OpenFGA `autocab` trên máy bạn. Đổi `BACKEND` thì chạy `docker compose -f deploy/compose.yml -f deploy/compose.redis.yml down -v` rồi `make up` lại, nếu không `make migrate` của Django báo `relation "notes" already exists`. Sau `make init` chỉ còn một backend nên không gặp.

<a id="app-mau-co-gi"></a>
## App mẫu có gì

| Phần | Ở đâu | Thay bằng code của bạn |
| --- | --- | --- |
| Đọc user từ header `x-aiops-*`, `DEV_IDENTITY`; quyền qua OpenFGA | lib `aiops-auth`, `backend-*/authz/` | giữ nguyên lib, sửa model `authz/` theo app |
| Lỗi `application/problem+json` | `core/problems.py` | giữ nguyên, thêm slug khi cần |
| Một dòng log JSON mỗi request, `/livez`, `/readyz` | `core/http.py`, `main.py` (FastAPI); `core/`, `gunicorn.conf.py` (Django) | giữ nguyên |
| API `/api/v1/notes`: CRUD, phân trang `limit` + `cursor`, quyền ghi qua OpenFGA (người tạo, nhóm `team-aiops`) | `modules/notes/` (FastAPI), `notes/` (Django) | thay bằng tài nguyên của app |
| Việc nền "gửi lại ghi chú" qua Netchat, chạy lại không gửi trùng | `modules/notes/task.py` (Hatchet), `notes/tasks.py` (Celery) | thay bằng việc nền của app |
| 4 trang mẫu: danh sách, chi tiết, form, tổng quan | `web/src/pages/` | thay bằng trang của app |
| Khung trang, màu, font, component | `web/src/shell/`, `web/src/brand/`, `web/src/components/` | giữ nguyên |

Bộ màu đang chép từ portal (`TODO(@aiops/brand)`). Khi đội AIOps có lib và gói dùng chung, đội thay lúc nhận bàn giao; bạn không phải làm gì.

<a id="buoc-tiep-theo"></a>
## Bước tiếp theo

1. Đọc `AGENTS.md`, rồi sổ tay trong [docs/](docs/README.md): chọn stack, viết backend, việc nền, frontend.
2. Thay tài nguyên `notes` bằng tài nguyên của app.
3. `make check` xanh, điền `HANDOVER.md`, gửi repo cho đội AIOps.
