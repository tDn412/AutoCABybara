# AGENTS.md — autocab

Repo này là một app web nội bộ chạy trên AIOps platform: backend Python, frontend Vue. Người viết app code ở đây, chạy được trên máy mình, rồi bàn giao source cho đội AIOps. Đội AIOps đưa app lên cụm và lên portal. Repo không chứa gì của phần đó.

Đọc file này trước mọi việc. Cần chi tiết thì mở trang trong `docs/` theo bảng ở cuối.

## 1. Repo này đang ở trạng thái nào

- Còn file `.starter`: đây là starter chưa init, có cả hai backend. Việc đầu tiên là `make init BACKEND=fastapi|django NAME=<id> [DEST=<dir>]`. `NAME` là id của app, ví dụ `peak-shaving`: chữ thường, số và gạch ngang. Id này dùng làm tên gói, tiền tố key Redis và đường dẫn trên portal, nên chọn một lần rồi không đổi.
- Không còn `.starter`: app đã init, chỉ còn một thư mục `backend-<x>/`. Phần nào dưới đây ghi cho backend còn lại thì bỏ qua.

`STARTER_VERSION` ghi bản starter mà app được dựng từ đó. Giữ nguyên file này, vì đội AIOps dựa vào nó khi nhận bàn giao.

## 2. Stack

| Phần | FastAPI | Django |
| --- | --- | --- |
| Backend | FastAPI + uvicorn, Pydantic 2 | Django 5.2 LTS + DRF 3.18 + drf-spectacular, gunicorn |
| Việc nền | worker Hatchet (`hatchet-sdk` 1.x) | Celery 5.6, broker Redis |
| Database | PostgreSQL qua `aiops-postgres` (psycopg 3), migration SQL chỉ tiến | PostgreSQL qua Django ORM, Django migrations chỉ tiến |
| Phân quyền | OpenFGA qua `aiops-auth[authz]` | như FastAPI |
| Frontend | Vue 3 + Vite + TypeScript, Tailwind 4, TanStack Query, icon `~icons/lucide/*` | như FastAPI |

Chung cho cả hai: Python 3.13 + uv; Node 22 trở lên. Phiên bản chính xác ghi trong `backend-*/pyproject.toml`, `uv.lock`, `web/package.json`. Thêm gói mới thì ghim phiên bản và ghi lý do vào `HANDOVER.md`, vì máy chủ chỉ cài được gói đã có trên Nexus của công ty.

## 3. Ở đâu có gì

| Việc | FastAPI | Django |
| --- | --- | --- |
| Một module nghiệp vụ | `backend-fastapi/src/autocab/modules/<x>/{router,service,repo,dto,task}.py` | `backend-django/<x>/{views,services,repository,serializers,models,tasks}.py` |
| Hạ tầng dùng chung | `backend-fastapi/src/autocab/core/` | `backend-django/core/`, `backend-django/config/settings.py` |
| Model phân quyền | `backend-fastapi/authz/model.fga` (+ `model.json`, `seed.yaml`) | `backend-django/authz/` |
| Chữ tiếng Việt cho người dùng | `messages.vi.toml` cạnh code | như FastAPI |
| Mẫu đọc theo | module `notes` (danh sách, chi tiết, sửa, xoá, việc nền gửi lại note) | app `notes` |

Frontend: `web/src/pages/` (4 trang mẫu), `web/src/components/{ui,common}/`, `web/src/shell/` (`AppShell`), `web/src/brand/`, `web/src/api/schema.d.ts` (sinh từ OpenAPI). Config: `configs/.env.example` (mọi biến, có chú thích), `configs/.env.local` (của riêng máy bạn). Docker cho máy local: `deploy/compose*.yml`.

Phụ thuộc đi một chiều: router/view → service → repository. Lý do: test service không cần HTTP, và đổi DB không chạm API.

## 4. Danh tính và phân quyền (`aiops-auth`)

App không có trang đăng nhập và không có bảng user. Gateway của platform đăng nhập người dùng rồi gửi cho app 3 header `x-aiops-*`. Lib `aiops-auth` đọc 3 header này thành `Identity` (username, tên hiển thị, group). Thiếu header thì trả 401. Lý do: có một chỗ đăng nhập duy nhất và một danh bạ duy nhất cho mọi app.

```python
# FastAPI: app.py calls aiops_auth.fastapi.install(app); a route takes CurrentUser
from aiops_auth.fastapi import CurrentUser

@router.get("/notes/{note_id}")
def get_note(note_id: uuid.UUID, user: CurrentUser, service: Service) -> NoteDetailOut: ...
```

```python
# Django: settings DEFAULT_AUTHENTICATION_CLASSES = ["aiops_auth.django.AiopsHeaderAuthentication"]
class NoteDetailView(APIView):
    permission_classes = (IsAuthenticated,)   # request.user is an aiops_auth.Identity
```

