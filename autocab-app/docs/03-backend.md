# Viết backend

Trang này hướng dẫn các việc mọi backend trên platform đều phải làm: đọc user đang gọi, kiểm quyền, đọc cấu hình, ghi log, trả lỗi, thiết kế API, làm việc với database, health check. Mỗi việc có code cho cả FastAPI và Django.

**Trong trang này**

1. [Đọc user đang gọi](#doc-user)
2. [Kiểm quyền](#kiem-quyen)
3. [Đọc cấu hình và secret](#cau-hinh)
4. [Ghi log](#ghi-log)
5. [Trả lỗi](#tra-loi)
6. [Thiết kế API và sinh OpenAPI](#api)
7. [Làm việc với database](#database)
8. [Xử lý khi hệ thống ngoài không trả lời](#nguon-ngoai)
9. [Ghi lại thao tác sửa](#audit)
10. [Thêm health check](#health-check)
11. [Giới hạn của môi trường chạy](#gioi-han)

### Trước khi bắt đầu

- Bạn đã chạy được app mẫu theo [Bắt đầu nhanh](README.md#bat-dau-nhanh).
- Bạn đã chọn backend ở [Chọn stack](01-stack.md).

> [!NOTE]
> Starter đã viết sẵn code cho mục 1–6 và 10, giống nhau ở hai backend. Trang này giải thích code đó làm gì để bạn sửa đúng chỗ. Đường dẫn FastAPI tính từ `backend-fastapi/src/<gói>/`, Django từ `backend-django/`. Output trong trang chép từ starter chạy trên Django 5.2.18, Django REST Framework 3.18.3, drf-spectacular 0.30.0.

---

<a id="doc-user"></a>
## 1. Đọc user đang gọi

Gateway đăng nhập thay app và gửi kèm mỗi request 3 header. Backend đọc chúng bằng lib `aiops-auth`, không tự viết code đọc header. App không có trang đăng nhập, không có bảng user.

```http
GET /api/v1/me HTTP/1.1
x-aiops-username: an
x-aiops-groups: WyJ0ZWFtLWFpb3BzIl0=
x-aiops-sub: 3f2a9c1e-7d4b-4e0a-9c55-1b2d3e4f5a6b
```

| Header | Ví dụ | Dùng làm |
| --- | --- | --- |
| `x-aiops-username` | `an` | ID của user: lưu vào bảng, ghi vào log, dùng để kiểm quyền |
| `x-aiops-groups` | `WyJ0ZWFtLWFpb3BzIl0=`, tức base64 của `["team-aiops"]` | nhóm của user, để kiểm quyền |
| `x-aiops-sub` | `3f2a9c1e-…` | ID không đổi của tài khoản, ghi vào audit |

Vì sao tin được header: gateway xoá mọi header `x-aiops-*` do trình duyệt tự gửi trước khi thêm header thật, và trên cụm chỉ gateway gọi được tới app. Phần này đội AIOps cấu hình; bạn không phải làm gì trong code.

> [!NOTE]
> Starter đã dùng lib ở cả hai backend. Output trong mục 1 và 2 chép từ starter FastAPI; Django trả cùng JSON, trừ `detail` của 401 khi thiếu header (lỗi mặc định của Django REST Framework).

### Bước 1. Cài lib

Starter đã khai sẵn trong `pyproject.toml`. App tự dựng thì thêm:

```sh
uv add "aiops-auth[fastapi,authz]"     # FastAPI + Hatchet
uv add "aiops-auth[django,authz]"      # Django REST Framework + Celery
```

Extra `[authz]` cho phần kiểm quyền bằng OpenFGA ở [mục 2](#quyen-chi-tiet). Lib không đọc file `.env`; app nạp cấu hình như ở [Đọc cấu hình và secret](#cau-hinh).

### Bước 2. Nối lib vào app

**FastAPI.** Gọi `install()` một lần khi tạo app, rồi khai tham số `user: CurrentUser` ở route. Starter làm ở `app.py` và `modules/me/router.py`:

```python
from aiops_auth import AuthConfig
from aiops_auth.fastapi import CurrentUser, install


def auth_config(settings: Settings) -> AuthConfig:          # core/config.py
    return AuthConfig(
        app_env=settings.app_env,
        dev_identity=settings.dev_identity,
        admin_groups=tuple(settings.auth_admin_groups.split(",")),
    )


install(app, auth_config(resources.settings))                # app.py, create_app()


@router.get("/me", operation_id="getMe")
def get_me(user: CurrentUser, authz: AuthzDep) -> MeOut:
    ...  # user.username, user.groups, user.sub
```

Mọi field của `AuthConfig` lấy từ `Settings` của app, nên lib không tự đọc biến môi trường nào và cấu hình nằm ở một chỗ.

**Django.** Khai lớp xác thực trong `config/settings.py`. `request.user` là `aiops_auth.Identity`, không có lớp user riêng:

```python
APP_ENV = os.environ["APP_ENV"]                 # local | dev | prod
DEV_IDENTITY = os.environ.get("DEV_IDENTITY", "")
AUTH_ADMIN_GROUPS = [g.strip() for g in os.environ.get("AUTH_ADMIN_GROUPS", "aiops-admins").split(",") if g.strip()]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["aiops_auth.django.AiopsHeaderAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "UNAUTHENTICATED_USER": None,
    ...
}
```

Không có `django.contrib.auth` trong `INSTALLED_APPS`. Trong view, đọc `request.user.username`, `request.user.groups`.

> [!WARNING]
> Đừng thay lớp xác thực của lib bằng lớp tự viết thiếu `authenticate_header()`. Thiếu hàm đó, Django REST Framework trả **403** thay vì **401** khi thiếu header, mà frontend dựa vào 401 để biết "chưa đăng nhập".

### Bước 3. Thử bằng curl

```sh
curl -s http://127.0.0.1:8000/api/v1/me -H 'x-aiops-username: an' \
     -H 'x-aiops-groups: WyJ0ZWFtLWFpb3BzIl0='
curl -si http://127.0.0.1:8000/api/v1/me      # with DEV_IDENTITY= (empty) in .env.local
```

**Kết quả:**

```text
{"username":"an","groups":["team-aiops"],"can_write":true,"sources":[{"name":"openfga","state":"ok","checked_at":"2026-11-03T08:25:15.209299+07:00","detail":null}]}

HTTP/1.1 401 Unauthorized
www-authenticate: Bearer realm="aiops"
{"type":"urn:aiops:problem:unauthenticated","title":"Chưa đăng nhập","status":401,"detail":"missing x-aiops-username","instance":"/api/v1/me"}
```

`can_write` là kết quả kiểm quyền ở [mục 2](#quyen-chi-tiet).

<a id="dev-identity"></a>
### Bước 4. Chạy local không có gateway

Trên máy bạn không có gateway, nên đặt một user giả trong `configs/.env.local`:

```sh
APP_ENV=local
DEV_IDENTITY="an,team-aiops;aiops-users"     # username,group1;group2
```

Backend dùng user này khi request không có `x-aiops-username`. Header luôn thắng: gửi header thì `DEV_IDENTITY` bị bỏ qua. Đặt `DEV_IDENTITY=` (rỗng) để thử trường hợp 401.

> [!WARNING]
> Luôn đặt `DEV_IDENTITY` trong nháy kép. Không có nháy, lệnh nạp file kiểu `set -a; . configs/.env.local` tách ở dấu `;` và báo `aiops-users: command not found`.

> [!IMPORTANT]
> `DEV_IDENTITY` chỉ có tác dụng khi `APP_ENV=local`. `DEV_IDENTITY` khác rỗng mà `APP_ENV` khác `local` thì backend không khởi động, để user giả không bao giờ lọt lên cụm.

<a id="truyen-user-worker"></a>
### Bước 5. Truyền user sang việc nền

Worker không nhận header. Khi API gửi một task thay mặt user, gửi kèm `user.to_dict()` trong payload, rồi ở worker dựng lại bằng `Identity.from_dict()`. Starter không có ví dụ này trong code (task gửi lại note không cần user), nên hai đoạn dưới là mẫu để bạn chép.

**Hatchet worker:**

```python
from typing import Any

from aiops_auth import Identity
from pydantic import BaseModel


class StationReportInput(BaseModel):
    schema_version: int = 1
    station_id: str
    user: dict[str, Any]               # Identity.to_dict() of the caller


# API side
await station_report.aio_run_no_wait(
    StationReportInput(station_id="TR-HNI-0042", user=user.to_dict())
)


# Worker side
@hatchet.task(name="station-report", input_validator=StationReportInput)
def station_report(input: StationReportInput, ctx: Context) -> dict[str, Any]:
    user = Identity.from_dict(input.user)          # ValueError on bad data
    if not authz.check(user, "can_view", f"station:{input.station_id}"):
        raise NonRetryableException("caller lost can_view on the station")
    ...
```

**Celery worker:**

```python
# API side (notes/views.py or a service)
build_station_report.delay({"station_id": "TR-HNI-0042", "user": request.user.to_dict()})


# Worker side
@shared_task(bind=True, name="station-report")
def build_station_report(self: Task, payload: dict[str, Any]) -> dict[str, Any]:
    user = Identity.from_dict(payload["user"])
    if not get_authz().check(user, "can_view", f"station:{payload['station_id']}"):
        return {"status": "skipped", "reason_code": "forbidden"}
    ...
```

`from_dict()` kiểm dữ liệu như khi đọc header (username, giới hạn nhóm, `sub`) và ném `ValueError` khi sai. Nhóm trong payload là ảnh chụp lúc gửi task. Vì vậy worker kiểm lại quyền bằng OpenFGA trước khi làm, vì user có thể đã mất quyền trong lúc task nằm chờ.

### Tham chiếu: luật đọc header

| Trường hợp | Kết quả | `detail` |
| --- | --- | --- |
| Thiếu `x-aiops-username` hoặc chỉ có khoảng trắng, không có `DEV_IDENTITY` | 401 | `missing x-aiops-username` (Django: lỗi mặc định của DRF) |
| Username không khớp `^[a-zA-Z0-9._@-]{1,64}$` | 401 | `invalid x-aiops-username` |
| `x-aiops-groups` dài hơn 4096 ký tự hoặc quá 100 nhóm | 401 | `invalid x-aiops-groups` |
| `x-aiops-sub` dài hơn 256 ký tự | 401 | `invalid x-aiops-sub` |
| `x-aiops-groups` là base64 của mảng JSON (gateway gửi kiểu này) | giải mã thành danh sách nhóm | |
| `x-aiops-groups` là chuỗi cách bằng dấu phẩy (khi thử bằng curl) | tách, bỏ khoảng trắng, mục rỗng, mục trùng | |
| Thiếu `x-aiops-groups` | user không có nhóm nào | |
| Có header và có `DEV_IDENTITY` | header thắng | |

Mọi câu trả lời 401 có header `WWW-Authenticate: Bearer realm="aiops"`. Thân lỗi theo dạng của [Trả lỗi](#tra-loi).

---

<a id="kiem-quyen"></a>
## 2. Kiểm quyền

Mọi kiểm quyền nằm ở backend, trong từng API. Frontend chỉ ẩn nút cho gọn. Vì sao: người dùng gọi thẳng API bằng `curl` được, nút ẩn không chặn được gì.

Có hai mức. Kiểm theo nhóm là đủ khi cả một nhóm người có cùng quyền ("trưởng ca được duyệt"). Quyền theo từng đối tượng ("người tạo sửa được ghi chú của mình", "trưởng trạm chỉ thấy trạm của mình") đi qua OpenFGA.

> [!IMPORTANT]
> Admin của platform (nhóm trong `AUTH_ADMIN_GROUPS`, mặc định `aiops-admins`) luôn qua mọi kiểm quyền, ở cả hai mức. Lib tự cộng quyền này; app không được tắt, kể cả app chứa dữ liệu bảo mật, vì đội AIOps cần vào mọi app để xử lý sự cố.

<a id="kiem-nhom"></a>
### Bước 1. Kiểm theo nhóm

**FastAPI.** Gọi `require_group()` đầu route ghi. Lấy cấu hình qua `AuthConfigDep`, để danh sách nhóm admin đến từ `AUTH_ADMIN_GROUPS`:

```python
from aiops_auth.fastapi import AuthConfigDep, CurrentUser, require_group


@router.post("/stations/{station_id}/approve")
def approve(station_id: str, user: CurrentUser, auth: AuthConfigDep) -> StationOut:
    require_group(user, "peak-shaving-operators", auth)    # 403 unless member or admin
    ...
```

**Django.** Tạo lớp con của `InGroup` cho từng nhóm:

```python
from aiops_auth.django import InGroup
from rest_framework.permissions import IsAuthenticated


class IsOperator(InGroup):
    group = "peak-shaving-operators"
    safe_methods_pass = True          # GET/HEAD/OPTIONS: any identified user


class StationView(APIView):
    permission_classes = (IsAuthenticated, IsOperator)
```

**Kết quả:** user không thuộc nhóm nhận `403` dạng `application/problem+json`, `detail` `requires group peak-shaving-operators`.

<a id="quyen-chi-tiet"></a>
### Bước 2. Viết model quyền

Quyền theo đối tượng khai bằng một model OpenFGA ở `authz/model.fga` của backend. Model mẫu của starter:

```text
model
  schema 1.1

type user

type group
  relations
    define member: [user]

type app
  relations
    define writer: [user, group#member]

type note
  relations
    define app: [app]
    define owner: [user]
    define can_edit: owner or writer from app
```

Đọc model này như sau. `writer` của app tạo được ghi chú và sửa, xoá mọi ghi chú. Người tạo (`owner`) sửa, xoá được ghi chú của mình. Ai vào được app thì đọc được mọi ghi chú, nên đọc không hỏi OpenFGA.

Ai là `writer` nằm ở `authz/seed.yaml`, nạp vào mọi store khi khởi tạo:

```yaml
tuples:
  - {user: "group:team-aiops#member", relation: writer, object: "app:app-starter"}
```

Sửa model xong, sinh lại file JSON và commit cả hai file:

```sh
fga model transform --file authz/model.fga > authz/model.json
```

`make check` có test so hai file (`aiops_auth.authz.fga_dsl.assert_same`), nên quên sinh lại thì check đỏ. Test này không cần cài `fga`.

> [!WARNING]
> Model không được dùng `but not` hay `and`. Lib chia danh sách nhóm dài thành nhiều câu hỏi gửi OpenFGA, và hai toán tử này cho kết quả sai khi bị chia.

### Bước 3. Hỏi quyền trong code

Tạo một client `Authz` cho mỗi tiến trình rồi dùng ở service. `check()` trả `True` hoặc `False`; `list_objects()` trả các đối tượng user có quyền.

**FastAPI.** Starter giữ client trong `Resources` và đưa vào route qua `AuthzDep` (`core/deps.py`). Kiểm nằm ở `NoteService` (`modules/notes/service.py`):

```python
def _require_writer(self, user: Identity) -> None:
    if not self._authz.check(user, "writer", "app:app-starter"):
        raise Problem.forbidden("requires writer on app")
```

**Django.**

```python
from core.authz import CAN_EDIT, get_authz   # starter: one client per process


if not get_authz().check(request.user, CAN_EDIT, f"note:{note_id}"):
    raise PermissionDenied("requires can_edit on note")
```

`get_authz()` của starter (`core/authz.py`) tạo client lần đầu dùng và tạo lại client mới trong tiến trình con sau khi gunicorn hay Celery fork. Vì sao: client OpenFGA giữ pool kết nối, dùng chung pool của tiến trình cha sau fork thì request lẫn nhau. Đừng thay bằng `@functools.cache`.

Lấy danh sách: `authz.list_objects(user, "can_edit", "note")` trả `["note:0c9e…", ...]`.

**Kết quả:** `nguyen.van.a` (chỉ ở nhóm `aiops-users`) tạo ghi chú thì nhận:

```json
{"type":"urn:aiops:problem:forbidden","title":"Không có quyền","status":403,"detail":"requires writer on app","instance":"/api/v1/notes"}
```

> [!NOTE]
> Đừng ghi nhóm của user thành tuple trong OpenFGA. Lib gửi nhóm trong header kèm mỗi câu hỏi, nên đổi nhóm ở danh bạ có hiệu lực ngay mà không phải đồng bộ.

### Bước 4. Ghi và xoá tuple cùng dữ liệu

Khi tạo một đối tượng có quyền riêng, ghi tuple của nó **trong cùng transaction DB**, trước khi commit. Vì sao: ghi tuple lỗi thì bản ghi rollback theo, không có ghi chú "mồ côi" mà không ai sửa được.

**FastAPI** (`NoteService.create`):

```python
def grant(new: NoteRow) -> None:
    self._authz.write(writes=[
        TupleKey(f"user:{user.username}", "owner", f"note:{new.note_id}"),
        TupleKey("app:app-starter", "app", f"note:{new.note_id}"),
    ])

row = self._repo.create(title=data.title, body=data.body,
                        created_by=user.username, before_commit=grant)
```

**Django:**

```python
with transaction.atomic():
    note = Note.objects.create(title=data["title"], created_by=request.user.username)
    get_authz().write(writes=[
        TupleKey(f"user:{request.user.username}", "owner", f"note:{note.pk}"),
        TupleKey("app:app-starter", "app", f"note:{note.pk}"),
    ])
```

Khi xoá thì làm ngược lại: xoá bản ghi và commit trước, rồi mới xoá tuple. Xoá tuple lỗi thì ghi log WARNING `authz_tuple_orphan` và vẫn trả 204, vì tuple trỏ vào bản ghi đã mất không mở thêm quyền nào.

<a id="openfga-loi"></a>
### Bước 5. Xử lý khi OpenFGA không trả lời

OpenFGA không trả lời (mạng, timeout, lỗi 5xx, sai key) thì lib ném `AuthzUnavailableError`. Không bao giờ coi lỗi này là "không có quyền": người dùng sẽ tưởng mình bị thu quyền.

- **Khi ghi** (tạo, sửa, xoá): để lỗi đi lên. Bộ chuyển lỗi của starter trả 503 `source-unavailable` với `"source": "openfga"`.
- **Khi đọc** (`/me` trả `can_write`, chi tiết ghi chú trả `can_edit`): bắt lỗi, trả `null` và báo nguồn lỗi; dữ liệu vẫn đọc được. Bắt cả `AuthzRequestError` (lớp cha chung là `AuthzError`), ghi log WARNING, vì `AUTHZ_STORE_ID` hay model sai cũng sinh lỗi này, và trang không được sập chỉ vì không hỏi được quyền.

```python
try:
    can_write: bool | None = authz.check(user, "writer", "app:app-starter")
    state = "ok"
except AuthzError:                  # AuthzUnavailableError or AuthzRequestError
    can_write, state = None, "unavailable"
```

**Kết quả** khi OpenFGA tắt:

```text
GET /api/v1/me
{"username":"an","groups":["team-aiops"],"can_write":null,"sources":[{"name":"openfga","state":"unavailable","checked_at":"2026-11-03T08:25:15.266036+07:00","detail":null}]}

POST /api/v1/notes
{"type":"urn:aiops:problem:source-unavailable","title":"Nguồn dữ liệu không trả lời","status":503,"detail":"permission service is not reachable","instance":"/api/v1/notes","source":"openfga"}
```

Frontend thấy `null` thì ẩn nút ghi và hiện khung lỗi nguồn.

> [!IMPORTANT]
> Đừng đưa OpenFGA vào `/readyz`. OpenFGA sập mà pod bị gỡ khỏi Service thì cả luồng đọc cũng ra 503, trong khi app vẫn đọc được dữ liệu. Starter chỉ kiểm PostgreSQL (thêm Redis với Django) ở `/readyz`.

> [!WARNING]
> Kết quả `check()` được cache 5 giây trong mỗi tiến trình (`AUTHZ_CHECK_CACHE_TTL_S`). Thu quyền của ai đó thì tiến trình khác có thể còn cho qua tối đa 5 giây; tiến trình vừa gọi `write()` thấy ngay.

<a id="chay-openfga"></a>
### Bước 6. Chạy và test với OpenFGA

`make up` bật OpenFGA cùng PostgreSQL rồi tự gọi `make fga-init`. Lệnh này tạo store, nạp `authz/model.json`, ghi tuple trong `authz/seed.yaml` và điền `AUTHZ_STORE_ID`, `AUTHZ_MODEL_ID` vào `configs/.env.local`. Chạy lại an toàn; sửa model thì chạy lại `make fga-init`.

Unit test dùng `FakeAuthz`, tính quyền từ chính `model.json` của app và từ chối tuple mà OpenFGA thật sẽ từ chối:

```python
from aiops_auth.authz.testing import FakeAuthz

authz = FakeAuthz(
    json.loads(Path("authz/model.json").read_text()),
    admin_groups=("aiops-admins",),
    tuples=[("group:team-aiops#member", "writer", "app:app-starter")],
)
authz.set_unavailable()      # every call raises AuthzUnavailableError
```

`make test-int` chạy với OpenFGA thật, mỗi phiên test một store tạm. `FakeAuthz` không giả cache 5 giây, nên luật về cache chỉ kiểm được ở test tích hợp.

### Tham chiếu: biến môi trường

| Biến | Bắt buộc | Mặc định | Ý nghĩa |
| --- | --- | --- | --- |
| `APP_ENV` | có | không có | `local`, `dev` hoặc `prod` |
| `DEV_IDENTITY` | không | rỗng | user giả `"username,group1;group2"`, chỉ khi `APP_ENV=local` |
| `AUTH_ADMIN_GROUPS` | không | `aiops-admins` | nhóm admin của platform, cách bằng dấu phẩy |
| `AUTHZ_API_URL` | có (`[authz]`) | | địa chỉ OpenFGA |
| `AUTHZ_STORE_ID` | có (`[authz]`) | | store của app; local do `make fga-init` điền |
| `AUTHZ_MODEL_ID` | không | rỗng = model mới nhất | |
| `AUTHZ_API_KEY` | không | | **secret**: preshared key của OpenFGA, không commit |
| `AUTHZ_TIMEOUT_S` | không | `3` | timeout mỗi lời gọi, giây; ghi đè từng lời gọi bằng `timeout_s=` |
| `AUTHZ_CHECK_CACHE_TTL_S` | không | `5` | cache kết quả `check()`, giây; `0` là tắt |

### Tham chiếu: lỗi của lib

| Lỗi | Khi nào | App trả |
| --- | --- | --- |
| thiếu, sai header | xem [luật đọc header](#doc-user) | 401 |
| `require_group`, `InGroup` không qua; `check()` trả `False` | thiếu quyền | 403 `forbidden` |
| `AuthzUnavailableError` | OpenFGA không trả lời | ghi: 503 `source-unavailable`, `"source": "openfga"`; đọc: `null` + nguồn lỗi |
| `AuthzRequestError` | OpenFGA từ chối câu hỏi (tuple sai model, store hay model sai): lỗi của app | ghi: 500 `internal`, không thử lại; đọc: `null` + log WARNING |

Mỗi app có store OpenFGA riêng. User trong tuple là `user:<username>`; không ghi group thành tuple, vì lib gửi group kèm mỗi câu hỏi. Tài liệu đầy đủ của lib: [aiops-auth](libs/aiops-auth.md).

---

<a id="cau-hinh"></a>
## 3. Đọc cấu hình và secret

Mọi cấu hình đến từ biến môi trường. Trên cụm, đội AIOps tạo ConfigMap và Secret theo đúng file `configs/.env.example` của bạn. Biến nào thiếu trong file đó là biến đội không biết để tạo.

### Bước 1. Khai biến trong `configs/.env.example`

Mỗi biến một dòng, có comment. Biến secret để **trống** và có dòng `# secret` ngay trên.

```sh
# local | dev | prod. With local, the backend loads configs/.env.local.
APP_ENV=local
# Port of /livez and /readyz (one per process; the worker uses its own when run locally).
HEALTH_PORT=8081
POSTGRES_HOST=localhost
POSTGRES_DB=peak_shaving
POSTGRES_USER=peak_shaving
# secret
POSTGRES_PASSWORD=
# secret
DJANGO_SECRET_KEY=
```

Giá trị thật trên máy bạn để ở `configs/.env.local` (chép từ `configs/.env.local.example`). File này không commit (đã có trong `.gitignore`).

> [!WARNING]
> Giá trị có `;` phải đặt trong ngoặc kép: `DEV_IDENTITY="an,team-aiops;aiops-users"`. Không có ngoặc, lệnh `set -a; . configs/.env.local` của shell hiểu `;` là hết lệnh và cắt mất phần nhóm.

### Bước 2. Đọc biến ở một chỗ duy nhất

**FastAPI.** `Settings` (pydantic-settings) trong `core/config.py`, nạp bằng `aiops_core.load_app_config`. Hàm này báo **mọi** biến sai cùng lúc khi khởi động. Biến của lib (`POSTGRES_*`, `NETCHAT_*`) do lib tự đọc; lệnh nào chỉ kiểm biến lệnh đó cần (`api`: postgres; `worker`: postgres, hatchet, netchat).

**Django.** Đọc trong `config/settings.py`. Đoạn đầu file của starter:

```python
# No default on purpose: a pod without APP_ENV must not start as "local" (DEV_IDENTITY,
# DEBUG). make targets set APP_ENV=local; the cluster sets it in the ConfigMap.
APP_ENV = os.environ.get("APP_ENV", "")
if APP_ENV not in ("local", "dev", "prod"):
    raise ImproperlyConfigured(
        f"APP_ENV={APP_ENV!r}: set APP_ENV to local, dev or prod (make targets set it to local)"
    )
if APP_ENV == "local":
    load_dotenv(REPO_DIR / "configs" / ".env.local", override=False)


def env(name: str, default: str | None = None, *, local: str | None = None) -> str:
    """Value of ``name``; ``local`` is the fallback only when APP_ENV=local."""
    ...

SECRET_KEY = env("DJANGO_SECRET_KEY", local="django-insecure-local-only")
DEBUG = APP_ENV == "local"
```

Biến thiếu mà không có mặc định thì Django dừng với `ImproperlyConfigured: missing environment variable <tên>`. Chỗ khác trong code đọc qua `django.conf.settings`, không gọi `os.environ` trực tiếp.

> [!IMPORTANT]
> `APP_ENV` **không có mặc định** ở cả hai backend. Thiếu `APP_ENV` thì app dừng ngay lúc khởi động, trước khi đọc `configs/.env.local`, để một pod quên đặt biến không chạy như máy local (bật `DEV_IDENTITY`, `DEBUG`). Các lệnh `make` tự đặt `APP_ENV=local`.

### Tham chiếu: biến môi trường của starter

| Biến | Backend | Ý nghĩa |
| --- | --- | --- |
| `APP_ENV` | cả hai | `local`, `dev` hoặc `prod`; bắt buộc |
| `APP_NAME` | cả hai | id của app, là field `service` trong log |
| `ROOT_PATH` | cả hai | tiền tố đường dẫn gateway phục vụ app, ví dụ `/a/peak-shaving`; rỗng là không có |
| `API_HOST`, `API_PORT` | cả hai | địa chỉ API lắng nghe (8000) |
| `HEALTH_PORT` | cả hai | cổng `/livez`, `/readyz` (8081) |
| `DEV_IDENTITY` | cả hai | user giả khi chạy local: `"username,nhóm1;nhóm2"`, có ngoặc kép |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` (secret) | cả hai | database của app |
| `POSTGRES_POOL_MAX` | FastAPI | số kết nối trong pool của một tiến trình (starter 10); worker cần ≥ số slot |
| `HATCHET_CLIENT_HOST_PORT`, `HATCHET_CLIENT_SERVER_URL`, `HATCHET_CLIENT_TLS_STRATEGY`, `HATCHET_CLIENT_TOKEN` (secret) | FastAPI | worker Hatchet |
| `NETCHAT_BASE_URL`, `NETCHAT_CHANNEL_ID`, `NETCHAT_BOT_TOKEN` (secret) | cả hai | task mẫu gửi Netchat; `NETCHAT_BASE_URL` rỗng thì task bỏ qua |
| `DJANGO_SECRET_KEY` (secret) | Django | Django bắt buộc có; local có giá trị giả |
| `DJANGO_ALLOWED_HOSTS` | Django | host Django trả lời, cách bằng dấu phẩy. Để trống trong `.env.example`; local mặc định `*`; `dev`/`prod` phải ghi host thật, để rỗng hoặc có `*` thì app không khởi động |
| `CELERY_BROKER_URL` (secret) | Django | Redis chung; URL chứa user và mật khẩu Redis của app |
| `WEB_CONCURRENCY` | Django | số worker gunicorn của API (2) |
| `FORWARDED_ALLOW_IPS` | Django | địa chỉ gunicorn tin header `X-Forwarded-*` (mặc định `*`: chỉ an toàn vì trên cụm chỉ gateway gọi tới pod) |
| `CELERY_BEAT_SCHEDULE_FILENAME` | Django | file trạng thái của Celery beat; mặc định `/tmp/celerybeat-schedule`, local `.run/celerybeat-schedule` |
| `LOG_LEVEL`, `LOG_FORMAT`, `OTEL_SDK_DISABLED` | cả hai | log ([Ghi log](#ghi-log)) |

> [!CAUTION]
> Không ghi giá trị secret vào repo, kể cả trong test, README hay lịch sử git. Đội AIOps kiểm lại khi nhận bàn giao.

---

<a id="ghi-log"></a>
## 4. Ghi log

Log của mọi app đổ về cùng một chỗ. Cùng định dạng thì người vận hành lọc được theo app, theo sự kiện, theo request mà không cần đọc code của bạn. Lib `aiops-observability` lo định dạng; bạn chỉ gọi `logging` như thường.

### Bước 1. Cấu hình log một lần khi khởi động

Starter làm sẵn bước này. Bạn chỉ cần biết nó nằm ở đâu khi thêm một tiến trình mới.

**FastAPI.** `main.py` gọi `aiops_observability.setup()` khi khởi động (hàm `start_telemetry`); worker Hatchet gọi `orch.setup_telemetry()`. Access log của uvicorn tắt (`access_log=False`).

**Django.** `config/settings.py` đặt `LOGGING_CONFIG = None` để Django không tự cài handler. Mọi điểm khởi động gọi `core.logging.setup_logging()` đúng một lần:

| Điểm khởi động | Gọi | `service` trong log |
| --- | --- | --- |
| `manage.py`, `config/wsgi.py`, `config/asgi.py` | `setup_logging()` | `<APP_NAME>` |
| `gunicorn.conf.py` | master: `setup_logging(otel=False)`; mỗi worker: `setup_after_fork()` trong hook `post_fork` | `<APP_NAME>` |
| `config/celery.py` | tín hiệu `setup_logging` (master, không OTel); tín hiệu `worker_process_init` (tiến trình con) | `<APP_NAME>-worker` |

Tiến trình master chỉ cấu hình log, không bật OTel; tiến trình con bật OTel sau khi fork, vì exporter OTel phải tạo trong tiến trình dùng nó.

**Celery worker.** Hai setting giữ Celery không đụng vào log: `CELERY_WORKER_HIJACK_ROOT_LOGGER = False` và nối tín hiệu `setup_logging`:

```python
# config/celery.py
@setup_logging.connect
def _setup_logging(**kwargs: Any) -> None:
    # Connecting this signal stops Celery from configuring logging.
    from django.conf import settings

    from core.logging import setup_logging as configure

    _ = settings.APP_ENV  # load settings first: configs/.env.local fills os.environ locally
    configure(WORKER_SUFFIX, otel=False)
```

Chạy worker bằng `celery -A config --quiet worker -l INFO`. `--quiet` đặt **trước** `worker`, để Celery không in banner ra stdout.

> [!NOTE]
> Vài dòng vẫn là chữ thường, không phải JSON: banner của Celery khi thiếu `--quiet`, và dòng `worker: Warm shutdown` lúc Celery dừng. Mọi dòng khác của gunicorn, Django, Celery đều là JSON (starter có test chạy gunicorn và Celery thật để kiểm).

### Bước 2. Ghi log trong code

```python
import logging

logger = logging.getLogger(__name__)

logger.info("upload parsed", extra={"event": "upload_parsed", "upload_id": upload_id, "station_count": 42})
```

**Kết quả** (một dòng JSON, xuống dòng ở đây cho dễ đọc):

```json
{"ts":"2026-11-02T10:00:01.234+07:00","level":"INFO","service":"peak-shaving","version":"0.1.0",
 "env":"dev","logger":"stations.service","layer":"service","event":"upload_parsed",
 "msg":"upload parsed","trace_id":"4bf9…","span_id":"00f0…","upload_id":"u-20261102-01","station_count":42}
```

Chạy local muốn đọc dễ hơn: đặt `LOG_FORMAT=console` (giá trị mặc định trong `.env.local.example`).

### Bước 3. Đọc dòng log của mỗi request

Starter ghi **đúng một** dòng INFO `event=http_request` cho mỗi request (FastAPI: `core/http.py`; Django: `core/http.py`, middleware `HttpMiddleware`). Dòng có `method`, `route` (mẫu đường dẫn có `/api/v1`, không có query), `status`, `duration_ms`, `request_id` và `username` khi biết user. Id của app nằm ở field `service`.

**Kết quả** (Django, `LOG_FORMAT=json`):

```json
{"ts": "2026-11-02T01:22:19.533Z", "level": "INFO", "service": "app-starter", "version": "0.1.0", "env": "local", "logger": "core.http", "layer": "app", "event": "http_request", "msg": "GET /api/v1/me 200", "trace_id": "", "span_id": "", "method": "GET", "route": "/api/v1/me", "status": 200, "duration_ms": 148.1, "request_id": "aeaadc5016674f9288661c836fa85a80", "username": "nguyen.van.a"}
```

`route` là mẫu như `/api/v1/notes/{note_id}`, nên lọc log theo API được mà không lộ id trong đường dẫn. `request_id` lấy từ header `x-request-id` nếu khớp `[A-Za-z0-9._-]{1,64}`, nếu không thì app tự sinh, và luôn trả lại trong header `x-request-id` của response. Không tự viết thêm dòng log cho mỗi request.

### Tham chiếu: luật ghi log

| Luật | Ví dụ đúng | Ví dụ sai |
| --- | --- | --- |
| `event` là tên `snake_case`, không đổi theo thời gian | `upload_parsed` | `Upload parsed OK!` |
| `msg` là câu cho người đọc | `upload parsed` | (bỏ trống) |
| ID đặt theo nghiệp vụ | `station_id`, `upload_id` | `id`, `uid` |
| Key trong `extra` không trùng thuộc tính của `LogRecord` | `file_name` | `filename`, `name`, `msg`, `args`, `module` |
| Không dùng `print`, không `logging.basicConfig` | `logger.info(...)` | `print(...)` |
| Không log secret, token, toàn bộ payload, dữ liệu cá nhân | `station_count` | `request.body` |

Mọi dòng log có sẵn các field `ts, level, service, version, env, logger, layer, event, msg, trace_id, span_id`. Chi tiết: [aiops-observability](libs/aiops-observability.md), mục "Log line contract".

---

<a id="tra-loi"></a>
## 5. Trả lỗi

Mọi lỗi trả cùng một định dạng, RFC 9457 (`application/problem+json`). Frontend của mọi app xử lý lỗi một kiểu, và người dùng thấy câu tiếng Việt thay vì trang lỗi trắng.

```http
HTTP/1.1 404 Not Found
Content-Type: application/problem+json

{"type": "urn:aiops:problem:not-found", "title": "Không tìm thấy", "status": 404,
 "detail": "station TR-HNI-0042", "instance": "/api/v1/stations/TR-HNI-0042"}
```

### Bước 1. Đọc bộ chuyển lỗi

Starter làm sẵn bộ chuyển lỗi ở `core/problems.py` của cả hai backend. Tiêu đề tiếng Việt đọc từ `core/messages.vi.toml` theo slug, vì file `.py` chỉ chứa ký tự ASCII ([Giới hạn của môi trường chạy](#gioi-han)).

**FastAPI.** Lớp `Problem` và các handler gắn bằng `install_handlers(app)` trong `app.py`. Lỗi kết nối database (`PostgresConnectionError`) và câu lệnh quá `statement_timeout` (`PostgresQueryError` có `timed_out`) thành 503.

**Django.** `problem_exception_handler` gắn qua `REST_FRAMEWORK["EXCEPTION_HANDLER"]`; lỗi ngoài view DRF (404 của URL lạ, 500 của Django) đi qua `handler400/403/404/500` trong `config/urls.py`. Phần chính, rút gọn:

```python
def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    path: str = context["request"].path
    if isinstance(exc, Problem):
        return _response(problem_body(path, exc.status_code, exc.slug, exc.problem_detail, exc.extensions))
    if isinstance(exc, exceptions.ValidationError):
        return _response(_validation_body(path, _flatten(exc.detail, ["body"])))
    if isinstance(exc, exceptions.ParseError):           # body is not valid JSON: 422, not 400
        return _response(_validation_body(path, [{"loc": ["body"], "msg": str(exc.detail)}]))
    if isinstance(exc, OperationalError | InterfaceError):  # PostgreSQL down or statement_timeout
        return _response(problem_body(path, 503, "source-unavailable",
                                      "database is not reachable", {"source": "postgres"}))
    ...  # other DRF exceptions -> slug by status; anything else -> 500 internal, logged
```

Bản đầy đủ: `backend-django/core/problems.py`. Django đặt `statement_timeout` 10 giây trong `DATABASES["default"]["OPTIONS"]`.

### Bước 2. Ném lỗi trong code

| Bạn muốn trả | FastAPI | Django |
| --- | --- | --- |
| 403 | `raise Problem.forbidden("...")` hoặc `require_group(...)` | `raise PermissionDenied()` hoặc permission class |
| 404 | `raise Problem.not_found("...")` | `raise NotFound("...")` |
| 409 | `raise Problem(409, "conflict", "...")` | `raise Conflict("...")` (`core/problems.py`) |
| 422 | pydantic tự trả; tự kiểm thì `raise Problem.invalid(["query", "cursor"], "...")` | `serializer.is_valid(raise_exception=True)` hoặc `Problem.invalid(...)` |
| 503 nguồn lỗi | `raise Problem.source_unavailable("dcim", "...")` | `raise Problem.source_unavailable("dcim", "...")` |

**Kết quả** khi gửi `limit=500`, và khi gửi body không phải JSON hợp lệ (Django):

```json
{"type":"urn:aiops:problem:validation-error","title":"Dữ liệu gửi lên không hợp lệ","status":422,"detail":"1 invalid field(s)","instance":"/api/v1/notes","errors":[{"loc":["query","limit"],"msg":"must be between 1 and 200"}]}
{"type":"urn:aiops:problem:validation-error","title":"Dữ liệu gửi lên không hợp lệ","status":422,"detail":"1 invalid field(s)","instance":"/api/v1/notes","errors":[{"loc":["body"],"msg":"JSON parse error - Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"}]}
```

`errors[].loc` bắt đầu bằng nơi đọc giá trị, giống nhau ở hai backend: `["body","title"]`, `["query","limit"]`, `["path","note_id"]`. `msg` là chữ tiếng Anh của framework, mỗi backend một kiểu; frontend chỉ dựa vào `loc`.

Lỗi không lường trước trả `500` với `type` `urn:aiops:problem:internal`, không kèm stack trace. Stack trace nằm trong log.

### Tham chiếu: bảng lỗi

| Tình huống | Status | Slug trong `type` | Field thêm |
| --- | --- | --- | --- |
| Thiếu hoặc sai danh tính | 401 | `unauthenticated` | header `WWW-Authenticate` |
| Không có quyền | 403 | `forbidden` | |
| Không có bản ghi | 404 | `not-found` | |
| Trùng, sai trạng thái | 409 | `conflict` | |
| Dữ liệu vào sai, JSON hỏng, `PATCH` gửi `null` | 422 | `validation-error` | `errors` |
| Ghi từ trang khác (CSRF) | 403 | `csrf` | |
| Body ghi không phải JSON | 415 | `unsupported-media-type` | |
| Database không trả lời hoặc quá `statement_timeout` | 503 | `source-unavailable` | `"source": "postgres"` |
| Hệ thống ngoài không trả lời | 503 | `source-unavailable` | `source` |
| OpenFGA không trả lời khi ghi | 503 | `source-unavailable` | `"source": "openfga"` |
| Lỗi không lường | 500 | `internal` | |

Tiêu đề của từng slug nằm ở `core/messages.vi.toml`, ví dụ `validation-error = "Dữ liệu gửi lên không hợp lệ"`. Thêm slug mới thì thêm tiêu đề vào file này; test `test_repo_layout` đỏ nếu thiếu.

---

<a id="api"></a>
## 6. Thiết kế API và sinh OpenAPI

API theo một bộ quy ước chung, và mô tả trong file `openapi.json` sinh từ code. Đội AIOps kiểm API bằng công cụ đọc file này; frontend sinh type TypeScript từ nó, nên đổi API mà quên sinh lại sẽ báo lỗi ngay khi build.

### Tham chiếu: quy ước

| Quy ước | Đúng | Sai |
| --- | --- | --- |
| Mọi API dưới `/api/v1` | `/api/v1/stations` | `/stations` |
| Tài nguyên số nhiều, đường dẫn `kebab-case` | `/api/v1/peak-windows` | `/api/v1/getPeakWindow` |
| JSON `snake_case` | `{"station_id": "TR-HNI-0042"}` | `{"stationId": "..."}` |
| `POST` tạo mới trả `201` kèm header `Location` (đường dẫn bản ghi mới) | `Location: /api/v1/notes/7c0e…` | `200` không có `Location` |
| `PATCH` chỉ gửi field cần đổi; gửi `null` là `422` | `{"title": "Trạm TR-HNI-0042"}` | `{"title": null}` để "xoá" |
| Phân trang bằng `limit` (mặc định 50, tối đa 200; quá 200 là `422`) và `cursor` | `{"items": [...], "next_cursor": "WyIyMDI2…"}` | `?page=3` |
| `next_cursor` là chuỗi mờ: client gửi lại nguyên văn, không tự ghép | `?cursor=<next_cursor>` | tự giải mã base64 |
| Giờ ISO 8601 có múi giờ, trả về `+07:00` | `2026-11-02T10:00:00+07:00` | `02/11/2026 10:00` |

Phân trang là keyset theo `(created_at, id)`, mới trước: thêm bản ghi giữa hai lần gọi không làm trang sau lặp hay sót.

> [!NOTE]
> Sửa bản ghi trong app mẫu theo kiểu "ghi sau thắng" (không có `If-Match`, không kiểm version), có chủ ý cho gọn. App mà hai người hay sửa cùng một bản ghi thì thêm cột version và trả `412` khi lệch.

### Bước 1. Cấu hình (chỉ Django)

Starter cấu hình sẵn trong `config/settings.py`:

```python
REST_FRAMEWORK = {
    ...,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "core.pagination.LimitCursorPagination",
}
SPECTACULAR_SETTINGS = {
    ...,
    "AUTHENTICATION_WHITELIST": [],     # the gateway authenticates: no security scheme
    "COMPONENT_SPLIT_PATCH": False,     # NoteUpdate, not PatchedNoteUpdate
    "POSTPROCESSING_HOOKS": ["drf_spectacular.hooks.postprocess_schema_enums",
                             "core.schema.contract_details"],
}
```

Ba setting này giữ tên schema và chi tiết OpenAPI giống backend FastAPI (`Location`, body bắt buộc, `ProblemBody` mở rộng được); hook nằm ở `core/schema.py`.

`LimitCursorPagination` (`core/pagination.py`) là lớp con của `CursorPagination` của DRF, nhưng làm keyset thật trên `(created_at, pk)`, trả `items` và `next_cursor`. View đi qua service thì dùng các hàm lẻ `parse_limit`, `parse_cursor`, `keyset`, `page_response` (mẫu: `notes/views.py`).

FastAPI không cần cấu hình thêm: OpenAPI sinh từ response model pydantic. Cursor của FastAPI ở `modules/notes/service.py` (`encode_cursor`, `decode_cursor`).

### Bước 2. Sinh `openapi.json` sau mỗi lần đổi API

```sh
make openapi
```

Lệnh này ghi `openapi.json` ở gốc repo và `web/src/api/schema.d.ts`. Commit cả hai file. Với Django, bên trong lệnh là `python manage.py spectacular --format openapi-json --validate --fail-on-warn`; với FastAPI là `python -m <gói>.openapi_dump`.

> [!NOTE]
> Trong chính repo starter (trước `make init`), mỗi backend giữ file riêng: `backend-<tên>/openapi.json` và `web/src/api/schema.<tên>.d.ts`. `make init` chuyển file của backend được giữ về hai đường dẫn trên.

> [!IMPORTANT]
> drf-spectacular chỉ mô tả được response khi view có serializer. Dùng `GenericAPIView` hoặc `ViewSet` có `serializer_class`, hoặc gắn `@extend_schema(responses=...)` cho `APIView` như `notes/views.py`. Thiếu thì `--fail-on-warn` làm `make check` đỏ.

<a id="csrf"></a>
### Bước 3. Giữ chặn ghi từ trang khác

Starter chặn mọi `POST`, `PUT`, `PATCH`, `DELETE` có thể đến từ trang khác (`csrf_problem` trong `core/http.py`, cả hai backend). Vì sao: trình duyệt tự gửi cookie đăng nhập của gateway, nên một trang lạ có thể gửi form tới app thay người dùng.

| Request ghi | Trả |
| --- | --- |
| `Sec-Fetch-Site` khác `same-origin`/`none`, hoặc `Origin` khác host của request | `403`, slug `csrf` |
| Có body mà `Content-Type` không phải `application/json` | `415`, slug `unsupported-media-type` |

Frontend gọi API cùng origin bằng `openapi-fetch` với body JSON nên không bị chặn. Django không dùng `CsrfViewMiddleware`: guard này thay nó.

**Kết quả** (gửi form thay vì JSON):

```json
{"type": "urn:aiops:problem:unsupported-media-type", "title": "Dữ liệu gửi lên phải là JSON", "status": 415, "detail": "request body must be application/json", "instance": "/api/v1/notes"}
```

---

<a id="database"></a>
## 7. Làm việc với database

App dùng PostgreSQL. Mỗi app một database và một role riêng, do đội AIOps tạo trên cụm. Migration chỉ đi tiến và chạy bằng lệnh riêng: trên cụm, migration chạy một lần trước khi app lên; nhiều bản app cùng tự migrate lúc khởi động sẽ tranh nhau.

### Bước 1. Kết nối

**FastAPI:** lib `aiops-postgres` đọc các biến `POSTGRES_*`, mỗi tiến trình một pool (`core/db.py`). SQL nằm trong `repo.py`. Route chạm database viết `def` (chạy trong threadpool, tối đa 40 luồng); `POSTGRES_POOL_MAX` từ 5 đến 10 là đủ cho app nội bộ.

**Django** (`config/settings.py`):

```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": env("POSTGRES_HOST", local="127.0.0.1"),
        "PORT": env("POSTGRES_PORT", "5432", local="5452"),
        "NAME": env("POSTGRES_DB", local="app_starter"),
        "USER": env("POSTGRES_USER", local="app_starter"),
        "PASSWORD": env("POSTGRES_PASSWORD", local=""),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        # A query running longer than 10 s is cancelled: 503 source-unavailable.
        "OPTIONS": {"connect_timeout": 5, "options": "-c statement_timeout=10000"},
    }
}
USE_TZ = True
TIME_ZONE = "Asia/Ho_Chi_Minh"
```

> [!NOTE]
> Starter nối thẳng PostgreSQL. Nếu đội AIOps cho app đi qua PgBouncer ở chế độ transaction: đặt `CONN_MAX_AGE` về `0` và chuyển `statement_timeout` sang role (`ALTER ROLE ... SET statement_timeout`), vì PgBouncer không chuyển tham số `options` lúc kết nối.

### Bước 2. Tạo và chạy migration

| | FastAPI | Django |
| --- | --- | --- |
| Tạo | thêm file `migrations/0004_add_station_note.sql` (số tiếp theo) | `python manage.py makemigrations` |
| Chạy | `make migrate` (gọi `aiops_postgres.migrate()`) | `make migrate` (`python manage.py migrate`) |
| Kiểm trong `make check` | test layout (file đánh số, chỉ tiến) | `python manage.py makemigrations --check --dry-run`: đổi model mà quên tạo migration thì thoát mã 1 |

> [!WARNING]
> Không sửa file migration đã chạy trên cụm, không migrate lùi. Đổi lớn thì tách nhiều bản: thêm cột mới, chép dữ liệu, bỏ cột cũ ở bản sau.

Cột giờ dùng `timestamptz` (Django: `DateTimeField` với `USE_TZ = True`). Không đọc bảng của app khác; cần thì ghi ở [checklist bàn giao](08-ban-giao.md#checklist) mục 7.

---

<a id="nguon-ngoai"></a>
## 8. Xử lý khi hệ thống ngoài không trả lời

Khi DCIM, LLM, Netchat hay hệ thống ngoài nào đó không trả lời, API phải nói rõ nguồn nào lỗi. Trả danh sách rỗng hay số 0 làm người dùng tưởng "không có gì" rồi quyết định sai.

| Loại thao tác | Trả |
| --- | --- |
| Ghi, và thao tác cần nguồn đó | `503` với `type` `urn:aiops:problem:source-unavailable` và `"source": "dcim"` |
| Đọc, ghép từ nhiều nguồn | phần dữ liệu có được, kèm danh sách `sources` nói nguồn nào lỗi |

```json
{"data": {"stations": [...]},
 "sources": [{"name": "dcim", "state": "unavailable", "checked_at": "2026-11-02T10:00:03+07:00",
              "detail": "connect timeout after 5s"}]}
```

Starter chưa có API ghép nhiều nguồn; mẫu phía backend là lớp `Envelope` trong `portal/api/src/aiops_portal/core/sources.py`. Phía frontend, starter có sẵn `SourceError` và `web/src/lib/sources.ts` (tên nguồn cho người đọc).

> [!CAUTION]
> Không viết `except Exception: return []`.

---

<a id="audit"></a>
## 9. Ghi lại thao tác sửa

Mọi thao tác thay đổi quan trọng (duyệt, xoá, đổi quyền, đổi cấu hình) phải trả lời được: ai, lúc nào, sửa gì, trước và sau ra sao. Khi có sự cố hay khiếu nại, đó luôn là câu hỏi đầu tiên.

Cách tối thiểu là một dòng log có `event` bắt đầu bằng `audit_`:

```python
logger.info("station approved", extra={
    "event": "audit_station_approved", "actor": user.sub, "username": user.username,
    "station_id": station_id, "before": {"status": "pending"}, "after": {"status": "approved"},
})
```

Nếu người dùng cần xem lịch sử ngay trong app, thêm bảng lịch sử và ghi vào đó **trong cùng transaction** với thay đổi.

---

<a id="health-check"></a>
## 10. Thêm health check

Mỗi tiến trình chạy lâu (API, Celery worker, worker Hatchet) mở hai đường dẫn trên một cổng riêng (`HEALTH_PORT`):

| Đường dẫn | Trả | Kubernetes dùng để |
| --- | --- | --- |
| `/livez` | luôn `200` khi tiến trình còn trả lời; **không** gọi database hay hệ thống ngoài | khởi động lại pod khi hỏng |
| `/readyz` | `200` khi mọi phụ thuộc ổn; `503 {"status":"unavailable","failing":["postgres"]}` khi có phụ thuộc lỗi; kết quả cache 10 giây | tạm ngừng gửi request tới pod |

Vì sao `/livez` không gọi database: database chập chờn sẽ làm mọi pod khởi động lại cùng lúc.

Lib `aiops-core` có sẵn `HealthServer`, chạy ở một thread riêng. Starter gắn sẵn; bảng dưới nói nó mở ở đâu, để mỗi pod chỉ có một cổng health.

| Tiến trình | Mở health ở | Kiểm |
| --- | --- | --- |
| FastAPI API (`python -m <gói> api`) | lifespan của app, trong tiến trình phục vụ request (`app.py`) | pool PostgreSQL mà request đang dùng |
| Worker Hatchet (`python -m <gói> worker`) | `orch.run_worker(health=HealthServer(...))` (`main.py`) | PostgreSQL, Hatchet |
| Django API dưới gunicorn | hook `when_ready` trong `gunicorn.conf.py`, ở **master**: một cổng dù bao nhiêu worker | PostgreSQL, Redis |
| Celery worker | tín hiệu `worker_ready` / `worker_shutdown` (`config/celery.py`) | PostgreSQL, Redis |
| Celery beat | không mở | Kubernetes tự khởi động lại |
| `manage.py runserver` (`make run-api` của Django) | không mở | |

**FastAPI** (`app.py`, rút gọn):

```python
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    health = HealthServer(health_port, resources.checks())   # {"postgres": ...}
    health.start()
    try:
        yield
    finally:
        health.stop()
        resources.close()
```

Với `api --reload`, health chạy ở tiến trình con của reloader, nên `/readyz` kiểm đúng pool phục vụ request.

**Django** (`gunicorn.conf.py` và `core/health.py`):

```python
def when_ready(server: Any) -> None:
    from core.health import start_health_server

    start_health_server("gunicorn-master")   # HealthServer(HEALTH_PORT, {"postgres": ..., "redis": ...})
```

Mỗi lần kiểm, `postgres_ping` và `redis_ping` mở một kết nối ngắn rồi đóng: master fork worker sau `when_ready`, kết nối giữ lại qua fork sẽ bị dùng chung.

> [!NOTE]
> `manage.py runserver` không mở cổng health: dev server tự khởi động lại bằng cách chạy lại chính nó, cổng sẽ bị mở hai lần. Muốn thử health của Django API thì chạy gunicorn; Celery worker chạy local (`make run-celery`) mở health ở cổng 8082.

**Kết quả** (FastAPI `make run-api`, hoặc Django dưới gunicorn):

```sh
curl -s localhost:8081/livez     # {"status": "ok"}
curl -s localhost:8081/readyz    # {"status": "ok"}; Redis tắt: 503 {"status": "unavailable", "failing": ["redis"]}
```

---

<a id="gioi-han"></a>
## 11. Giới hạn của môi trường chạy

| Giới hạn | Vì sao | Làm thế nào |
| --- | --- | --- |
| Không gọi Internet lúc chạy (API công cộng, CDN, tải model, tải file) | cụm không có đường ra Internet; đội AIOps chỉ mở đường tới hệ thống bạn khai | gọi hệ thống nội bộ qua lib `aiops-*`; liệt kê mọi hệ thống app gọi tới ở [checklist bàn giao](08-ban-giao.md#checklist) mục 7 |
| File `.py` chỉ chứa ký tự ASCII | tránh lỗi mã hoá trong công cụ và log; sửa câu chữ không phải sửa logic | chữ tiếng Việt cho người dùng để ở `messages.vi.toml`; dữ liệu test tiếng Việt để ở thư mục fixture; Django `verbose_name` viết tiếng Anh. `make check` có test kiểm |
| Code, tên bảng, cột, log bằng tiếng Anh | đồng bộ với mọi repo của đội | |
| Header bảo mật: Django đặt `SECURE_PROXY_SSL_HEADER`, `SECURE_CONTENT_TYPE_NOSNIFF`, `SECURE_REFERRER_POLICY = "same-origin"`; HSTS và `frame-ancestors` do gateway đặt | TLS kết thúc ở gateway; một chỗ đặt header cho mọi app | không tự thêm HSTS hay CSP trong app |
| Không có `X-Frame-Options: DENY` | portal nhúng app trong iframe | Django: starter không có `XFrameOptionsMiddleware`, test `test_no_contrib_auth_sessions_admin_or_xframe` canh; gateway đặt `frame-ancestors` |

## Bước tiếp theo

- [Viết việc nền](04-task.md): Celery hoặc Hatchet, chạy lại không làm trùng.
- [Kiểm chất lượng code](06-chat-luong-code.md): `make check` kiểm những gì trong trang này.
- [Bàn giao app](08-ban-giao.md): checklist 10 mục.
