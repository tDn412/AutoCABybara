# Chạy thử trên máy mình

Trang này giúp bạn chạy cả app trên máy mình: bật database bằng Docker, đăng nhập bằng user giả, chạy từng phần để debug, nạp dữ liệu mẫu. Máy bạn không cần gateway, Keycloak hay cụm.

**Trong trang này**

1. [Chạy app bằng một lệnh](#chay-app)
2. [Bật dịch vụ bằng compose](#dich-vu-compose)
3. [Đăng nhập bằng user giả](#dang-nhap-gia)
4. [Chạy từng phần để debug](#chay-tung-phan)
5. [Chạy việc nền](#chay-viec-nen)
6. [Nạp dữ liệu mẫu](#du-lieu-mau)
7. [Sửa lỗi hay gặp](#hay-gap)

### Trước khi bắt đầu

- Máy bạn có Docker (có `docker compose`), uv, Node; danh sách đủ ở [Bắt đầu nhanh](README.md#bat-dau-nhanh).
- Bạn đã chạy `make install`.

> [!NOTE]
> Starter có sẵn `deploy/compose.yml` (PostgreSQL, OpenFGA), `deploy/compose.redis.yml` (Redis, Django), `deploy/compose.hatchet.yml` (hatchet-lite, FastAPI), `configs/.env.local.example` và mọi đích `make` dưới đây. Máy ngoài mạng công ty: thêm `WHEELHOUSE=<thư mục>` vào lệnh `make` có chạy Python, `REGISTRY_PREFIX=docker.io/` vào `make up` và `make hatchet-up`.

---

<a id="chay-app"></a>
## 1. Chạy app bằng một lệnh

`make run` chạy backend và Vite cùng lúc; với Django còn chạy Celery worker và Celery beat. Bạn thấy app chạy đủ các phần mà chỉ cần nhớ bốn lệnh.

### Bước 1. Tạo file cấu hình local

```sh
cp configs/.env.local.example configs/.env.local   # edit DEV_IDENTITY if needed
```

### Bước 2. Bật dịch vụ, tạo bảng, nạp dữ liệu mẫu

```sh
make up        # PostgreSQL, OpenFGA (+ Redis for Django) in Docker, then make fga-init
make migrate   # FastAPI: SQL files; Django: python manage.py migrate
make seed      # 8 sample notes
```

### Bước 3. Chạy app

```sh
make run       # FastAPI: API + Vite; Django: API + Celery worker + Celery beat + Vite
```

Ctrl C dừng mọi tiến trình cùng lúc.

> [!NOTE]
> Với FastAPI, `make run` **không** chạy worker Hatchet, để trang mẫu lên nhanh mà không cần engine Hatchet. Cần việc nền thì xem [Chạy việc nền](#chay-viec-nen).

### Bước 4. Mở trang mẫu

Mở `http://127.0.0.1:5173/`.

**Kết quả:** trang "Ghi chú" hiện 8 ghi chú mẫu, góc trên hiện user `an` với nhóm `team-aiops`, `aiops-users` (lấy từ `GET /api/v1/me`). Đó là user giả trong `DEV_IDENTITY`, xem [Đăng nhập bằng user giả](#dang-nhap-gia).

---

<a id="dich-vu-compose"></a>
## 2. Bật dịch vụ bằng compose

`make up` bật các dịch vụ app cần bằng `deploy/compose.yml`. Chỉ những thứ app đọc ghi trực tiếp mới có trong compose; phần còn lại có cách thay trên máy bạn.

### Tham chiếu: compose có gì

| Dịch vụ | File | FastAPI + Hatchet | Django + Celery | Địa chỉ trên máy bạn |
| --- | --- | --- | --- | --- |
| PostgreSQL 16 | `deploy/compose.yml` | có | có | `127.0.0.1:5452`, user/mật khẩu `app_starter` (đổi theo `NAME`) |
| OpenFGA (kiểm quyền) | `deploy/compose.yml` | có | có | `http://127.0.0.1:8095`; `make up` tự gọi `make fga-init` ([Chạy và test với OpenFGA](03-backend.md#chay-openfga)) |
| Redis 8 | `deploy/compose.redis.yml` | không | có, `make up` tự thêm | `127.0.0.1:6389`, không mật khẩu, không user ACL |
| hatchet-lite | `deploy/compose.hatchet.yml` | có, bật riêng bằng `make hatchet-up` | không | giao diện `http://localhost:8288`, gRPC `localhost:7277` |

Cổng chỉ mở trên `127.0.0.1`, mật khẩu là giá trị giả cho máy local. Image ghim phiên bản và digest, mặc định tải qua Nexus.

> [!TIP]
> Ở máy ngoài mạng công ty, chạy `make up REGISTRY_PREFIX=docker.io/` (và `make hatchet-up REGISTRY_PREFIX=docker.io/`) để tải image từ Docker Hub.

### Tham chiếu: thứ không có trong compose

Không có trong compose: gateway, Keycloak, Netchat, DCIM, LLM. Bạn không cần chúng để chạy app:

| Thứ thật trên cụm | Local thay bằng |
| --- | --- |
| Gateway đăng nhập, gửi header `x-aiops-*` | `DEV_IDENTITY` ([Đăng nhập bằng user giả](#dang-nhap-gia)) |
| Netchat, DCIM, LLM | để trống biến `NETCHAT_*`, `DCIM_*`, `LLM_*` thì app báo nguồn chưa cấu hình; muốn gọi thật thì dùng máy trong mạng công ty và giá trị đội AIOps đưa |
| OpenTelemetry Collector | `OTEL_SDK_DISABLED=true` |

---

<a id="dang-nhap-gia"></a>
## 3. Đăng nhập bằng user giả

Khi `APP_ENV=local` và request không có header `x-aiops-username`, backend dùng user trong `DEV_IDENTITY`. Máy bạn không có gateway gửi header thật, nên đây là cách thử app như một user đã đăng nhập.

### Bước 1. Đặt user giả

```sh
# configs/.env.local
APP_ENV=local
# username, then groups separated by ; (keep the quotes)
DEV_IDENTITY="an,team-aiops;aiops-users"
```

> [!WARNING]
> Giữ ngoặc kép. Không có ngoặc, khi Makefile nạp file bằng `set -a; . file`, shell hiểu `;` là hết lệnh: `DEV_IDENTITY` chỉ còn `an,team-aiops` và shell cố chạy lệnh `aiops-users`.

### Bước 2. Thử với user khác bằng header

Không cần sửa file: gửi header thẳng, header luôn thắng `DEV_IDENTITY`.

```sh
# user without any group
curl -s -H 'x-aiops-username: khong.nhom' http://127.0.0.1:8000/api/v1/me
# user who may read but not write notes
curl -s -X POST -H 'content-type: application/json' -d '{"title":"Trạm TR-HNI-0042"}' \
     -H 'x-aiops-username: nguyen.van.a' -H 'x-aiops-groups: aiops-users' \
     http://127.0.0.1:8000/api/v1/notes
```

**Kết quả:** lệnh đầu trả `{"username":"khong.nhom","groups":[],"can_write":false,"sources":[{"name":"openfga","state":"ok",…}]}`; lệnh hai trả `403` với `detail` `requires writer on app`.

### Bước 3. Thử trường hợp chưa đăng nhập

Đặt `DEV_IDENTITY=` (rỗng) để thử đường `401`.

> [!IMPORTANT]
> `DEV_IDENTITY` chỉ dùng khi `APP_ENV=local`; đặt nó với `APP_ENV` khác thì backend không khởi động. Trên cụm, thiếu header luôn là `401`. Cách backend đọc header ở [Đọc user đang gọi](03-backend.md#doc-user).

---

<a id="chay-tung-phan"></a>
## 4. Chạy từng phần để debug

`make run` chạy hết; khi cần, bạn chạy riêng từng phần trong terminal của nó. Tách ra thì đặt breakpoint, đọc log của một phần dễ hơn.

### Tham chiếu: lệnh chạy từng phần

| Phần | FastAPI | Django |
| --- | --- | --- |
| API | `make run-api` = `python -m <gói> api --reload`; health ở `localhost:8081` | `make run-api` = `python manage.py runserver 127.0.0.1:8000`; không có cổng health |
| Việc nền | `make run-worker` (cần `make hatchet-up`); health ở `localhost:8082` | `make run-celery` = `celery -A config worker -l INFO`; health ở `localhost:8082` |
| Lịch | `make schedules-sync ENV=local DRY_RUN=1` để xem trước | `make run-beat` (file trạng thái ở `.run/`) |
| Web | `make run-web` (`cd web && npm run dev`) | `make run-web` |

Các đích `make` tự đặt `APP_ENV=local` và chạy trong thư mục backend bằng `uv run`. Gọi tay thì nhớ `cd backend-<tên>` và `APP_ENV=local uv run ...`.

> [!WARNING]
> FastAPI không có biến `app` cấp module, nên `uvicorn <gói>.app:app` không chạy được. API khởi động qua `python -m <gói> api`: lệnh này nạp config, log, pool database và cổng health trước.

Vite chuyển tiếp `/api` sang `http://127.0.0.1:8000` (`server.proxy` trong `web/vite.config.ts`, đổi bằng biến `API_URL`), nên frontend gọi `/api/v1/...` như khi chạy thật.

> [!TIP]
> Log đọc dễ hơn khi chạy local: `LOG_FORMAT=console`.

---

<a id="chay-viec-nen"></a>
## 5. Chạy việc nền

Việc nền chạy ở tiến trình riêng. Chạy thử local thì thấy dòng `task_run_finished` trước khi bàn giao.

### Bước 1. Bật engine (chỉ FastAPI)

```sh
make hatchet-up      # once: hatchet-lite in Docker, token written to .run/hatchet.env
```

**Kết quả:** dòng cuối `hatchet-up: UI http://localhost:8288 (admin@example.com / Admin123!!), token in .run/hatchet.env`. Tài khoản này là mặc định của hatchet-lite, chỉ có trên máy bạn. Token không bao giờ in ra màn hình.

### Bước 2. Chạy worker

**FastAPI.** `make run-worker` ở một terminal riêng (đọc token từ `.run/hatchet.env`).

**Django.** `make run` đã chạy Celery worker và beat. Chạy riêng: `make run-celery`, `make run-beat`.

> [!NOTE]
> Không đặt `NETCHAT_BASE_URL` thì task mẫu `note-resend` kết thúc `skipped` với `reason_code` `netchat_not_configured`. Muốn gửi Netchat thật thì dùng máy trong mạng công ty và giá trị đội AIOps đưa.

---

<a id="du-lieu-mau"></a>
## 6. Nạp dữ liệu mẫu

App nên có một lệnh nạp vài bản ghi mẫu. Người nhận bàn giao chạy thử được ngay mà không phải tự nhập dữ liệu.

`make seed` nạp 8 ghi chú mẫu; chạy lại nhiều lần không sinh bản trùng (id cố định).

- **FastAPI:** `python -m <gói> seed` chạy file `tests/fixtures/notes_seed.sql` (`ON CONFLICT DO NOTHING`).
- **Django:** `python manage.py loaddata notes/fixtures/notes_seed.json`.

Thay tài nguyên `notes` bằng tài nguyên của app thì sửa luôn file mẫu.

> [!CAUTION]
> Dữ liệu mẫu là dữ liệu **giả hoặc đã làm sạch**: không có số thuê bao, tên, email người thật.

---

<a id="hay-gap"></a>
## 7. Sửa lỗi hay gặp

Bảng dưới gom các lỗi hay gặp khi chạy local. Tra theo triệu chứng trước khi hỏi đội AIOps.

### Tham chiếu: lỗi hay gặp

| Triệu chứng | Nguyên nhân | Cách sửa |
| --- | --- | --- |
| `uv sync` treo hoặc không tìm thấy `aiops-core` | máy ngoài mạng công ty, không tới Nexus | thêm `WHEELHOUSE=<thư mục>` vào lệnh `make` ([Dùng tài nguyên có sẵn](02-tai-nguyen.md#cai-goi)) |
| `uv.lock` đổi sau khi cài bằng `WHEELHOUSE` | lock ghi đường dẫn wheelhouse và PyPI công khai | bình thường; đội AIOps khoá lại qua Nexus khi nhận bàn giao |
| `docker compose` không kéo được image | như trên | `make up REGISTRY_PREFIX=docker.io/` |
| Backend dừng ngay: `APP_ENV: required` (FastAPI) hoặc `ImproperlyConfigured: APP_ENV=''` (Django) | chạy tay mà không đặt `APP_ENV` | chạy qua `make`, hoặc thêm `APP_ENV=local` trước lệnh |
| Mọi API trả `401` | `DEV_IDENTITY` rỗng hoặc thiếu ngoặc kép | kiểm `configs/.env.local`: `DEV_IDENTITY="an,team-aiops;aiops-users"` |
| `run-worker: no token, run make hatchet-up first` | chưa bật hatchet-lite local | `make hatchet-up` |
| Không có gì ở `localhost:8081` khi chạy Django | `runserver` không mở cổng health | bình thường; health của Django chỉ có dưới gunicorn |
| Celery worker không nhận task | worker và Django đọc `CELERY_BROKER_URL` khác nhau, hoặc khác `global_keyprefix` | cả hai đọc cùng `configs/.env.local` |
| Trang trắng khi mở dưới `/a/<id>/` | đường dẫn viết cứng `/assets/...` | dùng `import.meta.env.BASE_URL` ([Viết frontend](05-frontend.md#nhung-portal)) |

---

## Bước tiếp theo

- [Kiểm chất lượng code](06-chat-luong-code.md#make-check): `make check` gồm những bước nào, sửa bước đỏ thế nào.
- [Bàn giao app](08-ban-giao.md): checklist 10 mục và mẫu `HANDOVER.md`.
