# app/experimental

Module không nằm trên đường chạy của app (`app.main` không import), chỉ test và script thử nghiệm dùng. Không import từ đây trong code chính. Muốn đưa một module vào luồng chính: chuyển về package tương ứng, thêm vào đường chạy, và nếu nó đổi kết quả đánh giá thì tăng `ENGINE_VERSION`.

| Module | Làm gì | Ai dùng | Vì sao ở đây |
| --- | --- | --- | --- |
| `bo_ip_extractor.py` | Parser cũ cho hồ sơ CR định dạng BO_IP (MOP Excel, GUIDE, Checklist). Cần `langchain-openai` (không có trong `requirements.txt`; test tự skip khi thiếu) | `tests/experimental/test_bo_ip_extractor.py`, `scripts/experimental/build_cr_corpus_topology.py` | App dùng `app/compat/bo_parser.py` + `app/parsers/manual_package.py` |
| `bo_ip_models.py` | Model Pydantic cho kết quả của parser trên | như trên | Đi kèm `bo_ip_extractor.py` |

Test của các module này nằm ở `tests/experimental/` và vẫn chạy trong `pytest tests/`. `tests/experimental/test_bo_review_workflow.py` và `tests/experimental/test_migrate_legacy_data.py` cần server/dữ liệu CAB Studio cũ (`../cab-assistant/cab_mock`, cạnh repo chứ không trong repo) và tự skip khi không có.
