# Bàn giao: autocab

Điền file này trước khi gửi repo cho đội AIOps. Mỗi mục ứng với một dòng của checklist bàn giao trong sổ tay ("Bàn giao", 10 mục). Mục không áp dụng thì ghi "không có" kèm lý do, đừng xoá.

- Người viết: <họ tên>, <đơn vị>, <cách liên lạc>
- Backend: <FastAPI + Hatchet | Django + Celery>
- Starter version: <nội dung file `STARTER_VERSION`, ví dụ 0.1.0>
- Ngày: <dd/mm/yyyy>
- App làm gì (2–3 câu): <...>

## 1. Cấu trúc repo

- [ ] Giữ nguyên `web/`, `backend-*/`, `configs/`, `deploy/compose.yml`, `Makefile`.

## 2. make check

```text
<dán 10–20 dòng cuối của make check>
```

## 3. make test-int

```text
<dán 10–20 dòng cuối, hoặc "không có database">
```

## 4. Biến môi trường

- [ ] `configs/.env.example` có đủ biến, mỗi biến có comment.
- [ ] Biến secret để trống, có dòng `# secret` ngay trên.
- [ ] Không có giá trị secret ở đâu trong repo, kể cả lịch sử git.

## 5. README.md của app

- [ ] App làm gì, chạy cục bộ thế nào, bảng biến môi trường.
- [ ] Việc nền và lịch: tên task, chạy khi nào, khoá idempotent là gì.

## 6. openapi.json

- [ ] `make openapi` đã chạy sau lần đổi API cuối; `make check` (bước OpenAPI) xanh.

## 7. Hệ thống ngoài

| Hệ thống | Giao thức | Lý do |
| --- | --- | --- |
| <Netchat> | <HTTPS> | <gửi tóm tắt lúc 10h> |

Database của app khác cần đọc: <không có | tên + lý do>.

## 8. Không gọi Internet

- [ ] App không gọi URL Internet lúc chạy; `make check` (bước bundle) xanh.

## 9. Phân quyền

| Vai | Làm được | Nhóm (hoặc mô tả người) |
| --- | --- | --- |
| <Người xem> | <xem danh sách> | <nhân viên Phòng Cơ điện> |
| <Người sửa> | <tạo, sửa, xoá> | <team-aiops> |

## 10. Dữ liệu cá nhân

<Không có. | Loại dữ liệu, lưu ở đâu, giữ bao lâu.>

## Task hiện trên portal (chỉ FastAPI + Hatchet, nếu có)

| Task | Người dùng làm gì | Ví dụ input |
| --- | --- | --- |

## Gói ngoài danh sách, luật muốn bỏ qua (nếu có)

<gói nào, vì sao>