Quyền chi tiết hỏi OpenFGA qua `authz.check(user, relation, object)`. Lệnh này gọi **trong service**, ngay trước mỗi lần đọc hoặc ghi. Lý do: người dùng gọi thẳng API được, nên ẩn nút ở frontend không phải là chặn.

```python
# service, both backends (FastAPI raises Problem.forbidden, Django PermissionDenied)
if not self._authz.check(user, "writer", APP_OBJECT):      # APP_OBJECT = "app:autocab"
    raise Problem.forbidden("requires writer on app")
self._authz.write(writes=[TupleKey(f"user:{user.username}", "owner", f"note:{note_id}")])
```

Luật:

- Thêm loại quyền mới thì sửa `authz/model.fga`, sinh lại `model.json`, thêm tuple nền vào `seed.yaml`, rồi chạy `make fga-init`. `make check` sẽ đỏ nếu hai file model không khớp nhau.
- Group được gửi kèm mỗi lần `check`, nên không ghi tuple cho group. Group admin của platform (`AUTH_ADMIN_GROUPS`, mặc định `aiops-admins`) luôn có mọi quyền. Lib tự cộng phần này, app không viết thêm gì.
- OpenFGA không trả lời thì lib ném `AuthzUnavailableError`. Khi ghi: trả 503, nguồn `openfga`. Khi đọc: vẫn trả dữ liệu, nhưng field quyền (`can_write` ở `/me`, `can_edit` ở chi tiết note) là `null`, và `sources` báo `openfga` lỗi. Frontend thấy `null` thì ẩn nút. Lý do: OpenFGA lỗi không được trông giống "không có quyền".
- Việc nền (Hatchet, Celery): truyền `identity.to_dict()` trong payload, worker dựng lại bằng `Identity.from_dict()`, rồi `check` lại trước khi ghi.
- Chạy local: `APP_ENV=local` + `DEV_IDENTITY="an,team-aiops;aiops-users"` (username, rồi các group cách nhau bằng `;`) trong `configs/.env.local` thay cho 3 header. Ngoài `local`, lib bỏ qua biến này.

## 5. Luật backend

- Lỗi trả `application/problem+json`, với `type` = `urn:aiops:problem:<slug>`, có `title` tiếng Việt lấy từ `messages.vi.toml`. Lý do: frontend và portal hiện lỗi theo cùng một kiểu.
- Hệ thống ngoài (OpenFGA, Netchat, API nội bộ) lỗi thì nói rõ nguồn nào lỗi (`sources` hoặc problem có `source`). Lý do: danh sách rỗng hay số 0 trông giống dữ liệu thật.
- API ở `/api/v1/...`, chỉ JSON. Đổi API thì chạy `make openapi` rồi commit `openapi.json` và `web/src/api/schema.d.ts`. `make check` so hai file này với code.
- Log: dùng `logging.getLogger(__name__)` với `extra={"event": "snake_case_event"}`. Mỗi lượt việc nền có đúng một dòng INFO `task_run_finished`, bước con ở DEBUG. Log ghi id nghiệp vụ (`note_id`), không ghi nội dung, token hay dữ liệu cá nhân. Lý do: log đi vào hệ thống chung và ai trong đội vận hành cũng đọc được.
- Migration chỉ tiến. Migration đã chạy thì thêm migration mới, không sửa cái cũ. Django còn có `makemigrations --check` trong `make check`. Lý do: lab và prod không migrate lùi.
- Việc nền phải idempotent theo khoá nghiệp vụ lưu trong bảng của app (mẫu: lease khi gửi lại note). Lý do: Hatchet và Celery đều có thể chạy lại một lượt.
- Config đọc từ biến môi trường qua `configs/`. Thêm biến thì thêm vào `configs/.env.example`. Secret để trống và có dòng `# secret: <tên>` phía trên. Giá trị thật chỉ nằm trong `configs/.env.local`, file này không commit.
- `/livez` không gọi gì bên ngoài. `/readyz` ping PostgreSQL (Django ping thêm Redis), không ping OpenFGA.
- Code `.py`, tên bảng, cột, log viết bằng tiếng Anh, file `.py` chỉ ASCII. Chữ cho người dùng nằm trong `messages.vi.toml`, fixture và `.vue`.

## 6. Luật frontend và bộ nhận diện

Mọi app dùng chung một bộ nhận diện với portal, vì app hiện trong iframe của portal và phải trông như một phần của nó.

