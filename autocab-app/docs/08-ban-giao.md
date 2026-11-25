# Bàn giao app

Trang này giúp bạn bàn giao app cho đội AIOps: chạy kiểm lần cuối, rà checklist 10 mục, điền `HANDOVER.md`, rồi gửi. Sau bàn giao, đội AIOps đưa app lên cụm và hiện trên portal.

**Trong trang này**

1. [Chạy kiểm lần cuối](#chay-kiem)
2. [Rà checklist 10 mục](#checklist)
3. [Điền `HANDOVER.md`](#handover)
4. [Gửi bàn giao](#gui)
5. [Sửa app sau khi bàn giao](#sau-ban-giao)

### Trước khi bắt đầu

- App chạy được trên máy bạn ([Chạy thử trên máy mình](07-chay-cuc-bo.md)).
- Bạn đã đọc [Kiểm chất lượng code](06-chat-luong-code.md).

Ví dụ trong trang: bạn viết xong app "Tối ưu năng lượng" (id `peak-shaving`, Django + Celery).

> [!NOTE]
> Starter có sẵn file `HANDOVER.md` ở gốc repo, mỗi mục ứng với một dòng của checklist 10 mục dưới. Bạn chỉ điền, không phải tạo file.

---

<a id="chay-kiem"></a>
## 1. Chạy kiểm lần cuối

Chạy lại hai lệnh kiểm trên bản code bạn sắp gửi và giữ output. Output này là bằng chứng code đạt luật, bạn dán vào `HANDOVER.md` ở mục 2 và 3.

### Bước 1. Chạy `make check`

```sh
make check
```

**Kết quả:** dòng cuối là `check: ok`. Chép 10–20 dòng cuối.

### Bước 2. Chạy `make test-int` (nếu app có database)

```sh
make up
make test-int
```

**Kết quả:** test tích hợp qua. Chép 10–20 dòng cuối.

> [!IMPORTANT]
> `make check` đỏ thì đội AIOps không nhận bàn giao. Cách sửa từng bước đỏ ở [Đọc `make check`](06-chat-luong-code.md#make-check).

---

<a id="checklist"></a>
## 2. Rà checklist 10 mục

Đội AIOps kiểm app theo đúng 10 mục dưới. Bàn giao tốt là bàn giao mà đội không phải hỏi thêm câu nào ngoài 10 mục này; thiếu gì, đội hỏi lại theo đúng số mục.

### Tham chiếu: checklist 10 mục

| # | Mục | Cách kiểm | Vì sao đội cần |
| --- | --- | --- | --- |
| 1 | Repo git dựng từ starter, giữ cấu trúc thư mục (`web/`, `backend-*/`, `configs/`, `deploy/compose.yml`, `Makefile`) | `ls` | CI và manifest của đội dựa vào cấu trúc này |
| 2 | `make check` xanh | dán output cuối vào `HANDOVER.md` | bằng chứng code đạt luật lint, type, test |
| 3 | `make test-int` xanh nếu app có database | dán output | migration và repository chạy được trên PostgreSQL thật |
| 4 | `configs/.env.example` liệt kê **đủ** biến, có comment; biến secret để trống và đánh dấu `# secret`; không có giá trị secret ở bất kỳ đâu trong repo (kể cả lịch sử git) | đọc file; `git log -p` không có mật khẩu | đội tạo ConfigMap, Secret đúng theo file này |
| 5 | `README.md` của app: app làm gì (2–3 câu), chạy cục bộ thế nào, bảng biến môi trường, việc nền và lịch (tên task, chạy khi nào, khoá idempotent là gì) | đọc file | người vận hành app sau này đọc file này đầu tiên |
| 6 | `openapi.json` mới nhất | `make check` (bước OpenAPI) | đội kiểm API, frontend sinh type từ đây |
| 7 | Hệ thống ngoài app gọi tới: tên, giao thức, lý do; database của app khác nếu cần đọc | bảng trong `HANDOVER.md` | đội mở đường mạng đúng những chỗ này, không hơn |
| 8 | Không gọi Internet lúc chạy; bundle web không có URL ra ngoài | `make check` (bước bundle) | cụm không có đường ra Internet |
| 9 | Phân quyền: các vai trong app, mỗi vai làm được gì, nhóm nào giữ vai nào | bảng trong `HANDOVER.md`; quyền chi tiết ở `authz/model.fga` + `authz/seed.yaml` | đội cấu hình nhóm được mở app và nạp model quyền |
| 10 | Dữ liệu cá nhân app xử lý (nếu có): loại dữ liệu, lưu ở đâu, giữ bao lâu | đoạn ngắn trong `HANDOVER.md` | đánh giá bảo mật trước khi lên |

> [!CAUTION]
> Mục 4 kiểm cả lịch sử git, không chỉ bản code hiện tại: secret đã commit rồi xoá ở commit sau vẫn hiện trong `git log -p`.

---

<a id="handover"></a>
## 3. Điền `HANDOVER.md`

`HANDOVER.md` nằm ở gốc repo, ghi các mục của checklist mà đội không tự kiểm được bằng lệnh. Đội đọc file này trước khi đưa app lên, nên điền đủ thì không phải chờ hỏi lại.

### Bước 1. Mở file có sẵn

Mở `HANDOVER.md` ở gốc repo (`make init` đã đổi tiêu đề thành id app). Mục không áp dụng thì ghi "không có" kèm lý do, đừng xoá. Dưới đây là các phần đã điền cho app ví dụ:

```markdown
# Bàn giao: peak-shaving

- Người viết: <họ tên>, <đơn vị>, <cách liên lạc>
- Backend: Django + Celery
- Ngày: 02/11/2026

## 2. make check
<dán 10–20 dòng cuối>

## 3. make test-int
<dán 10–20 dòng cuối, hoặc "không có database">

## 7. Hệ thống ngoài
| Hệ thống | Giao thức | Lý do |
| --- | --- | --- |
| Netchat | HTTPS | gửi tóm tắt 10h |
| LLM nội bộ | HTTPS | tóm tắt danh sách trạm |

## 9. Phân quyền
| Vai | Làm được | Nhóm |
| --- | --- | --- |
| Người xem | xem danh sách trạm, tải file Excel | nhân viên Phòng Cơ điện |
| Người duyệt | duyệt trạm chạy Peak Shaving | trưởng ca vận hành |

## 10. Dữ liệu cá nhân
Không có. File Excel chỉ có mã trạm và số liệu điện; không lưu file sau khi xử lý.

## Task hiện trên portal (chỉ FastAPI + Hatchet, nếu có)
| Task | Người dùng làm gì | Ví dụ input |
| --- | --- | --- |

## Gói ngoài danh sách, luật muốn bỏ qua (nếu có)
<gói nào, vì sao>
```

### Bước 2. Dán output kiểm

Dán output của [Chạy kiểm lần cuối](#chay-kiem) vào mục 2 và 3.

### Bước 3. Điền hệ thống ngoài, phân quyền, dữ liệu cá nhân

Điền mục 7, 9, 10 theo checklist. Thư viện npm ngoài danh sách hoặc luật lint muốn bỏ qua ghi ở mục cuối.

> [!TIP]
> Biết nhóm cụ thể thì ghi tên nhóm; chưa biết thì mô tả người ("trưởng ca vận hành"), đội AIOps tìm nhóm tương ứng.

---

<a id="gui"></a>
## 4. Gửi bàn giao

Gửi cho đội AIOps repo và `HANDOVER.md`. Đội cần cả lịch sử git để kiểm mục 4 và để bạn sửa tiếp trên cùng repo.

Gửi:

- đường dẫn repo git (hoặc file nén của repo, có thư mục `.git`);
- file `HANDOVER.md` ở gốc repo, điền theo 10 mục.

**Kết quả:** đội AIOps chạy lại `make check`, đọc `HANDOVER.md`, rồi đưa app lên. Nếu thiếu gì, đội hỏi lại theo đúng số mục.

---

<a id="sau-ban-giao"></a>
## 5. Sửa app sau khi bàn giao

Sau bàn giao, đội AIOps lo phần chạy trên cụm, bạn vẫn giữ phần code. Bảng dưới cho biết việc nào ai làm.

### Tham chiếu: ai làm gì sau bàn giao

| Việc | Ai làm |
| --- | --- |
| Kiểm checklist, chạy `make check` | đội AIOps |
| Đưa app lên cụm thử, nối đăng nhập, hiện trên portal | đội AIOps |
| Sửa lỗi phát hiện khi chạy thử | đội AIOps báo bạn theo mục; bạn sửa trên cùng repo |
| Thêm tính năng sau này | bạn sửa repo, bàn giao lại (checklist như trên, chỉ ghi phần thay đổi) |

---

## Bước tiếp theo

- [Tra cứu](tra-cuu.md): câu hỏi hay gặp khi viết app.
- [Kiểm chất lượng code](06-chat-luong-code.md#viet-test): test cần có trước lần bàn giao sau.
