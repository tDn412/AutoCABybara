# Tra cứu

Câu trả lời ngắn cho các câu hỏi hay gặp khi viết app cho AIOps platform; mỗi dòng trỏ tới trang có hướng dẫn đầy đủ.

**Trong trang này**

- [Câu hỏi hay gặp](#cau-hoi)
- [Vì sao có các luật này](#vi-sao)

<a id="cau-hoi"></a>
## Câu hỏi hay gặp

| Câu hỏi | Trả lời ngắn | Trang |
| --- | --- | --- |
| Dùng Django được không? | Được: Django 5.2 LTS + Django REST Framework + drf-spectacular | [Chọn stack](01-stack.md) |
| Dùng Celery được không? | Được, broker là Redis chung, key có tiền tố `<id app>:`. Task Celery không hiện trên trang Tác vụ của portal | [Viết việc nền](04-task.md) |
| Viết giao diện bằng Django template được không? | Không. Frontend luôn là Vue 3 + Vite + TypeScript; Django chỉ trả JSON | [Chọn stack](01-stack.md) |
| Bắt đầu từ repo nào? | Starter của đội: `make init BACKEND=django\|fastapi NAME=<id> [DEST=<dir>]` | [Bắt đầu nhanh](README.md#bat-dau-nhanh) |
| `make run` chạy những gì? | Backend + Vite. Django thêm Celery worker và beat. FastAPI không chạy worker Hatchet: `make hatchet-up` một lần rồi `make run-worker` | [Chạy thử trên máy mình](07-chay-cuc-bo.md#chay-app) |
| Chạy riêng API thế nào? | `make run-api`: FastAPI `python -m <gói> api --reload`, Django `manage.py runserver` | [Chạy từng phần để debug](07-chay-cuc-bo.md#chay-tung-phan) |
| Dữ liệu mẫu lấy đâu? | `make seed`: 8 ghi chú giả | [Nạp dữ liệu mẫu](07-chay-cuc-bo.md#du-lieu-mau) |
| Quên đặt `APP_ENV` thì sao? | App không khởi động: biến bắt buộc, không có mặc định; lệnh `make` tự đặt `local` | [Đọc cấu hình và secret](03-backend.md#cau-hinh) |
| Làm sao biết user đang đăng nhập là ai? | Đọc header `x-aiops-username`, `x-aiops-groups`, `x-aiops-sub`. Không tự làm đăng nhập | [Đọc user đang gọi](03-backend.md#doc-user) |
| Chạy local thì header lấy đâu ra? | `DEV_IDENTITY="an,team-aiops;aiops-users"` (có ngoặc kép) trong `configs/.env.local`, hoặc tự gửi header bằng `curl` | [Đăng nhập bằng user giả](07-chay-cuc-bo.md#dang-nhap-gia) |
| Kiểm quyền ở đâu? | Ở backend, mọi endpoint. Giao diện chỉ ẩn nút. `aiops-admins` luôn có toàn quyền | [Kiểm quyền](03-backend.md#kiem-quyen) |
| Có bảng user không? | Không. ID user là `username` từ header | [Đọc user đang gọi](03-backend.md#doc-user) |
| Log viết thế nào? | `logging.getLogger(__name__)` + `extra={"event": "snake_case"}`; định dạng JSON do `aiops-observability` lo | [Ghi log](03-backend.md#ghi-log) |
| `/livez` khác `/readyz` thế nào? | `/livez` không gọi phụ thuộc; `/readyz` gọi phụ thuộc, cache 10 giây | [Thêm health check](03-backend.md#health-check) |
| Trả lỗi dạng gì? | `application/problem+json` (RFC 9457), `type` = `urn:aiops:problem:<slug>`; 422 có `errors[].loc` như `["body","title"]`; database lỗi là `503` `source: postgres` | [Trả lỗi](03-backend.md#tra-loi) |
| Phân trang thế nào? | `limit` (50, tối đa 200, quá thì `422`) + `cursor` mờ; trả `items`, `next_cursor` | [Thiết kế API](03-backend.md#api) |
| Migration thế nào? | Chỉ tiến, chạy bằng lệnh riêng; Django `makemigrations --check` trong `make check` | [Làm việc với database](03-backend.md#database) |
| Hệ thống ngoài không trả lời thì trả gì? | Ghi: `503 source-unavailable`. Đọc: dữ liệu có được + `sources` nói nguồn lỗi. Không trả rỗng | [Xử lý khi hệ thống ngoài không trả lời](03-backend.md#nguon-ngoai) |
| Gọi LLM thế nào? | Lib `aiops-llm`, `LLM_MODEL=qwen3.5-122b` | [Dùng tài nguyên có sẵn](02-tai-nguyen.md) |
| Gửi Netchat thế nào? | Lib `aiops-netchat`, `get_client().send(...)` | [Dùng tài nguyên có sẵn](02-tai-nguyen.md) |
| Hệ thống ngoài chưa có lib thì sao? | Báo đội AIOps; ghi vào checklist bàn giao mục 7 | [Dùng tài nguyên có sẵn](02-tai-nguyen.md), [Rà checklist 10 mục](08-ban-giao.md#checklist) |
| Cài gói `aiops-*` ở đâu? | Nexus của công ty (starter cấu hình sẵn); ngoài mạng công ty `make install check WHEELHOUSE=<thư mục>`, đội AIOps khoá lại `uv.lock` qua Nexus khi nhận bàn giao | [Dùng tài nguyên có sẵn](02-tai-nguyen.md#cai-goi) |
| Chữ tiếng Việt đặt ở đâu? | File dữ liệu (`messages.vi.toml`), fixture test, file `.vue`. Không trong `.py` | [Giới hạn của môi trường chạy](03-backend.md#gioi-han) |
| Màu, font lấy ở đâu? | Token trong `web/src/brand/`, Inter + JetBrains Mono qua `@fontsource` | [Viết frontend](05-frontend.md) |
| Thêm thư viện npm được không? | Chỉ thư viện trong danh sách `ALLOWED_PACKAGES` của `web/eslint.config.js`; `markdown-it`, `dompurify` được phép nhưng phải tự cài; khác thì ghi vào bàn giao | [Viết frontend đúng luật ESLint](06-chat-luong-code.md#kiem-frontend) |
| App mở trong portal thế nào? | Trong iframe; app gửi `aiops:ready` (`web/src/lib/ready.ts`), tự ẩn thanh trên trùng portal, theo theme của portal (key `aiops.theme`) | [Viết frontend](05-frontend.md#nhung-portal) |
| Việc nền chạy hai lần thì sao? | Phải idempotent theo khoá nghiệp vụ, lưu trong bảng của app; gửi ra ngoài thì giữ khoá có lease như task mẫu `note-resend` | [Viết việc nền](04-task.md#luat-chung) |
| Lịch định kỳ đặt ở đâu? | Celery: `CELERY_BEAT_SCHEDULE`; Hatchet: `deploy/<env>/schedules.yaml` (UTC) | [Viết việc nền](04-task.md) |
| Người dùng muốn tự hẹn giờ trên portal? | Phải làm bằng Hatchet (đường FastAPI) | [Chọn stack](01-stack.md#chon-duong) |
| `make check` gồm gì? | Ruff, basedpyright, pytest, ESLint, vue-tsc, vitest, kiểm OpenAPI, kiểm bundle | [Đọc `make check`](06-chat-luong-code.md#make-check) |
| Bàn giao gì? | Repo + `HANDOVER.md` (có sẵn trong starter) điền đủ 10 mục | [Rà checklist 10 mục](08-ban-giao.md#checklist) |
| App lên cụm, nối Keycloak, hiện portal thế nào? | Việc của đội AIOps sau bàn giao; bạn không cần làm | [Sửa app sau khi bàn giao](08-ban-giao.md#sau-ban-giao) |
| Chỉ cần chạy nền, không có màn hình? | Đó là worker, không phải app: `SPEC.md`, mẫu `worker-alarm-digest/` | [Chọn stack](01-stack.md#chon-duong) |

<a id="vi-sao"></a>
## Vì sao có các luật này

Mỗi luật một câu lý do; chi tiết ở trang liên kết.

| Luật | Vì sao | Trang |
| --- | --- | --- |
| Không tự làm đăng nhập | gateway đã đăng nhập, xoá header giả; app chỉ việc tin header | [Đọc user đang gọi](03-backend.md#doc-user) |
| Kiểm quyền ở backend | nút ẩn không chặn được người gọi thẳng API | [Kiểm quyền](03-backend.md#kiem-quyen) |
| Không gọi Internet | cụm không có đường ra ngoài | [Giới hạn của môi trường chạy](03-backend.md#gioi-han) |
| Ghim phiên bản | build hôm nay và tháng sau giống nhau | [Chọn stack](01-stack.md#phien-ban) |
| Log JSON cùng field | mọi app tra được trên cùng một chỗ | [Ghi log](03-backend.md#ghi-log) |
| Lỗi nguồn không trả rỗng | người dùng không nhầm "lỗi" thành "không có gì" | [Xử lý khi hệ thống ngoài không trả lời](03-backend.md#nguon-ngoai) |
| Idempotent | chạy lại không gửi trùng, không ghi trùng | [Viết việc nền](04-task.md) |
| Migration chỉ tiến | không mất dữ liệu thật | [Làm việc với database](03-backend.md#database) |
| Vue + token màu | mọi app trong portal trông như một sản phẩm | [Viết frontend](05-frontend.md) |
| `.py` chỉ ASCII | không lỗi mã hoá; sửa câu chữ không chạm logic | [Giới hạn của môi trường chạy](03-backend.md#gioi-han) |
