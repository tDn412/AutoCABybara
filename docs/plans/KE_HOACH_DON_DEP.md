# Kế hoạch dọn dẹp và thống nhất repo AutoCAB

> **Đã thực hiện 26/11/2026** (commit `33e2b60`..`3be89be` trên `main`). Khác với kế hoạch ban đầu: không tạo thư mục `fixtures/`; CR mẫu giữ tên `cab-assistant/` và `BO_IP/` trong repo vì app tìm CR theo tên thư mục này (đổi tên là đổi code đường chạy). Topology lab đã bỏ khỏi app, bản chạy riêng ở `~/Documents/autocab-topology`. Server CAB Studio cũ (`cab_mock`) và tài liệu cá nhân chuyển sang `~/Documents/AutoCAB-personal/`; file bỏ đi nằm trong Thùng rác. Tag `pre-cleanup-20261126` đánh dấu trạng thái trước khi dọn. Phần dưới là kế hoạch gốc, giữ để tra cứu.

Khảo sát ngày 26/11/2026. Chưa xoá gì. Mỗi mục có bằng chứng (đo bằng lệnh, ghi ở cột "Vì sao").

## 1. Hiện trạng git

| Repo | Remote | Nhánh | Ghi chú |
| --- | --- | --- | --- |
| `AutoCAB/` (gốc) | **không có** | `master` | 270 file theo dõi; `cloud-impact-lab` là gitlink (không có `.gitmodules`) |
| `AutoCAB/cloud-impact-lab/` | `github.com/tDn412/AutoCABybara` (private) | `refactor/autocab-new-ui`, `main` | `main` = `origin/main` (30/09); nhánh refactor đi trước remote 7 commit, chưa push; 1.633 file theo dõi, trong đó 1.051 là mã nguồn NetBox |

Hệ quả: GitHub hiện chỉ có bản `cloud-impact-lab` cũ từ 30/09. Repo gốc (AGENTS.md, docs, cab-assistant, templates) chưa từng lên GitHub. Gitlink không có `.gitmodules` nên clone repo gốc ở máy khác sẽ ra thư mục `cloud-impact-lab` rỗng.

## 2. Đề xuất cấu trúc đích

Một repo duy nhất trên GitHub (`AutoCABybara`), gốc repo là ứng dụng:

```
AutoCABybara/
├── AGENTS.md, README.md, .gitignore, .env.example
├── app/  tests/  scripts/  requirements.txt  Dockerfile  docker-compose.yml  pytest.ini
├── docs/            # gộp docs gốc + docs của cloud-impact-lab, bỏ bản lỗi thời
├── fixtures/        # dữ liệu mẫu cần cho test/golden (thay cho BO_IP/, cab-assistant/CR_*, data/benchmarks)
├── templates/       # 4 file mẫu CR Manual
└── autocab-app/     # starter AIOps (GĐ2+), hoặc tách repo riêng — xem câu hỏi Q2
```

Lịch sử `cloud-impact-lab` giữ nguyên (đây là repo đang nối GitHub). Repo gốc chỉ còn là thư mục làm việc cá nhân, không đẩy lên.

## 3. Danh mục: xoá / chuyển ra ngoài / giữ

### 3.1 Xoá (rác, không ai dùng)

