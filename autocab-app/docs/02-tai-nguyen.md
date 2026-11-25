# Dùng tài nguyên có sẵn

Trang này giúp bạn tìm thứ platform đã có trước khi tự viết: lib `aiops-*`, biến môi trường của từng lib, cách cài gói, phần giao diện dùng chung, và cách làm tạm với thứ chưa có.

**Trong trang này**

1. [Tìm thứ có sẵn cho việc bạn cần](#can-x-dung-y)
2. [Dùng lib đúng cách](#dung-lib)
3. [Khai biến môi trường cho lib](#bien-moi-truong)
4. [Cài gói](#cai-goi)
5. [Dùng phần giao diện có sẵn](#giao-dien)
6. [Làm tạm với thứ chưa có](#chua-co)

### Trước khi bắt đầu

- Bạn đã chọn backend ở [Chọn stack](01-stack.md).

> [!NOTE]
> Starter cấu hình sẵn index Nexus trong `backend-*/pyproject.toml`, có `web/.npmrc` (ghim bản chính xác khi `npm install`), cách cài bằng thư mục `wheelhouse/` có trong zip starter, và chép sẵn phần giao diện vào `web/src/`.

Ví dụ nhanh: app "Tối ưu năng lượng" cần biết ai đang dùng, log JSON, `/readyz` cho cụm, gọi LLM tóm tắt, gửi Netchat lúc 10h, giao diện đúng màu. Không phần nào bạn phải tự viết:

```python
from aiops_llm import get_client as llm, client_scope as llm_scope
from aiops_netchat import get_client as netchat, client_scope as netchat_scope

with llm_scope(), netchat_scope():
    summary = llm().chat_json(
        "Summarize the stations that should run peak shaving.", rows_json, expect=dict
    )
    netchat().send(render_message(summary))   # text for people lives in a data file, not in .py
```

Hai dòng `with` mở client từ biến môi trường `LLM_*`, `NETCHAT_*`, đóng khi xong. Đoạn code chạy được y nguyên trong FastAPI, Django view hay Celery task.

---

<a id="can-x-dung-y"></a>
## 1. Tìm thứ có sẵn cho việc bạn cần

Trước khi tự viết một thứ, tra bảng dưới. Thứ tự viết thì đội AIOps phải đọc và giữ thêm, còn lib dùng chung đã được kiểm.

### Tham chiếu: cần X thì dùng Y

| Cần | Dùng | FastAPI | Django | Hướng dẫn |
| --- | --- | --- | --- | --- |
| Biết user đang gọi | `aiops-auth` (đọc 3 header `x-aiops-*`) | `CurrentUser`, `require_group` (`aiops_auth.fastapi`) | `AiopsHeaderAuthentication`, `InGroup` (`aiops_auth.django`) | [Đọc user đang gọi](03-backend.md#doc-user) |
| Phân quyền chi tiết trong app | `aiops-auth[authz]` (OpenFGA) | có | có | [Viết model quyền](03-backend.md#quyen-chi-tiet); model ở `authz/model.fga` |
| Log JSON, trace, metric | `aiops-observability` | có | có | [aiops-observability](libs/aiops-observability.md) |
| `/livez`, `/readyz` | `aiops-core` `HealthServer` | có | có | [aiops-core](libs/aiops-core.md) |
| Nạp config, che secret khi log | `aiops-core` `load_app_config`, `redact` | có | dùng `redact` nếu cần; Django đọc env trong `settings.py` | như trên |
| Dòng log tổng kết mỗi lượt việc nền | `aiops-core` `task_run` | có | có | [Viết task Celery](04-task.md#celery-task) |
| PostgreSQL | `aiops-postgres` (pool, `migrate()`) | có | không cần: dùng Django ORM | [aiops-postgres](libs/aiops-postgres.md) |
| Việc nền, lịch | `aiops-orchestrator-hatchet` | có | không dùng: dùng Celery | [aiops-orchestrator-hatchet](libs/aiops-orchestrator-hatchet.md) |
| Gọi LLM (chat, JSON, tool calling, MCP) | `aiops-llm` | có | có | [aiops-llm](libs/aiops-llm.md) |
| Gửi tin Netchat | `aiops-netchat` | có | có | [aiops-netchat](libs/aiops-netchat.md) |
| Đọc phản ánh từ DCIM | `aiops-dcim` | có | có | [aiops-dcim](libs/aiops-dcim.md) |
| Gọi một hệ thống ngoài chưa có lib | báo đội AIOps, đội sinh lib mới bằng skill `lib-create` | | | ghi vào [checklist bàn giao](08-ban-giao.md#checklist) mục 7 |
| Màu, font, khung trang, component | bộ nhận diện + `AppShell` | | | [Viết frontend](05-frontend.md) |

Cả 8 lib không phụ thuộc FastAPI hay Django (đã kiểm `pyproject.toml`), nên dùng chung được cho hai đường.

---

<a id="dung-lib"></a>
## 2. Dùng lib đúng cách

Mọi lib `aiops-*` theo cùng 4 điều. Nắm 4 điều này thì dùng lib nào cũng giống nhau, không phải đọc lại từ đầu.

1. **Config qua biến môi trường có tiền tố.** Mỗi lib đọc biến của riêng nó: `NETCHAT_BASE_URL`, `LLM_API_KEYS`, `DCIM_TOKEN`, `POSTGRES_HOST`… Lib không tự đọc file `.env`; app nạp file khi chạy local. Vì sao: trên cụm, giá trị đến từ ConfigMap và Secret, không có file.
2. **Timeout có mặc định, ghi đè được từng lời gọi.** Mặc định ở `<TIỀN_TỐ>_TIMEOUT_S`; gọi `client.send(..., timeout_s=30)` để đổi riêng lần đó. Vì sao: một lời gọi chậm bất thường không nên kéo timeout của mọi lời gọi.
3. **Lỗi có kiểu riêng.** Ví dụ `NetchatHTTPError`, `NetchatConnectionError`; lỗi HTTP có thuộc tính `retryable`. Dùng nó để quyết định retry ([luật 3 trong Theo sáu luật chung](04-task.md#luat-chung)).
4. **Mở một lần, dùng nhiều lần.** `client_scope()` hoặc `Client.from_env()` trong `with`; trong web app mở lúc khởi động, đóng lúc tắt. Vì sao: client giữ pool kết nối.

---

<a id="bien-moi-truong"></a>
## 3. Khai biến môi trường cho lib

Mỗi lib cần vài biến môi trường; khai đủ trong `configs/.env.example`, secret để trống. Đội AIOps dựa vào file này để tạo ConfigMap và Secret trên cụm.

### Tham chiếu: biến môi trường hay dùng

| Lib | Biến | Ghi chú |
| --- | --- | --- |
| `aiops-netchat` | `NETCHAT_BASE_URL`, `NETCHAT_CHANNEL_ID`, `NETCHAT_BOT_TOKEN` (secret), `NETCHAT_TIMEOUT_S` (10) | |
| `aiops-llm` | `LLM_BASE_URL`, `LLM_API_KEYS` (secret), `LLM_MODEL`, `LLM_TIMEOUT_S` (180) | đặt `LLM_MODEL=qwen3.5-122b`: đó là model dùng được ở công ty; mặc định trong lib là model khác |
| `aiops-dcim` | `DCIM_BASE_URL`, `DCIM_TOKEN` (secret), `DCIM_TIMEOUT_S` (30) | mỗi lần hỏi tối đa 1 phút dữ liệu |
| `aiops-postgres` | `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` (secret), `POSTGRES_POOL_MAX` (5; starter đặt 10) | Django dùng cùng tên biến cho `DATABASES`, trừ `POSTGRES_POOL_MAX` ([Làm việc với database](03-backend.md#database)) |
| `aiops-observability` | `LOG_LEVEL` (INFO), `LOG_FORMAT` (`json` hoặc `console`), `LOG_LEVELS`, `OTEL_SDK_DISABLED` | local đặt `OTEL_SDK_DISABLED=true` |
| `aiops-core` | `APP_ENV` (`local`, `dev`, `prod`) | bắt buộc, không có mặc định; `local` thì nạp thêm `configs/.env.local` |

Số trong ngoặc là giá trị mặc định. Cách khai và đọc biến ở một chỗ: [Đọc cấu hình và secret](03-backend.md#cau-hinh).

---

<a id="cai-goi"></a>
## 4. Cài gói

Gói `aiops-*` và mọi gói Python khác tải qua Nexus của công ty (index `PyPI-internal`). Mạng công ty không ra Internet, nên cài thẳng từ PyPI hay npm công khai sẽ hỏng.

### Bước 1. Thêm gói

Starter cấu hình sẵn index này trong `backend-*/pyproject.toml`. Trong thư mục backend, bạn chỉ chạy:

```sh
cd backend-fastapi        # hoặc backend-django
uv add aiops-netchat
uv add "aiops-observability[httpx,postgres]"   # extra: trace tự động cho httpx, psycopg
```

### Bước 2. Cài theo nơi bạn đang ngồi

| Bạn đang ở | Làm gì |
| --- | --- |
| Máy trong mạng công ty | `make install` là đủ; index Nexus đã có trong `pyproject.toml` |
| Máy ngoài mạng công ty (có Internet, không tới Nexus) | chép thư mục `wheelhouse/` của zip starter (wheel của 8 lib) vào gốc repo app, rồi chạy lệnh dưới |

```sh
make install check WHEELHOUSE=wheelhouse
```

Có `WHEELHOUSE`, Makefile tự thêm `--default-index https://pypi.org/simple --find-links <thư mục>` vào mọi lệnh `uv`. Đường dẫn tương đối tính từ gốc repo; `wheelhouse/` đã có trong `.gitignore` nên không lọt vào commit. Thêm `WHEELHOUSE=...` vào mọi lệnh `make` có cài hoặc chạy Python (`run`, `migrate`, `test-int`…).

> [!WARNING]
> Cài bằng `wheelhouse/` thì `uv.lock` ghi lại đường dẫn thư mục đó và PyPI công khai. Cứ bàn giao như vậy; đội AIOps khoá lại qua Nexus khi nhận bàn giao. Đừng tự sửa tay `uv.lock`.

> [!TIP]
> Cách cấu hình pip, uv, npm qua Nexus: wiki nội bộ `new_docs`, mục "Nexus Integrations".

---

<a id="giao-dien"></a>
## 5. Dùng phần giao diện có sẵn

Màu, font, khung trang và component đã có trong portal; app dùng lại, không tự vẽ. Nhờ vậy mọi app trong portal trông như một sản phẩm.

### Tham chiếu: giao diện có sẵn

| Có | Ở đâu trong starter |
| --- | --- |
| Token màu sáng/tối, logo | `web/src/brand/tokens.css`, `web/src/brand/Logo.vue` |
| Font Inter, JetBrains Mono | gói `@fontsource/inter`, `@fontsource/jetbrains-mono` 5.3.0 |
| Khung trang `AppShell` (bản gọn cho app, không sidebar) | `web/src/shell/AppShell.vue` |
| Component: badge, button, dialog, input, select, sonner, table, textarea, tooltip | `web/src/components/ui/` (shadcn-vue trên Reka UI) |
| Trạng thái rỗng, lỗi, lỗi nguồn, đầu trang | `web/src/components/common/` (`EmptyState`, `ErrorState`, `SourceError`, `PageHeader`) |
| Icon | `unplugin-icons` + bộ Lucide (`~icons/lucide/<tên>`) |
| Gửi tín hiệu "đã sẵn sàng" cho portal | `web/src/lib/ready.ts` |
| Theo giao diện sáng/tối của portal | `web/src/lib/theme.ts` |

> [!NOTE]
> Gói `@aiops/brand` (token + `AppShell` dùng chung qua npm) **chưa có**. Starter chép các file trên từ portal (dấu `TODO(@aiops/brand)`); khi có gói, đội AIOps thay bằng gói lúc nhận bàn giao.

Cách dùng các phần này trong trang: [Viết frontend](05-frontend.md).

---

<a id="chua-co"></a>
## 6. Làm tạm với thứ chưa có

Vài thứ platform chưa có; bảng dưới nói cách làm tạm và việc xảy ra khi có. Làm đúng cách tạm thì lúc thay bằng bản thật không phải sửa hành vi của app.

### Tham chiếu: chưa có, tạm làm thế nào

| Chưa có | Tạm làm | Khi có thì |
| --- | --- | --- |
| Gói `@aiops/brand` | chép file ([Dùng phần giao diện có sẵn](#giao-dien)) | đổi import sang gói |

---

## Bước tiếp theo

- [Viết backend](03-backend.md): dùng các lib trên trong API.
- [Viết việc nền và lịch](04-task.md): dùng `task_run`, Netchat trong task Celery hoặc Hatchet.
- [Viết frontend](05-frontend.md): dùng token, `AppShell`, component.