- Màu chỉ lấy từ token trong `web/src/brand/tokens.css`, dùng qua class Tailwind (`bg-primary`, `text-muted-foreground`, `border-border`…). Có cả bản sáng lẫn tối. ESLint chặn mã hex trong code, `tests/unit/brand-contrast.spec.ts` kiểm tương phản WCAG AA.
- Nút chính là `bg-primary` (đỏ). Nút xoá hoặc khoá dùng `variant="destructive"` (nút viền màu `danger`) và **luôn có icon**. `tests/unit/destructive-icon.spec.ts` quét mọi `.vue`. Lý do: nút xoá phải phân biệt được với nút chính mà không cần nhìn màu.
- Badge có 6 tone: `ok`, `warn`, `info`, `danger`, `neutral`, `accent`. Viền focus dùng token `focus`. `bg-accent` là nền hover xám, không phải màu nhấn.
- Component lấy từ `web/src/components/ui/` và `common/`, icon từ `~icons/lucide/*`. Trang mới dựng theo một trong 4 mẫu ở `web/src/pages/` và đặt trong `AppShell`. Điều hướng của app là tab ngang dưới thanh trên.
- Gọi API qua client sinh từ `schema.d.ts` + TanStack Query. Hiện đủ 4 trạng thái: đang tải, rỗng, lỗi (kèm nguồn lỗi), có dữ liệu.
- Thư viện mới phải có trong danh sách cho phép của ESLint. Muốn thêm thì ghi vào `HANDOVER.md`, không tự thêm.

## 7. Mạng kín

App chạy trong mạng không có Internet. Lúc chạy: không gọi CDN, không tải Google Fonts, không gọi API công cộng. Font và icon đã đóng gói sẵn. `make check` có bước `bundle-check`: bundle web chứa URL `http(s)` ra ngoài thì đỏ. Image trong `deploy/` ghim theo digest.

## 8. Lệnh

`make help` liệt kê mọi lệnh. Các lệnh hay dùng:

- `make install`: cài gói Python và npm từ lock file.
- `make up`, sau đó `make run`: chạy PostgreSQL, OpenFGA (Django thêm Redis), rồi API + Vite. FastAPI chạy worker riêng: `make hatchet-up`, `make hatchet-token`, `make run-worker`.
- `make check`: lint, type, test, OpenAPI, bundle. **Phải xanh** trước khi coi một việc là xong.
- `make test-int`: test với PostgreSQL và OpenFGA thật. Cần `make up` trước.
- `make fmt`, `make openapi`, `make seed`, `make fga-init`.

Máy ngoài mạng công ty: chép thư mục `wheelhouse/` của zip starter (wheel của các lib `aiops-*`) vào gốc repo, rồi chạy `make install check WHEELHOUSE=wheelhouse`. Thêm `WHEELHOUSE=wheelhouse` vào mọi lệnh có chạy Python, và `REGISTRY_PREFIX=docker.io/` vào `make up`. `wheelhouse/` nằm trong `.gitignore`. Hướng dẫn dùng từng lib: `docs/libs/<lib>.md`.

## 9. Bàn giao

Xong việc thì điền `HANDOVER.md` đủ các mục và chạy `make check` + `make test-int` xanh. Repo bàn giao không chứa `configs/.env.local`, `.venv`, `node_modules`.

Phần thuộc đội AIOps (merge, deploy, `kubectl`, sửa lib `aiops-*`, sửa SecurityPolicy hay registry) để nguyên. Cần thay đổi ở đó thì ghi vào `HANDOVER.md`.

## 10. Cần X thì đọc

| Cần | Đọc |
| --- | --- |
| Chọn FastAPI hay Django, phiên bản đã ghim | [docs/01-stack.md](docs/01-stack.md) |
| Lib `aiops-*` nào làm gì, biến môi trường, cài gói ngoài mạng | [docs/02-tai-nguyen.md](docs/02-tai-nguyen.md) |
| API của một lib (`aiops-auth`, `aiops-netchat`, `aiops-llm`…) | [docs/libs/aiops-auth.md](docs/libs/aiops-auth.md), các file khác cùng thư mục |
| Đọc user, kiểm quyền, OpenFGA, problem+json, log, database, health | [docs/03-backend.md](docs/03-backend.md) |
| Việc nền: Hatchet, Celery, beat, claim/lease | [docs/04-task.md](docs/04-task.md) |
| Trang mới, luật giao diện, nhúng trong portal, giao diện tối | [docs/05-frontend.md](docs/05-frontend.md) |
| `make check` đỏ, viết test | [docs/06-chat-luong-code.md](docs/06-chat-luong-code.md) |
| Chạy local, đăng nhập giả, dữ liệu mẫu, lỗi hay gặp | [docs/07-chay-cuc-bo.md](docs/07-chay-cuc-bo.md) |
| Checklist bàn giao | [docs/08-ban-giao.md](docs/08-ban-giao.md) |
| Câu hỏi nhanh, lý do của từng luật | [docs/tra-cuu.md](docs/tra-cuu.md) |
| Tổng quan, bắt đầu nhanh | [docs/README.md](docs/README.md), [README.md](README.md) |