| Mục | Kích thước | Vì sao |
| --- | --- | --- |
| `cloud-impact-lab/netbox-3.1.7/` | 16 MB, 1.051 file | mã nguồn NetBox chép vào repo; không file Python nào đọc thư mục này (`adapters/netbox317.py` chỉ dùng chuỗi `"netbox-3.1.7"` làm nhãn nguồn) |
| `.agents/ .aws/ .codex/ .codex-slide-build/` | thư mục rỗng | dấu vết của các agent CLI cũ |
| `cloud-impact-lab/outputs/contextual_eval_candidates.json` | 15 KB | kết quả chạy 07/10, không code nào đọc |
| `cloud-impact-lab/app/static/slides.html`, `app/static/AutoCAB_Nghien_Cuu_Viettel_Networks.pptx` | | slide thuyết trình nằm trong thư mục web của app |
| `cloud-impact-lab/app/static/cab/review.css`, `cab/saas_theme.css`, `images/schema_hybrid_graphrag.png` | ~1.250 dòng CSS | không HTML/JS/Python nào tham chiếu |
| `cloud-impact-lab/app/advisor_main.py`, `app/advisor/test_capture.py`, `app/advisor/test_replay.py` | 144 dòng | không đi được từ `app.main`; kiểm lại test dùng chúng rồi xoá cả test |
| `cloud-impact-lab/data/backups/autocab_backup_20260929_*.tar.gz` (2 bản trùng nhau), `data/autocab.db.bak-20261018` (153 MB), `cloud-impact-lab/.env.modal.bak` | | bản sao lưu cũ; không theo dõi git, chỉ dọn ổ (đã có gói chuyển máy 25/11) |
| `scripts/` gốc: `tune_pages*.py`, `tune_to_28_pages.py`, `fix_latex.py`, `remove_code_listings.py`, `optimize_report.py`, `test_enrich_prep.py`, `test_skeleton.py`, `test_slices.py`, `*uet_report*.py`, `assemble_vdt_uet.py` | 15 file | script dựng báo cáo thực tập, không thuộc sản phẩm → chuyển theo `reports/` (mục 3.2) |
| `scripts/start_autocab.sh`, `stop_autocab.sh`, `validate_cr_package.sh` ở gốc | | trùng với bản trong `cloud-impact-lab/scripts/` |
| `Mau file MOP Manual/` | 4 file | trùng nội dung với `templates/cr_package_manual/` (kiểm bằng sha256 trước khi xoá) |
| `Mau bao cao - tieng Viet_TT tai cong ty.doc` ở gốc | | trùng `templates/reports/` |
| `analysis/` | 24 MB | kế hoạch/báo cáo tháng 9 về ghép vào BO; đã bị thay bởi `docs/` và AGENTS.md; `.docx` đã bị gitignore |

### 3.2 Chuyển ra ngoài repo (cá nhân hoặc không phải AutoCAB)

| Mục | Kích thước | Đi đâu |
| --- | --- | --- |
| `reports/` (cv, internship, weekly, demo video, slides) | 412 MB | `~/Documents/AutoCAB-reports/` — tài liệu cá nhân, không đưa lên repo |
| `antigravity-conversation-fix/` | 126 MB | `~/Documents/` — dự án khác, đã gitignore |
| `dist/autocab-topology*` | 2 MB | không rõ ai tạo (25/11 23:12) → hỏi Q4 |
| `GUIDE_REFACTOR/` | 6.6 MB | tài liệu của đội AIOps; giữ ngoài repo, AGENTS.md chỉ dẫn tới nó |

### 3.3 Giữ, nhưng sắp lại

