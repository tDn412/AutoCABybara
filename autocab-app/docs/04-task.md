# Viết việc nền và lịch

Trang này hướng dẫn viết việc chạy nền (task) và lịch định kỳ cho app: bằng Celery nếu backend là Django, bằng Hatchet nếu backend là FastAPI. Mục tiêu chung: chạy lại bao nhiêu lần cũng không làm trùng việc.

**Trong trang này**

1. [Chọn công cụ việc nền](#chon-cong-cu)
2. [Theo sáu luật chung](#luat-chung)
3. [Cấu hình Celery](#celery-cau-hinh) (chỉ Django)
4. [Viết task Celery](#celery-task) (chỉ Django)
5. [Đặt lịch bằng Celery beat](#celery-beat) (chỉ Django)
6. [Chạy Celery trên máy mình](#celery-local) (chỉ Django)
7. [Viết task và lịch Hatchet](#hatchet) (chỉ FastAPI)
8. [Gửi ra hệ thống ngoài không trùng](#claim)
9. [Test việc nền](#test)

### Trước khi bắt đầu

- Bạn đã chọn backend ở [Chọn stack](01-stack.md).
- Bạn đã cấu hình log theo [Ghi log](03-backend.md#ghi-log) và nối database theo [Làm việc với database](03-backend.md#database).

> [!NOTE]
> Starter có sẵn một task mẫu ở mỗi backend: `note-resend` gửi lại một ghi chú vào Netchat, chạy lại không gửi trùng. Celery: `backend-django/notes/tasks.py`, cấu hình ở `config/celery.py` và `config/settings.py`. Hatchet: `backend-fastapi/src/<gói>/modules/notes/task.py`. Đã chạy thật trên Celery 5.6.3 và hatchet-lite v0.110.8.

Ví dụ: app "Tối ưu năng lượng" gửi tóm tắt vào Netchat lúc 10h sáng mỗi ngày. Hôm nay worker bị khởi động lại giữa chừng, task chạy lần hai. Kết quả đúng: Netchat chỉ nhận **một** tin cho ngày 02/11, log có đúng một dòng tổng kết mỗi lượt:

```json
{"event":"task_run_finished","layer":"task","task":"daily-report","report_date":"2026-11-02",
 "status":"ok","reason_code":"sent","duration_ms":1834,"external_calls":2}
{"event":"task_run_finished","layer":"task","task":"daily-report","report_date":"2026-11-02",
 "status":"skipped","reason_code":"already_sent","duration_ms":12,"external_calls":0}
```

Các mục dưới chỉ cách viết task để được kết quả đó.

---

<a id="chon-cong-cu"></a>
## 1. Chọn công cụ việc nền

Công cụ đi theo backend: Django dùng Celery, FastAPI dùng Hatchet. Chỉ task Hatchet hiện được trên trang Tác vụ/Lịch của portal, nên điều này quyết định người dùng có tự chạy được task hay không.

| Đường | Việc nền | Lịch | Hiện trên trang Tác vụ/Lịch của portal |
| --- | --- | --- | --- |
| Django | Celery worker | Celery beat | không (ít nhất ở bản đầu) |
| FastAPI | worker Hatchet | `deploy/<env>/schedules.yaml` | có, khi đội AIOps khai task vào registry |

Celery và Hatchet đều dùng được cho việc nền bên trong app. Cần người dùng tự chạy hoặc hẹn giờ trên portal thì phải là Hatchet ([Chọn đường cho app của bạn](01-stack.md#chon-duong)).

---

<a id="luat-chung"></a>
## 2. Theo sáu luật chung

Mọi task, Celery hay Hatchet, đều theo 6 luật dưới. Bỏ một luật là gặp lỗi thật: gửi trùng tin, task treo, hay không đếm được lượt lỗi.

### Tham chiếu: sáu luật

| # | Luật | Vì sao |
| --- | --- | --- |
| 1 | **Idempotent theo khoá nghiệp vụ**: chạy lại cùng khoá không làm lại việc đã xong | worker khởi động lại, retry, người bấm hai lần đều làm task chạy lần hai |
| 2 | **Một dòng log tổng kết INFO mỗi lượt** (`event=task_run_finished`), bước chi tiết ở DEBUG | đếm được lượt ok/lỗi theo thời gian mà không đọc từng bước |
| 3 | **Chỉ retry lỗi tạm thời** (mất kết nối, 5xx, timeout); lỗi dữ liệu thì ném lỗi, task dừng ngay | retry lỗi dữ liệu chỉ tốn thời gian. Cẩn thận: sau timeout hoặc rớt kết nối, hệ thống ngoài có thể **đã nhận** lời gọi; retry ngay sẽ gửi hai lần, trừ khi giữ khoá tới hết lease ([Gửi ra hệ thống ngoài không trùng](#claim)) |
| 4 | **Có timeout** cho mỗi task | task treo giữ chỗ worker mãi |
| 5 | **Input là dict có `schema_version`** | đổi input mà task cũ còn trong hàng đợi thì vẫn đọc được |
| 6 | **Lịch nằm trong code**, không tạo tay trên giao diện | lịch tạo tay không ai review, mất khi dựng lại |

Khoá nghiệp vụ là thứ xác định "cùng một việc": ngày báo cáo, khung giờ, `upload_id`.

> [!IMPORTANT]
> Lưu trạng thái của khoá trong **bảng của app** (cột unique), không dựa vào Redis hay engine.

---

<a id="celery-cau-hinh"></a>
## 3. Cấu hình Celery

Phần này nối Celery với Django và với Redis chung của platform. Cấu hình sai tiền tố key thì worker không đọc ghi được Redis trên cụm.

### Bước 1. Tạo app Celery

Starter có sẵn `config/celery.py` (rút gọn; phần log và health ở [Ghi log](03-backend.md#ghi-log), [Thêm health check](03-backend.md#health-check)):

```python
# config/celery.py
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("peak_shaving")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
```

```python
# config/__init__.py
from config.celery import app as celery_app

__all__ = ("celery_app",)
```

### Bước 2. Đọc biến `CELERY_*` trong `settings.py`

Starter đặt sẵn các giá trị dưới trong `config/settings.py`:

```python
CELERY_BROKER_URL = env("CELERY_BROKER_URL", local="redis://127.0.0.1:6389/0")  # secret on the cluster
CELERY_BROKER_TRANSPORT_OPTIONS = {
    "global_keyprefix": "peak-shaving:",      # every key starts with "<app id>:"
    "visibility_timeout": 3600,               # longer than the longest task (time_limit)
}
CELERY_TASK_IGNORE_RESULT = True              # no result backend: results live in the app tables
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True      # a worker killed mid-task: the task goes back to the queue
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_WORKER_MAX_TASKS_PER_CHILD = 1000      # recycle child processes (memory leaks)
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_TASK_TIME_LIMIT = 300
CELERY_TIMEZONE = TIME_ZONE                   # Asia/Ho_Chi_Minh
CELERY_WORKER_HIJACK_ROOT_LOGGER = False      # logging: see 03-backend.md#ghi-log
CELERY_WORKER_REDIRECT_STDOUTS = False
```

Redis là **Redis chung** của platform, nhiều app dùng chung. Mỗi app có một user Redis riêng chỉ được dùng key bắt đầu bằng `<id app>:`. Đội AIOps cấp user và điền `CELERY_BROKER_URL` trên cụm; local dùng Redis trong `deploy/compose.redis.yml`, không cần user ([Chạy thử trên máy mình](07-chay-cuc-bo.md)).

> [!IMPORTANT]
> `global_keyprefix` phải đúng bằng id app kèm dấu `:`, ví dụ `peak-shaving:`. `make init` đặt sẵn. Sai tiền tố thì user Redis của app không được phép dùng key đó.

### Bước 3. Không bật result backend

Không đặt `CELERY_RESULT_BACKEND`. Kết quả task ghi vào bảng của app. Vì sao: ít thứ trong Redis chung hơn, và kết quả còn sau khi Redis khởi động lại.

Nếu thật sự cần, đặt cả:

```python
CELERY_RESULT_BACKEND_TRANSPORT_OPTIONS = {"global_keyprefix": "peak-shaving:"}
```

---

<a id="celery-task"></a>
## 4. Viết task Celery

Task dưới gửi báo cáo ngày vào Netchat, theo đủ 6 luật chung. Viết đúng khung này thì chạy lại cùng ngày chỉ ra `already_sent`, không gửi trùng.

### Bước 1. Thêm bảng giữ khoá nghiệp vụ

```python
# reports/models.py
class ReportRun(models.Model):
    report_date = models.DateField(unique=True)           # the business key
    status = models.CharField(max_length=16)
    updated_at = models.DateTimeField(auto_now=True)
```

Tạo migration như ở [Làm việc với database](03-backend.md#database).

### Bước 2. Viết task

Khung theo task `note-resend` của starter: retry để Celery lo (`autoretry_for`), lỗi dữ liệu thì **ném lỗi** để task kết thúc `FAILURE`.

```python
# reports/tasks.py
from aiops_core import task_run
from aiops_netchat import NetchatConnectionError
from celery import Task, shared_task
from django.db import InterfaceError, OperationalError

# Errors Celery retries; every other exception fails the task at once.
RETRYABLE = (NetchatConnectionError, RetryableNetchatError, OperationalError, InterfaceError)


@shared_task(
    bind=True,
    name="daily-report",
    autoretry_for=RETRYABLE,
    max_retries=3,
    retry_backoff=2,
    retry_backoff_max=60,
    retry_jitter=True,
    soft_time_limit=240,
    time_limit=300,
)
def daily_report(self: Task, payload: dict[str, Any]) -> dict[str, Any]:
    with task_run("daily-report", run_id=str(self.request.id), attempt=self.request.retries + 1) as run:
        data = DailyReportInput.model_validate(payload)            # pydantic, has schema_version
        run.bind(report_date=data.report_date.isoformat())
        report, created = ReportRun.objects.get_or_create(
            report_date=data.report_date, defaults={"status": "running"}
        )
        if not created and report.status == "sent":
            run.finish(status="skipped", reason_code="already_sent")
            return {"status": "skipped"}
        send_report(data.report_date)          # Netchat 4xx raises: FAILURE, no retry
        report.status = "sent"
        report.save(update_fields=["status"])
        run.finish(status="ok", reason_code="sent")
        return {"status": "ok"}
```

Điểm cần nhớ:

- `get_or_create` trên cột unique: hai lượt cùng lúc thì chỉ một lượt tạo được bản ghi.
- `task_run` (lib `aiops-core`) ghi đúng một dòng `task_run_finished`; task ném lỗi thì dòng đó là ERROR kèm `error.*`.
- Lỗi tạm thời (`NetchatConnectionError`, lỗi HTTP có `retryable` đổi thành `RetryableNetchatError`, lỗi kết nối database) thì Celery tự retry với backoff và jitter. Lỗi dữ liệu (input sai, Netchat 4xx) ném ra, task kết thúc `FAILURE`; không `return` lặng lẽ, vì như vậy Celery ghi `SUCCESS`.
- Retry sau timeout hoặc rớt kết nối có thể gửi tin lần hai: Netchat có khi đã nhận tin rồi mới lỗi. Ví dụ trên chấp nhận rủi ro đó cho gọn; muốn chặn thì giữ khoá như task mẫu ([Gửi ra hệ thống ngoài không trùng](#claim)).

### Bước 3. Gọi task từ view

```python
daily_report.delay({"schema_version": 1, "report_date": "2026-11-02"})
```

Chỉ truyền dict JSON, không truyền object Django model.

**Kết quả:** lần đầu log ra dòng `"status":"ok","reason_code":"sent"`; gọi lại cùng `report_date` ra `"status":"skipped","reason_code":"already_sent"` (hai dòng ở ví dụ đầu trang).

> [!WARNING]
> Với `acks_late`, nếu task chạy lâu hơn `visibility_timeout`, Redis giao task cho worker khác lần nữa. Đặt `visibility_timeout` dài hơn `time_limit` dài nhất.

---

<a id="celery-beat"></a>
## 5. Đặt lịch bằng Celery beat

Lịch định kỳ của app Django khai trong `CELERY_BEAT_SCHEDULE` ở `settings.py`. Lịch nằm trong code thì được review và không mất khi dựng lại.

```python
from celery.schedules import crontab

CELERY_BEAT_SCHEDULE = {
    "daily-report-10am": {
        "task": "daily-report",
        "schedule": crontab(hour=10, minute=0),           # Asia/Ho_Chi_Minh, from CELERY_TIMEZONE
        "args": ({"schema_version": 1},),
    },
}
```

Beat ghi giờ chạy gần nhất của từng lịch vào file `CELERY_BEAT_SCHEDULE_FILENAME`. File phải nằm ở thư mục ghi được: mặc định `/tmp/celerybeat-schedule` (trên cụm là `emptyDir`), local là `.run/celerybeat-schedule`.

Mẫu trong starter: lịch `notes-purge-resends` lúc 03:00 hằng ngày xoá khoá gửi cũ hơn 90 ngày.

> [!WARNING]
> Beat chạy **đúng một** bản: trên cụm là Deployment `replicas: 1`, `strategy: Recreate` (đội AIOps đặt). Hai bản beat, kể cả vài giây lúc rolling update, thì một lịch chạy hai lần; local đừng chạy `make run-beat` hai lần. Không dùng `django-celery-beat` (lịch trong database) ở bản đầu: lịch phải nằm trong code để review được.

---

<a id="celery-local"></a>
## 6. Chạy Celery trên máy mình

Với Django, `make run` chạy cả API, Celery worker, Celery beat và Vite trong một terminal, sau khi `make up` đã bật Redis. Chạy riêng từng phần khi cần đọc log của một tiến trình:

```sh
make run-celery     # celery -A config worker -l INFO; health on port 8082
make run-beat       # celery -A config beat -l INFO; state file in .run/celerybeat-schedule
```

Trên cụm, worker chạy bằng `celery -A config --quiet worker -l INFO` (`--quiet` đặt trước `worker`: không in banner ra stdout).

**Kết quả:** gọi task từ `manage.py shell` rồi xem log worker có một dòng `task_run_finished`. Không đặt `NETCHAT_BASE_URL` thì task mẫu ra `reason_code` `netchat_not_configured`.

Cách bật Redis và chạy từng phần: [Chạy thử trên máy mình](07-chay-cuc-bo.md).

---

<a id="hatchet"></a>
## 7. Viết task và lịch Hatchet

Với backend FastAPI, task là hàm có `@hatchet.task(...)`, lịch là file `deploy/<env>/schedules.yaml`. Chỉ task Hatchet hiện được trên trang Tác vụ của portal.

Mẫu trong starter: `backend-fastapi/src/<gói>/modules/notes/task.py` (task `note-resend`); danh sách task worker đăng ký ở `core/workflows.py`. Mẫu worker lớn hơn, đã chạy thật: `worker-alarm-digest/`.

### Bước 1. Viết task

```python
@hatchet.task(
    name="daily-report",
    description="Build the daily peak shaving report and post it to Netchat.",
    input_validator=DailyReportInput,          # pydantic, schema_version: Literal[1]
    execution_timeout=timedelta(minutes=2),
    retries=3,                                 # no claim lease here; see the note below
    backoff_factor=2.0,
    backoff_max_seconds=60,
    concurrency=overlap_policy("daily-report", "skip"),
)
def daily_report(input: DailyReportInput, ctx: Context) -> DailyReportOutput:
    with task_run("daily-report", run_id=ctx.workflow_run_id, attempt=ctx.retry_count + 1) as run:
        ...
        # business error (bad input): raise NonRetryableException, Hatchet does not retry
```

> [!IMPORTANT]
> Task giữ khoá có lease thì tổng thời gian chờ của mọi lần retry phải **dài hơn** lease, nếu không lượt retry hết lượt trước khi khoá hết hạn. Task mẫu `note-resend` dùng `retries=10`, `backoff_factor=2.0`, `backoff_max_seconds=120` (chờ tổng khoảng 8–10 phút) cho lease 5 phút ([Gửi ra hệ thống ngoài không trùng](#claim)).

Chạy worker local: `make hatchet-up` (một lần) rồi `make run-worker` ([Chạy việc nền](07-chay-cuc-bo.md#chay-viec-nen)).

### Bước 2. Khai lịch

```yaml
# deploy/dev/schedules.yaml: cron is UTC, 10:00 Asia/Ho_Chi_Minh = 03:00 UTC
schedules:
  - name: daily-report-10am
    task: daily-report
    cron: "0 3 * * *"
    on_overlap: skip
    input: {}
```

> [!WARNING]
> Cron của Hatchet luôn là UTC. 10:00 giờ Việt Nam là `0 3 * * *`, không phải `0 10 * * *`.

### Bước 3. Khai task cho portal (nếu cần)

Task muốn hiện trên trang Tác vụ của portal (người dùng bấm chạy, hẹn giờ): ghi tên task và mô tả input ở [checklist bàn giao](08-ban-giao.md); đội AIOps khai vào registry. Mỗi input model có ví dụ chạy được (mẫu `_ui_examples` trong `worker-alarm-digest`).

### Tham chiếu: Celery ↔ Hatchet

| Celery | Hatchet |
| --- | --- |
| `get_or_create` trên cột unique | `INSERT … ON CONFLICT … RETURNING` trong repository |
| `autoretry_for` + `retry_backoff` cho lỗi tạm thời | ném lại lỗi; Hatchet retry theo `retries`, `backoff_*` |
| ném lỗi không nằm trong `autoretry_for` (task `FAILURE`) | `raise NonRetryableException(...)` |
| `soft_time_limit`, `time_limit` | `execution_timeout` |
| beat chạy một bản | `overlap_policy(..., "skip")`: lượt mới bị huỷ nếu lượt trước chưa xong; `"queue"`: lượt mới chờ |
| `crontab(hour=10)` theo `CELERY_TIMEZONE` | cron 5 trường, luôn UTC |

---

<a id="claim"></a>
## 8. Gửi ra hệ thống ngoài không trùng

Task gửi tin, gọi API ghi của hệ thống khác thì "chạy lại không làm trùng" khó hơn ghi vào bảng của app: lời gọi có thể đã tới nơi rồi mới báo lỗi. Task mẫu `note-resend` của starter giải bằng **claim có lease** theo khoá `resend_key`; làm theo khung này khi app có task tương tự.

### Bước 1. Giành khoá trước khi gửi

Bảng `note_resends` giữ một dòng cho mỗi `resend_key`. Trước khi gửi, task "claim" khoá và nhận một trong bốn kết quả:

| Kết quả | Nghĩa | Task làm |
| --- | --- | --- |
| `new` | khoá chưa có | gửi |
| `retry` | khoá đã claim trước đó, chưa `sent`, và lease đã hết (lượt giữ khoá đã chết) | giành lại, gửi |
| `in_progress` | lượt khác đang giữ khoá, lease còn | không gửi; ném lỗi tạm thời để retry sau |
| `sent` | đã gửi xong | `skipped`, `reason_code` `already_sent` |

Bảng `note_resends` của FastAPI có thêm cột `claims` đếm số lần khoá bị giành (migration `0003`). Dòng `sent` có `claims > 1` nghĩa là lease từng hết một lần: tin đó có thể đã gửi hơn một lần. Bảng của Django không có cột này.

### Bước 2. Đặt lease dài hơn timeout của task

Lease là thời gian một claim được bảo vệ. Lease phải dài hơn timeout của task cộng thời gian lượt bị timeout còn chạy dở, nếu không lượt retry giành khoá trong khi lượt cũ vẫn đang gửi. Starter: Hatchet `CLAIM_LEASE` 5 phút (`execution_timeout` 1 phút) trong `modules/notes/task.py`; Celery `RESEND_LEASE` 2 phút (`time_limit` 90 giây) trong `notes/services.py`.

### Bước 3. Phân loại lỗi khi gửi

| Lỗi khi gửi | Loại | Khoá |
| --- | --- | --- |
| Netchat trả mã HTTP ≥ 400, trừ 502 và 504 | chắc chắn chưa gửi | trả lại (`release`): retry gửi ngay |
| Chưa kết nối được (`ConnectError`, `ConnectTimeout`, `PoolTimeout` là `__cause__` của `NetchatConnectionError`) | chắc chắn chưa gửi | trả lại |
| Hết thời gian đọc, rớt kết nối giữa chừng, 502/504, lỗi lạ | không rõ: Netchat có thể đã lưu tin | **giữ** tới hết lease, log WARNING `note_resend_send_ambiguous` |

### Bước 4. Retry cho tới khi lease hết

Lượt gặp `in_progress` phải chờ tới khi lease có thể hết, rồi mới thử lại.

**Hatchet.** Ném lỗi tạm thời; tổng backoff của mọi lần retry dài hơn lease: `retries=10`, `backoff_factor=2.0`, `backoff_max_seconds=120` cho tổng khoảng 8–10 phút, lease 5 phút.

> [!NOTE]
> Vì vậy khi Netchat sập hẳn, một lượt gửi lại mất khoảng 8–10 phút mới báo thất bại. Đây là hành vi đã biết: đổi lại, task tự gửi được nếu Netchat sống lại trong khoảng đó. Đừng giảm `retries` cho nhanh: tổng backoff ngắn hơn lease thì task hỏng trong lúc khoá còn giữ, người dùng phải bấm gửi lại sau.

**Celery.** Retry bằng tay, chờ hết phần lease còn lại:

```python
except ResendInProgressError as exc:
    raise self.retry(
        exc=exc,
        countdown=in_progress_countdown(exc.retry_after_s),   # remaining lease + jitter 1..15 s
        max_retries=IN_PROGRESS_MAX_RETRIES,                  # 6
    ) from exc
```

Lỗi tạm thời khác (Netchat, database) vẫn qua `autoretry_for` với `retry_backoff` và `retry_jitter=True`.

**Kết quả:** chạy lại, retry, hay người bấm hai lần với cùng `resend_key` không gửi lần hai. Chỉ còn hai khe hẹp gửi **ít nhất một lần** (at-least-once):

1. tin đã tới Netchat nhưng bước đánh dấu `sent` không chạy (database lỗi, worker bị giết giữa hai bước);
2. lỗi gửi không rõ (hết thời gian đọc, rớt kết nối, 502/504): khoá được giữ, và nếu Netchat thật ra đã lưu tin thì lượt retry sau khi hết lease gửi lần nữa.

Ngoài hai khe đó, task idempotent.

> [!NOTE]
> Nội dung ghi chú do người dùng nhập, nên trước khi gửi, task mẫu chèn ký tự rộng 0 sau mọi `@` (không ai bị nhắc tên bởi `@channel`, `@all`) và gộp các dòng của tiêu đề thành một dòng. Chữ của tin nằm ở `messages.vi.toml` của module.

---

<a id="test"></a>
## 9. Test việc nền

Test chứng minh task chạy lại không làm trùng việc. Không có test này thì luật idempotent chỉ là lời hứa.

- Test service bằng unit test, không cần broker.
- **Celery:** test task bằng `daily_report.apply(args=[payload])` (chạy đồng bộ, không cần Redis). Có test "chạy hai lần cùng khoá → lần hai `already_sent`". Mẫu: `backend-django/tests/unit/test_task.py`.
- **Hatchet:** `mock_run` của SDK (mẫu: `backend-fastapi/tests/unit/test_task.py`).

Luật test chung: [Kiểm chất lượng code](06-chat-luong-code.md).

---

## Bước tiếp theo

- [Viết frontend](05-frontend.md): nút kích task, hiện trạng thái lần chạy.
- [Chạy thử trên máy mình](07-chay-cuc-bo.md): bật Redis hoặc Hatchet bằng Docker.
- [Bàn giao app](08-ban-giao.md): ghi task nào cần hiện trên portal.
