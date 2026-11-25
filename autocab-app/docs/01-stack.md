# Chọn stack

Trang này giúp bạn chọn backend cho app: FastAPI + Hatchet hoặc Django + Celery. Frontend luôn là Vue. Trang gồm cách chọn, bảng đối chiếu hai bên, phiên bản cần ghim và những thứ không dùng.

**Trong trang này**

1. [Xem hai đường backend](#hai-duong)
2. [Chọn đường cho app của bạn](#chon-duong)
3. [Đọc code của đường bên kia](#doi-chieu)
4. [Ghim phiên bản](#phien-ban)
5. [Tránh những thứ không dùng](#khong-dung)

### Trước khi bắt đầu

- Bạn đã đọc [Tổng quan](README.md#tong-quan) và [Cách app chạy trên platform](README.md#cach-app-chay-tren-platform).

> [!NOTE]
> Starter có sẵn cả hai đường (`backend-fastapi/`, `backend-django/`) cùng một `web/`. `make init BACKEND=fastapi|django NAME=<id>` giữ một đường, xoá đường kia ([Bắt đầu nhanh](README.md#bat-dau-nhanh)).

Ví dụ nhanh: bạn quen Django + Celery thì dùng **Django 5.2 + Django REST Framework + Celery**, frontend Vue. Bạn quen FastAPI hoặc muốn tác vụ hiện trên trang Tác vụ của portal thì dùng **FastAPI + worker Hatchet**, frontend Vue. Đội AIOps nhận bàn giao hai đường như nhau.

---

<a id="hai-duong"></a>
## 1. Xem hai đường backend

Platform nhận hai đường backend, dùng chung một frontend. Biết trước mỗi đường gồm những gì giúp bạn không chọn nhầm rồi phải viết lại.

| Phần | Đường A: FastAPI + Hatchet | Đường B: Django + Celery |
| --- | --- | --- |
| Ngôn ngữ, gói | Python 3.13, uv | Python 3.13, uv |
| Web framework | FastAPI | Django 5.2 LTS (`Django>=5.2,<5.3`) |
| API | router FastAPI, DTO pydantic | Django REST Framework + drf-spectacular (sinh OpenAPI) |
| Database | PostgreSQL qua lib `aiops-postgres`, SQL viết tay, migration SQL chỉ tiến | PostgreSQL qua Django ORM, Django migrations chỉ tiến |
| Việc nền | worker Hatchet (lib `aiops-orchestrator-hatchet`) | Celery worker, broker Redis |
| Lịch định kỳ | file `deploy/<env>/schedules.yaml` | Celery beat (`CELERY_BEAT_SCHEDULE` trong code) |
| Frontend | Vue 3 + Vite + TypeScript | Vue 3 + Vite + TypeScript (giống hệt) |
| Mẫu chạy được | `backend-fastapi/` của starter (API + worker Hatchet) | `backend-django/` của starter (API + Celery worker + beat) |

> [!IMPORTANT]
> Frontend **luôn** là Vue, kể cả app Django. Mọi app nằm trong portal phải trông như một sản phẩm (cùng màu, font, khung trang), và bộ nhận diện của đội viết bằng Vue. App Django chỉ trả JSON, không render HTML bằng Django template.

Starter Django không bật `django.contrib.admin`, `auth`, `sessions`: danh tính lấy từ header của gateway, app không có user hay phiên đăng nhập riêng. Xem dữ liệu local bằng `psql` hoặc công cụ database bạn quen.

---

<a id="chon-duong"></a>
## 2. Chọn đường cho app của bạn

Chọn đường theo việc app cần làm, không theo sở thích riêng. Chỉ đường A cho người dùng chạy tác vụ trên portal, nên chọn sai thì phải viết lại phần việc nền.

| Nếu app cần | Chọn |
| --- | --- |
| Người dùng chạy tay hoặc hẹn giờ một tác vụ **trên trang Tác vụ/Lịch của portal** | A. Portal chỉ biết gọi Hatchet |
| Việc nền chỉ diễn ra bên trong app (tính sau khi tải file, gửi tin lúc 10h, dọn dữ liệu) | A hoặc B |
| Bạn (hoặc đội của bạn) đã quen Django, cần ORM | B |
| API nhỏ, nhiều gọi hệ thống ngoài qua lib `aiops-*` | A |
| Chỉ chạy nền, không cần màn hình (gom dữ liệu định kỳ, gửi tin) | Không phải app: làm **worker** theo `SPEC.md` và mẫu `worker-alarm-digest/` |

> [!NOTE]
> Task Celery **không** hiện trên trang Tác vụ/Lịch của portal (ít nhất ở bản đầu). Đó là việc nền riêng của app. Người dùng vẫn bấm nút trong giao diện app để kích task Celery được.

---

<a id="doi-chieu"></a>
## 3. Đọc code của đường bên kia

Bảng dưới đặt khái niệm Django/Celery cạnh khái niệm tương ứng của FastAPI/Hatchet. Nó dành cho người quen một bên mà cần đọc code bên kia, ví dụ người quen Django đọc `backend-fastapi/` của starter.

### Tham chiếu: Django/Celery ↔ FastAPI/Hatchet

| Django + Celery | FastAPI + Hatchet | Ghi chú |
| --- | --- | --- |
| `settings.py` đọc `os.environ` | `Settings` (pydantic-settings) + `aiops_core.load_app_config` | cả hai đọc biến môi trường; file `configs/.env.<APP_ENV>` chỉ dùng khi chạy local |
| `urls.py` + `ViewSet`/`APIView` | `APIRouter` trong `modules/<tên>/router.py` | đường dẫn đều dưới `/api/v1` |
| `Serializer` | DTO pydantic trong `dto.py` | JSON `snake_case` |
| `Model` + ORM | repository trong `repo.py`, SQL viết tay qua `aiops-postgres` | FastAPI: SQL chỉ nằm ở repository |
| `services.py` (starter tách sẵn) | `service.py` | cả hai: view/router mỏng, nghiệp vụ ở service |
| `manage.py makemigrations` / `migrate` | file SQL `migrations/NNNN_*.sql` + `aiops_postgres.migrate()` | chỉ tiến, không sửa file đã áp |
| `DEFAULT_AUTHENTICATION_CLASSES` đọc header | dependency `CurrentUser` đọc header | 3 header `x-aiops-*` ([Đọc user đang gọi](03-backend.md#doc-user)) |
| `EXCEPTION_HANDLER` của DRF | `Problem` + exception handler | lỗi theo RFC 9457 `application/problem+json` ([Trả lỗi](03-backend.md#tra-loi)) |
| `manage.py spectacular --format openapi-json` | `make openapi` | sinh `openapi.json`, commit vào repo |
| `@shared_task` | `@hatchet.task(...)` trong `task.py` | input có `schema_version` |
| `autoretry_for`, `retry_backoff`, `max_retries` | `retries`, `backoff_factor`, `backoff_max_seconds` | không tự viết vòng retry |
| `soft_time_limit` / `time_limit` | `execution_timeout` | |
| `CELERY_BEAT_SCHEDULE` + `crontab()` | `deploy/<env>/schedules.yaml` (cron UTC) | beat: chỉ chạy **một** bản |
| broker Redis (key có tiền tố `<id>:`) | Hatchet engine của platform | bạn không cài engine trên cụm |
| `LOGGING_CONFIG = None` + `core/logging.setup_logging()`, tín hiệu `setup_logging` của Celery | `aiops_observability.setup()` | cùng một định dạng log JSON ([Ghi log](03-backend.md#ghi-log)) |
| `python manage.py test` / `pytest-django` | `pytest` | thống nhất dùng `pytest` cho cả hai ([Kiểm chất lượng code](06-chat-luong-code.md)) |

---

<a id="phien-ban"></a>
## 4. Ghim phiên bản

Ghim phiên bản trong `pyproject.toml` và `package.json`, khoá bằng `uv.lock`, `package-lock.json`. Mạng công ty không ra Internet, gói tải qua Nexus; ghim thì bản build hôm nay và tháng sau giống nhau.

### Tham chiếu: phiên bản (kiểm 02/11/2026)

| Gói | Bản |
| --- | --- |
| Python | 3.13 |
| Django | 5.2.x (LTS, hỗ trợ tới 04/2028) |
| djangorestframework | 3.18.x (hỗ trợ Django 5.2, Python 3.13) |
| drf-spectacular | 0.30.x |
| celery | 5.6.x (Python 3.13 cần Celery ≥ 5.5) |
| fastapi | ≥ 0.115 |
| hatchet-sdk | `>=1.42,<2` |
| vue / vite / typescript | 3.5.44 / 8.3.4 / 5.9.3 |
| tailwindcss / reka-ui | 4.3.3 / 2.11.0 |

Đã chạy thử: Django 5.2.18, Django REST Framework 3.18.3, Celery 5.6.3.

> [!TIP]
> Starter ghim sẵn các bản này trong `backend-*/pyproject.toml`, `web/package.json` và hai file lock. Cần gói ngoài danh sách: ghi vào [checklist bàn giao](08-ban-giao.md), đội AIOps kiểm gói có trên Nexus không.

---

<a id="khong-dung"></a>
## 5. Tránh những thứ không dùng

Bảng dưới liệt kê công cụ không dùng trong app trên platform và thứ dùng thay. Dùng chúng thì app không chạy được trong mạng kín, hoặc đội AIOps không nhận bàn giao.

### Tham chiếu: không dùng

| Không dùng | Vì sao | Dùng thay |
| --- | --- | --- |
| Django template, Jinja cho giao diện người dùng | giao diện phải theo bộ nhận diện chung | Vue trong `web/` |
| React, Angular, Streamlit cho app mới | một frontend chung, một bộ component | Vue |
| Gọi API, CDN, Google Fonts trên Internet lúc chạy | mạng công ty kín | lib `aiops-*`, font qua gói `@fontsource` |
| Tự làm trang đăng nhập, lưu mật khẩu | gateway đã đăng nhập cho bạn | đọc 3 header `x-aiops-*` |
| SQLite, MySQL | platform cấp PostgreSQL | PostgreSQL |
| Valkey, RabbitMQ làm broker | platform chỉ có Redis chung | Redis |

---

## Bước tiếp theo

- [Dùng tài nguyên có sẵn](02-tai-nguyen.md): lib, biến môi trường, cách cài gói trước khi tự viết.
- [Viết backend](03-backend.md): đọc user, kiểm quyền, trả lỗi, ghi log cho cả hai đường.
- [Viết việc nền và lịch](04-task.md): Celery hoặc Hatchet.