| Mục | Xử lý |
| --- | --- |
| `cab-assistant/CR_NORMAL_IP_*` (13 CR thật) | là đầu vào của bộ golden → chuyển vào `fixtures/cr/`; script golden đọc từ đó thay vì tra `data/autocab.db` |
| `cab-assistant/` phần còn lại (`excel_to_json_grok.py`, `guide_parser.py`, `output_*.json`, `image.png`, file .doc/.docx/.xlsx lẻ) | parser thử nghiệm cũ; app dùng `app/parsers/` → xoá sau khi kiểm không test nào đọc |
| `cloud-impact-lab/BO_IP/` | `CAB mock data/` và `CR Manual/` là dữ liệu test (test và script đang đọc) → `fixtures/bo_ip/`; `extracted_pyc*.txt`, `extracted_images/`, file `.doc` yêu cầu gốc → `docs/reference/` hoặc xoá |
| `cloud-impact-lab/data/benchmarks/` (78 file theo dõi) | giữ `cases/` (16 CR cấy lỗi, golden cần); bỏ các file kết quả chạy có ngày trong tên (`layers-2026…json`, `pipeline-…json`) khỏi git |
| `cloud-impact-lab/docs/` + `docs/` gốc | gộp một chỗ; `archive/`, `research/PROMPT_GEMINI_*`, `KICH_BAN_THUYET_TRINH_*` bỏ; `reference/CamScanner…pdf` (24 MB) chuyển ra ngoài repo; README của `cloud-impact-lab` (19 KB, 07/10) và README gốc viết lại theo hiện trạng |
| `cloud-impact-lab/scripts/` | 10 script không file nào nhắc tới (`ab_mop_annotation`, `benchmark_multichange`, `build_mutation_benchmark`, `continuous_generator`, `evaluate_bo_offline_review`, `migrate_criteria_votes`, `mutate_real`, `rule_stats`, `seed_cab_cases`, `measure_tokens`) → hỏi Q3; mặc định giữ các script AGENTS.md nêu tên (`benchmark_layers`, `measure_pipeline`, `shadow_report`, `eval_retrieval`, `golden_evaluation`, `backup_restore`, `build_demo_topology`) |
| Module chỉ test dùng: `adapters/netbox317`, `impact/bo_adapter`, `parsers/bo_ip_extractor`, `rules/bo_ip_models`, `knowledge/vector_store`, `samples/cab_cases` (~1.680 dòng) | app không chạy tới; xoá cùng test của chúng nếu xác nhận là thử nghiệm bỏ dở (Q3) |
| `autocab-app/` | giữ (GĐ2); chưa có `.git` riêng |

## 4. Quyết định (26/11/2026)

- **Q1 → bỏ topology lab khỏi app chính.** BO cần biết CR có đụng cả cặp HA, SPOF, trùng lịch, dịch vụ nào bị ảnh hưởng; CAB đã lấy các thông tin này từ `capabilities/blast_radius.py` (DCIM, không Neo4j). Lab Neo4j (`app/graph/`, phần hyperscale của `app/impact/`, `/topology`, `static/index.html|app.js|style.css|impact_animation.js`, `adapters/`) cần một Neo4j chứa tô-pô mà BO không duy trì, và là phần demo/nghiên cứu. Bản tách riêng đã có ở `dist/autocab-topology/` (một phiên Claude khác tạo 25/11 23:12, 85 file, 34 test) → chuyển ra `~/Documents/autocab-topology/` làm dự án riêng. Trước khi xoá phải kiểm module nào của `app/impact/` mà CAB còn dùng (vd `contingency`, `conflict_detector`, `telemetry_gate`) và giữ lại chúng.
- **Q2 → cùng repo.** `autocab-app` là đích chuyển đổi, không phải app thứ hai; đặt ở `autocab-app/` trong `AutoCABybara` tới hết GĐ7 rồi thay hẳn `app/`.
- **Q3 → `scripts/experimental/` và `app/experimental/`** kèm `README.md` ghi từng file: làm gì, lần cuối chạy được, cách chạy, vì sao chưa vào luồng chính. Test của chúng chuyển vào `tests/experimental/`, vẫn chạy trong `pytest`.
- **Q4 → `dist/autocab-topology*`** chuyển ra ngoài (xem Q1).
- **Q5 → có**, 13 CR thật vào `fixtures/cr/`.
- **Thêm:** viết phần "Cài đặt trên máy mới" trong `AGENTS.md` (bước 4).

## 4b. Câu hỏi ban đầu

- **Q1. Topology lab** (Neo4j, `app/graph/`, `app/impact/` phần hyperscale, `/topology`, `static/index.html|app.js|style.css|impact_animation.js`, `app/adapters/`). AGENTS.md cho phép tắt; kế hoạch refactor để ngoài phạm vi. Xoá hẳn (bớt khoảng 4.000 dòng và phụ thuộc `neo4j`) hay giữ?
- **Q2. `autocab-app`** đưa vào cùng repo `AutoCABybara` (thư mục con) hay tạo repo GitHub riêng?
- **Q3.** Các script và module "chỉ test dùng" ở 3.3: xoá, hay chuyển vào `scripts/experimental/`?
- **Q4.** `dist/autocab-topology*` (25/11 23:12) là bạn tạo? Giữ hay xoá?
- **Q5.** Dữ liệu CR thật (13 CR trong `cab-assistant`, `BO_IP/`) đã có trên GitHub ở `BO_IP/`. Repo private nên vẫn đưa `fixtures/cr/` lên để máy khác chạy được golden, hay để ngoài repo và golden tự skip?

