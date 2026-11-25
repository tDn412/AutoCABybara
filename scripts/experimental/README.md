# scripts/experimental

Script không nằm trong luồng chính: không test nào gọi, AGENTS.md không nhắc tới. Giữ lại để đo, thử nghiệm hoặc chuyển dữ liệu một lần. Chạy từ gốc repo: `.venv/bin/python scripts/experimental/<tên>.py ...`. Mỗi script tự thêm gốc repo vào `sys.path`.

Trước khi dùng một script ở đây: đọc docstring đầu file, chạy thử trên bản sao dữ liệu (`data/` là dữ liệu thật). Script nào chứng minh được giá trị thì chuyển lại `scripts/` và thêm test.

| Script | Làm gì | Cần gì | Vì sao ở đây |
| --- | --- | --- | --- |
| `ab_mop_annotation.py` | A/B cấu hình gán nhãn bước MOP bằng LLM (chunk size, thinking, JSON mode) trên một CR | LLM thật (`LLM_*`), tốn token | Gán nhãn bằng LLM đã tắt mặc định (đo trên 7 CR: AI sai nhiều hơn code) |
| `mutate_real.py` | Cấy lỗi vào bước MOP đã parse của các CR thật, đo luật deterministic bắt được bao nhiêu | `cab-assistant/` | Công cụ đo; bộ chuẩn chính là `scripts/benchmark_layers.py` |
| `rule_stats.py` | Chạy rà soát deterministic trên mọi CR, đếm luật nào kêu nhiều | `cab-assistant/` | Công cụ tìm luật ồn, chạy tay khi chỉnh luật |
| `seed_cab_cases.py` | Nạp các ca CAB mẫu (`app/samples/cab_cases.py`) vào `data/autocab.db` | `data/autocab.db` | Dữ liệu demo; app chạy được không cần |
| `migrate_criteria_votes.py` | Chuyển phiếu `criteria_votes` cũ sang `kb_applicability` | `data/autocab.db` | Migration một lần |
| `evaluate_bo_offline_review.py` | So kết quả rà soát offline với server CAB Studio cũ (`cab_mock`) | `../cab-assistant/cab_mock` ngoài repo | Phụ thuộc app cũ đã thay |
| `extract_netbox_data.py` | Trích dữ liệu NetBox (SQL dump) sang JSON đồ thị | dump NetBox | Phục vụ topology lab (đã tách ra dự án `autocab-topology`) |
| `build_cr_corpus_topology.py` | Dựng tô-pô từ kho CR trong `BO_IP/` bằng parser BO_IP cũ | `BO_IP/`, `app/experimental/bo_ip_extractor.py` | Dùng parser cũ; tô-pô demo hiện sinh bằng `scripts/build_demo_topology.py` |
| `generate_architecture_schema.py` | Vẽ sơ đồ kiến trúc ra `docs/images/` | `matplotlib` (không có trong `requirements.txt`) | Công cụ vẽ tài liệu |

Script liên quan ở luồng chính: `scripts/benchmark_layers.py`, `scripts/measure_pipeline.py`, `scripts/golden_evaluation.py`, `scripts/shadow_report.py`, `scripts/eval_retrieval.py`, `scripts/build_mutation_benchmark.py` (sinh `data/benchmarks/cases`, đầu vào của bộ golden).
