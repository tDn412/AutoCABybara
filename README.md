# AutoCAB

Công cụ hỗ trợ BO thẩm định Change Request (CAB) cho mạng viễn thông: đọc hồ sơ CR, chạy luật QĐ 1703 và kiểm tra deterministic, tính ảnh hưởng mạng từ DCIM, rà soát bằng LLM có trích nguồn, đưa ra kết luận gợi ý để BO quyết.

## Chạy nhanh

```bash
git clone https://github.com/tDn412/AutoCABybara.git autocab && cd autocab
./scripts/setup.sh            # Python 3.12, venv, gói, .env, test + golden
./scripts/start_autocab.sh    # http://127.0.0.1:8000/cab/
```

Chi tiết cài đặt, biến môi trường, lỗi hay gặp: [AGENTS.md](AGENTS.md) mục 2.

## Giao diện

| Đường dẫn | Nội dung |
| --- | --- |
| `/cab/` | CAB Studio: thẩm định từng CR, 5 bước đánh giá, kết luận, ghi quyết định BO |
| `/` | Chat Tổng quan trên mọi CR, DCIM và QĐ 1703 |
| `/queue` | Hàng đợi CR |
| `/docs` | OpenAPI |

## Tài liệu

- [AGENTS.md](AGENTS.md): quy ước code, cấu trúc repo, lệnh kiểm tra. Đọc trước khi sửa code.
- [docs/README.md](docs/README.md): mục lục tài liệu (tổng quan kỹ thuật, quy định, kế hoạch).
- `autocab-app/`: bản chuyển sang AIOps platform (đang làm), xem `docs/plans/KE_HOACH_REFACTOR_AIOPS.md`.