## 5. Các bước

Mỗi bước là 1 commit riêng trên nhánh `chore/cleanup` của `cloud-impact-lab`; sau mỗi bước chạy cổng kiểm.

0. **An toàn:** commit hoặc stash phần rerank/embedding đang dở (4 file + 3 file mới) — cần bạn quyết commit hay stash. Tạo tag `pre-cleanup-20261126` ở cả hai repo. Đẩy nhánh `refactor/autocab-new-ui` lên GitHub để có bản sao trước khi dọn.
1. Xoá rác 3.1 trong `cloud-impact-lab` (netbox, outputs, static thừa, module chết + test của chúng).
2. Sắp lại dữ liệu: `fixtures/` (CR thật, BO_IP, benchmark cases); sửa đường dẫn trong test và `golden_evaluation.py`; bỏ file kết quả benchmark có ngày khỏi git.
3. Theo trả lời Q1, Q3: xoá topology lab và/hoặc script/module thử nghiệm.
4. Kéo `AGENTS.md`, `docs/` gốc (KE_HOACH_REFACTOR_AIOPS, FAILURE_LOG, kế hoạch KB…), `templates/` vào `cloud-impact-lab`; gộp và tỉa docs; viết lại README và mục 3 của AGENTS.md theo cấu trúc mới (đường dẫn đổi từ `cloud-impact-lab/...` sang gốc repo). Thêm mục "Cài đặt trên máy mới" vào `AGENTS.md`: yêu cầu (Python 3.12, git), clone, `scripts/setup.sh` (tạo venv, cài gói, chép `.env.example` → `.env`, tạo `data/`, chạy test + golden), biến bắt buộc/tuỳ chọn, chạy app, lỗi hay gặp; phần `autocab-app` (uv, Python 3.13, wheelhouse, Docker, `REGISTRY_PREFIX`). Kiểm bằng cách clone repo vào thư mục tạm và chạy đúng các lệnh trong đó.
5. Ở thư mục gốc: chuyển `reports/`, `antigravity-conversation-fix/`, `analysis/`, `GUIDE_REFACTOR/` ra ngoài; xoá thư mục rỗng và bản trùng. Repo gốc `AutoCAB` bỏ, hoặc giữ làm thư mục làm việc không có git (tuỳ bạn).
6. Đồng bộ GitHub: merge `refactor/autocab-new-ui` và `chore/cleanup` vào `main`, push `main` (không force-push; `origin/main` hiện là tổ tiên trực tiếp nên fast-forward được). Xoá nhánh refactor trên remote sau khi merge nếu bạn đồng ý.

**Cổng kiểm sau mỗi bước:** `.venv/bin/pytest tests/ -q` 0 failed; `scripts/golden_evaluation.py --check` và `--check-prompts` ok; app khởi động, `/api/health` ok, `/cab/` và `/` trả 200.

## 6. Rủi ro

| Rủi ro | Cách giảm |
| --- | --- |
| Xoá nhầm file mà code đọc qua đường dẫn chuỗi (không qua import) | trước mỗi lần xoá: `grep -r` tên file/thư mục trong `app tests scripts`; tag `pre-cleanup` để lấy lại |
| Lịch sử git vẫn chứa netbox và dữ liệu CR (repo vẫn nặng ~50 MB) | xoá khỏi lịch sử cần viết lại lịch sử + force-push → không làm trong kế hoạch này trừ khi bạn yêu cầu |
| Đổi đường dẫn khi chuyển `AGENTS.md`/docs làm các agent sau đọc sai | cập nhật AGENTS.md trong cùng commit bước 4 |
| Phần rerank/embedding đang dở bị lẫn vào commit dọn dẹp | bước 0 tách riêng |
