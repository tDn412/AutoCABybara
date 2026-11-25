# Kế hoạch phát triển: Kho tri thức chung, tìm kiếm lai, nạp tài liệu

Ngày lập: 18/10/2026. Thiết kế tổng thể: `docs/plans/DE_XUAT_KHO_TRI_THUC_CHUNG.md`.
Ước lượng tính theo ngày công của 1 người, đã gồm viết test. Code nằm trong `cloud-impact-lab/`.

## Tổng quan giai đoạn

| GĐ | Nội dung | Công (ngày) | Phụ thuộc | Tăng ENGINE_VERSION |
|---|---|---|---|---|
| 0 | Đo hiện trạng | 3–4 | — | Không |
| 1 | Nền dữ liệu: ngữ cảnh CR, hai loại phản hồi BO, tiền lệ | 7–9 | GĐ0 | Có (1.4) |
| 2 | Tìm kiếm lai BM25 + embedding | 6–8 | GĐ0; server embedding | Có (2.4) |
| 3 | Học từ quyết định BO, mức tự động | 7–9 | GĐ1 (GĐ2 cho tiền lệ tương tự) | Có |
| 4 | Nạp tài liệu, quy định mới | 12–15 | GĐ2 | Có (khi xuất bản kho) |
| 5 | Chuyển luật QĐ 1703 sang mẫu luật có tham số | 6–8 | GĐ4 | Có |

Tổng khoảng 41–53 ngày công. GĐ2 làm song song được với GĐ1 nếu có server embedding sớm.

Mốc kiểm tra: hết GĐ1 thì bắt đầu chạy song song (shadow) với BO, để đến GĐ3 có dữ liệu thật.

### Việc cần xin hỗ trợ (nên xin ngay từ đầu)
1. Server nội bộ chạy model embedding (BGE-M3, ~2,3 GB) và reranker (bge-reranker-v2-m3). CPU dùng được cho thử nghiệm; GPU nếu số tài liệu lớn.
2. Hỏi bên quản lý gateway: có endpoint `/v1/embeddings` không; có luồng không bị timeout cho tác vụ nền không.
3. BO tham gia chạy song song 1 tháng; một người làm "phụ trách tri thức" để duyệt thay đổi kho ở GĐ4.

---

## GĐ0. Đo hiện trạng

Không đo thì không biết các giai đoạn sau có cải thiện thật hay không.

### 0.1 Bộ câu hỏi tìm kiếm có đáp án
- File: `tests/fixtures/retrieval_gold.jsonl`, mỗi dòng `{query, cr_id|null, relevant_refs[], kind}`.
- Khoảng 50 câu, chia ba nhóm: đúng thuật ngữ trong hồ sơ / diễn đạt khác chữ / hỏi theo mã (node, VRF, IP).
- Nguồn: 13 CR thật và QĐ 1703. Ref đúng do người chọn, không để LLM tự sinh.

### 0.2 Script đo
- File: `scripts/eval_retrieval.py`. Chạy `Workspace.search` (hoặc `Index.search`) trên bộ 0.1, in recall@5, recall@10, MRR theo từng nhóm câu.
- DoD:
  - [ ] Chạy offline, không cần LLM
  - [ ] Ghi kết quả vào `docs/plans/retrieval_baseline.md` (ngày, commit, số đo)
  - [ ] Test `tests/test_eval_retrieval.py`: tính đúng recall/MRR trên bộ nhỏ dựng tay

### 0.3 Mở rộng bộ đánh giá AI toàn CR
- Đã có đáp án người lập cho 3 CR (`tests/fixtures/reference_opinions/`), nhưng mới có kết quả AI lưu cho 1 CR. Chạy lại cho 2 CR còn lại, ghi số đo bằng `decision_opinion.compare`.
- Thêm đáp án cho ít nhất 3 CR nữa (cần BO hoặc người hướng dẫn xác nhận).

Out of scope GĐ0: thay đổi cách tìm kiếm hoặc cách chấm.

---

## GĐ1. Nền dữ liệu

Module mới: `app/kb/` (kho tri thức). Cập nhật AGENTS.md mục 3 và 4.6 khi thêm module.

### 1.1 Đặc trưng ngữ cảnh của CR
- File: `app/kb/context_features.py`, hàm `features(ctx) -> CRFeatures` (Pydantic v2, `app/kb/schemas.py`).
- Trường: `domain` (IP, …), `layer`, `node_roles[]`, `vendors[]`, `actions[]` (thêm/xoá route, đổi interface, reload, nâng cấp…, suy từ lớp lệnh trong `app/mop/command_risk.py`), `has_ha_pair`, `risk_level`, `first_time`.
- `bucket(features) -> str`: khoá nhóm ngữ cảnh, vd `IP|route_change|PE`. Có thể lùi dần: nhóm → `IP|route_change` → `IP` → `*`.
- DoD:
  - [ ] Tính bằng code từ `CRContext`/`CRRuntime`, không gọi LLM
  - [ ] Test `tests/test_kb_context_features.py`: ít nhất 4 CR thật (404408, 594869, 603307, FAIL_02) cho ra đặc trưng đúng
  - [ ] Đặc trưng được lưu cùng mỗi kết quả đánh giá (để sau còn tính lại)

### 1.2 Tách hai loại phản hồi BO
Bảng mới (SQLite, cùng file `autocab.db`, raw SQL, có context manager):

```
kb_verdicts(id, criterion_id, cr_id, advisory_id, bucket, features_json,
            machine_verdict, machine_method, bo_verdict, reason, actor, kb_version, created_at)
kb_applicability(id, criterion_id, cr_id, bucket, choice, depends_on_json,
                 reason, actor, kb_version, created_at)
```

- `bo_verdict` ∈ {PASS, FAIL, NOT_APPLICABLE}: kết luận cho CR này.
- `choice` ∈ {REQUIRED, NOT_APPLICABLE, CONTEXTUAL}. Khi CONTEXTUAL thì `depends_on` là danh sách tên đặc trưng ở 1.1 (bắt buộc, ít nhất 1).
- `reason` bắt buộc khi `bo_verdict` khác `machine_verdict`.

Endpoint (router `app/api/cab_kb.py`, schema trong `app/api/cab_schemas.py`):
- `POST /api/crs/{cr_id}/criteria/{criterion_id}/verdict` → `{bo_verdict, reason?, advisory_id}`
- `POST /api/crs/{cr_id}/criteria/{criterion_id}/applicability` → `{choice, depends_on?, reason?}`

DoD:
- [ ] 422 khi thiếu lý do mà kết luận khác máy; 422 khi CONTEXTUAL mà `depends_on` rỗng hoặc có tên đặc trưng không tồn tại
- [ ] 404 khi CR hoặc tiêu chí không có; 409 khi `advisory_id` không phải kết quả mới nhất hoặc đã stale (giống `cab_reviews`)
- [ ] Phiếu cũ trong `criteria_votes` được chuyển sang `kb_applicability` (script `scripts/migrate_criteria_votes.py`, chạy nhiều lần không sinh trùng)
- [ ] Test `tests/test_kb_feedback_api.py` ≥ 8 ca: hợp lệ, thiếu lý do, CONTEXTUAL thiếu điều kiện, stale, đổi ý (phiếu mới nhất thắng), CR không tồn tại
- [ ] `response_model` khai báo cho mọi endpoint

### 1.3 Giao diện danh sách "BO cần quyết định"
- File: `app/static/cab/autocab-ui.js` (hộp tiêu chí đang có ở `#autocab-criteria-view`), `ac-theme.css`; tăng `?v=` trong `index.html`.
- Mỗi tiêu chí hiện: kết luận của máy kèm dẫn chứng (ô MOP / mục GNOC), hai nút kết luận cho CR, ô lý do (bắt buộc khi khác máy). Câu hỏi "áp dụng chung" chỉ hiện khi tiêu chí chưa chốt cho nhóm ngữ cảnh. Chọn "Tùy" thì hiện danh sách đặc trưng để chọn.
- DoD:
  - [ ] Test JS `tests/frontend_kb_queue.test.cjs`: không cho gửi khi thiếu lý do; "Tùy" bắt chọn điều kiện; phiếu đã gửi hiện lại đúng
  - [ ] Không thêm thư viện ngoài, `fetch()` thuần

### 1.4 Kho tiền lệ
- File: `app/kb/precedents.py`: `record(...)` lưu quyết định BO kèm đặc trưng, lý do, đoạn dẫn chứng; `similar(criterion_id, features, k)` lấy tiền lệ cùng tiêu chí, ưu tiên cùng nhóm ngữ cảnh (GĐ1 lọc theo nhóm; GĐ2 thêm tương tự theo nghĩa).
- Đưa tối đa 3 tiền lệ vào prompt `JUDGE_SYSTEM` của `app/advisor/criteria_eval.py`, dưới dạng dữ liệu có ref `PRECEDENT:<cr>:<criterion>`.
- **Tăng ENGINE_VERSION** (đổi prompt).
- DoD:
  - [ ] Chưa có tiền lệ thì prompt giữ nguyên như cũ (test so chuỗi prompt)
  - [ ] Tiền lệ có quyết định khác nhau thì đưa cả hai, không chọn một
  - [ ] Test `tests/test_kb_precedents.py`

Out of scope GĐ1: điểm tin cậy mới, tự động hoá, embedding.

---

## GĐ2. Tìm kiếm lai

### 2.1 Connector embedding
- File: `app/connectors/embedding.py`. Biến môi trường `AUTOCAB_EMBEDDING_SOURCE` = `http` | `mock` | `off` (mặc định `off`), `AUTOCAB_EMBEDDING_URL`, `AUTOCAB_EMBEDDING_MODEL`.
- `http`: gọi API dạng OpenAI `/v1/embeddings` (TEI, Infinity hoặc vLLM đều có). Gom lô, giới hạn đồng thời, thử lại khi lỗi. Đi qua cơ chế giới hạn trong `app/llm/gateway.py` hoặc một bộ giới hạn riêng; không tự đọc biến `LLM_*`.
- `mock`: vector sinh tất định từ băm từ (để test, không cần mạng).
- DoD:
  - [ ] `off` thì mọi chỗ gọi tự lùi về BM25, không lỗi
  - [ ] Test `tests/test_embedding_connector.py` dùng `httpx.MockTransport`: lô, thử lại, timeout, sai số chiều vector
  - [ ] Thêm bản mock vào `/api/health` (trạng thái nguồn)

### 2.2 Lưu vector
- Bảng `kb_vectors(passage_hash, model, dim, vector BLOB, created_at)`. Khoá theo hash nội dung đoạn + tên model, nên đoạn không đổi thì không tính lại.
- Tính khi dựng chỉ mục; CR lớn (~700 đoạn) chạy nền, có checkpoint.
- Với vài chục CR thì tìm bằng numpy (cosine) trong bộ nhớ là đủ; chưa cần vector DB.

### 2.3 Gộp kết quả
- File: `app/knowledge/index.py`: thêm `HybridIndex`. Lấy top 50 từ BM25 và top 50 từ vector, gộp bằng RRF (k=60). Tuỳ chọn xếp lại top 20 bằng reranker (`AUTOCAB_RERANK_SOURCE`).
- Giữ nguyên đầu ra `{ref, title, text, score}` nên chat, `search_knowledge`, `search_documents` không phải sửa.

### 2.4 Đo và chọn cấu hình
- Chạy `scripts/eval_retrieval.py` cho: BM25 / vector / lai / lai + rerank. Ghi vào `docs/plans/retrieval_baseline.md`.
- Chỉ bật cấu hình lai làm mặc định nếu recall@5 tăng rõ ở nhóm "diễn đạt khác chữ" và không giảm ở nhóm "theo mã".
- **Tăng ENGINE_VERSION** khi bật mặc định (đầu vào của chat và AI đổi).

### 2.5 Dùng embedding cho gom tiêu chí và tiền lệ
- `app/advisor/criteria.py`: `propose()` và đường lùi của `canonicalize()` dùng độ tương tự vector thay cho Jaccard khi embedding bật.
- `app/kb/precedents.similar()`: thêm tương tự theo nghĩa giữa dẫn chứng của CR mới và tiền lệ.

Out of scope GĐ2: vector DB riêng, fine-tune model.

---

## GĐ3. Học từ quyết định BO

### 3.1 Điểm tin cậy theo nhóm ngữ cảnh
- File: `app/kb/scoring.py`.
- `applicability(criterion, bucket)`: đếm phiếu mới nhất mỗi CR; cận dưới Wilson; nhóm ít phiếu thì lùi lên nhóm rộng hơn; có trọng số giảm dần theo thời gian (nửa đời cấu hình được, vd 90 ngày).
- `machine_accuracy(criterion, bucket, method)`: tỷ lệ `machine_verdict == bo_verdict`, cận dưới Wilson.
- Chỉ tính trên quyết định thuộc phiên bản kho còn hiệu lực.
- DoD:
  - [ ] Test `tests/test_kb_scoring.py` với dữ liệu dựng tay: lùi nhóm, giảm theo thời gian, đổi ý cùng CR, đổi phiên bản kho

### 3.2 Mức tự động
- Thay logic trong `_criteria_queue` (`app/api/cab_common.py`) bằng `app/kb/queue.py`:
  - mức 0 (luôn hỏi), 1 (điền sẵn), 2 (tự áp dụng, ~1/10 CR vẫn hỏi để kiểm tra)
  - ngưỡng trong biến môi trường `AUTOCAB_KB_*`
  - luật mức chặn không bao giờ hạ
  - mục tri thức có nguồn là văn bản không được hạ xuống "Không áp dụng" chỉ bằng phiếu BO
- **Tăng ENGINE_VERSION.**
- DoD:
  - [ ] Test hồi quy: với dữ liệu phiếu hiện tại (rất ít), kết quả hàng đợi giống bản cũ
  - [ ] Test: tiêu chí đủ điều kiện mức 2 thì không vào danh sách hỏi, trừ CR rơi vào mẫu kiểm tra

### 3.3 Phát hiện bất đồng và trôi
- Hai BO quyết định ngược nhau trên cùng nhóm ngữ cảnh trong 30 ngày thì tiêu chí bị khoá ở mức 0, hiện trong báo cáo "cần thống nhất".
- Mẫu kiểm tra định kỳ cho thấy BO đổi ý thì hạ một mức.

### 3.4 Báo cáo
- Mở rộng `GET /api/shadow-report` và `scripts/shadow_report.py`: thêm tỷ lệ tự quyết, độ đúng theo tiêu chí/nhóm, số câu hỏi BO mỗi CR, danh sách bất đồng.

Out of scope GĐ3: tự sinh mục tri thức mới từ phiếu BO (chỉ đề xuất, vẫn qua duyệt).

---

## GĐ4. Nạp tài liệu và quy định mới

Chạy nền; không có người chờ nên chịu được gateway chậm. Mỗi bước có checkpoint (dùng cơ chế job/checkpoint đang có).

### 4.1 Mô hình kho có phiên bản
Bảng:
```
kb_documents(id, number, title, effective_from, supersedes, file_hash, status, created_at)
kb_clauses(id, document_id, ref, heading_path, text, page, order_no)
kb_items(id, version, statement, scope_json, check_kind, check_spec_json,
         severity, sources_json, status, supersedes, created_at)
kb_changes(id, batch_id, kind, item_id, before_json, after_json, clause_ref,
           decision, reviewer, note, created_at)
kb_releases(version, created_at, notes, regression_json)
```
- Chuyển 16 tiêu chí hiện có và danh mục `data/cab_rules_1703.json` vào `kb_items` (nguồn: SEED / QĐ 1703).
- Phiên bản kho đưa vào `evaluation_versions` (`app/advisor/versions.py`), nên xuất bản kho mới thì kết quả cũ tự stale.

### 4.2 Chuyển đổi tài liệu
- Dùng Docling (MIT, chạy offline, đọc PDF/DOCX/XLSX, giữ tiêu đề, bảng, số trang). Chạy như tiến trình riêng (`scripts/kb_convert.py`) vì nặng; ứng dụng chính chỉ đọc kết quả JSON.
- Cắt theo điều khoản: tiêu đề cấp mục, mỗi dòng bảng là một đơn vị. Ref dạng `<số hiệu>:<mục>:p<trang>` hoặc `:L<dòng>` với Markdown.
- DoD:
  - [ ] Thêm `docling` vào requirements dạng tuỳ chọn (extras), ứng dụng vẫn chạy khi chưa cài
  - [ ] Test với 3 file mẫu nhỏ (PDF có bảng, DOCX, Markdown QĐ 1703): số đơn vị, ref, bảng không bị cắt ngang

### 4.3 Trích yêu cầu bằng LLM
- File: `app/kb/extract.py`. Mỗi đơn vị điều khoản là một lời gọi nhỏ: chỉ trả câu quy định (phải / cấm / không được / tối đa / bắt buộc…) theo schema mục tri thức, kèm `quote` nguyên văn.
- Code kiểm tra `quote` có trong đơn vị (so sau chuẩn hoá khoảng trắng), không có thì loại và đếm.
- Kết quả lưu qua `app/storage/llm_cache.py` theo (hash đơn vị, model, phiên bản prompt), nên chạy lại không gọi LLM lần nữa.

### 4.4 So với kho
- File: `app/kb/diff.py`. Với mỗi yêu cầu trích được: tìm 5 mục gần nhất (tìm kiếm lai, GĐ2), LLM phân loại **Mới / Trùng / Sửa đổi / Mâu thuẫn / Thay thế** và nêu khác ở đâu (ngưỡng, phạm vi, mức độ).
- Văn bản mới khai báo `supersedes` thì các mục có nguồn từ văn bản cũ mà không còn yêu cầu tương ứng được đề xuất "Ngừng dùng".

### 4.5 Chọn cách kiểm tra
- Danh sách mẫu luật có tham số: `TIME_WINDOW`, `BLACKOUT_DATE`, `THRESHOLD_RATIO`, `REQUIRED_FIELD`, `PAIR_SEQUENCE`, `ROLLBACK_SLA`, `FIRST_TIME_REQUIRES` (định nghĩa ở GĐ5; GĐ4 chỉ cần đề xuất mẫu và tham số).
- Yêu cầu có tham số rõ thì đề xuất `RULE:<mẫu>` kèm tham số; không có thì `LLM:<rubric>` với câu gốc; không xác định được thì `MANUAL`.

### 4.6 Duyệt thay đổi
- Trang `/kb` (vanilla JS, `app/static/kb/`): danh sách thay đổi theo lô; mỗi dòng hiện câu gốc + ref, mục hiện có (nếu có), đề xuất của máy; người duyệt Chấp nhận / Sửa / Bỏ.
- Endpoint `GET /api/kb/batches/{id}`, `POST /api/kb/changes/{id}/decision`.
- DoD:
  - [ ] Chỉ người có vai trò phụ trách tri thức được duyệt (dùng cơ chế actor hiện có; nếu chưa có phân quyền thì ghi rõ trong out of scope)
  - [ ] Test API: duyệt, sửa, bỏ; lô đã xuất bản thì không sửa được (409)

### 4.7 Hồi quy rồi xuất bản
- `POST /api/kb/releases`: dựng phiên bản kho từ các thay đổi đã chấp nhận; chạy lại chấm tiêu chí trên mọi CR có kết luận BO; trả về "N CR đổi kết quả" kèm danh sách. Chỉ xuất bản khi người duyệt xác nhận lần hai.
- DoD:
  - [ ] Chạy nền, có checkpoint, xem tiến độ được
  - [ ] Test: thay đổi ngưỡng một mục thì báo đúng các CR bị đổi

### 4.8 Phép thử nghiệm thu
- Nạp lại chính QĐ 1703 bằng quy trình 4.2–4.5, so với 10 nhóm luật viết tay: bao nhiêu yêu cầu được trích, bao nhiêu khớp, bao nhiêu thiếu hoặc thừa. Ghi vào `docs/research/kb_ingest_1703.md`.

Out of scope GĐ4: OCR chất lượng cao cho văn bản scan xấu; phân quyền đầy đủ.

---

## GĐ5. Chuyển luật QĐ 1703 sang mẫu luật

- File: `app/kb/rule_templates.py`. Mỗi mẫu là một hàm thuần nhận (tham số, dữ kiện CR) và trả kết quả theo đúng dạng `RuleViolation` hiện có.
- Chuyển lần lượt 10 nhóm trong `app/rules/cab_deterministic_engine.py` sang `kb_items` + mẫu luật. Giữ engine cũ chạy song song cho tới khi kết quả trùng khớp.
- DoD:
  - [ ] Mỗi nhóm có test so kết quả engine cũ và mới trên toàn bộ CR mẫu (`app/samples/cab_cases.py`) và 13 CR thật: trùng 100%
  - [ ] Sau khi trùng hết mới xoá nhánh cũ; **tăng ENGINE_VERSION**

---

## Quy ước chung cho mọi task
- Theo AGENTS.md: Pydantic v2; `response_model` cho mọi endpoint; SQLite raw SQL có context manager; frontend vanilla JS và tăng `?v=`; mọi lời gọi LLM qua `app/llm/gateway.py`.
- Hệ thống ngoài mới (embedding, reranker) đi qua `app/connectors/`, có bản mock, tắt được bằng `AUTOCAB_<TÊN>_SOURCE=off`.
- Sau mỗi task: `.venv/bin/pytest tests/ -q` → 0 failed; test JS pass; ghi `docs/FAILURE_LOG.md` nếu có sự cố.
- Tăng `ENGINE_VERSION` khi đổi phát hiện, mức độ, prompt, kết quả parse hoặc truy hồi đưa vào LLM; không tăng khi chỉ refactor.

## Rủi ro và cách xử lý

| Rủi ro | Ảnh hưởng | Cách xử lý |
|---|---|---|
| Không có server embedding | GĐ2, 4.4 chậm | Làm GĐ1 và GĐ3 trước (không cần embedding); 4.4 tạm dùng BM25 + LLM |
| Ít phiếu BO | GĐ3 không chốt được gì | Chạy shadow sớm ngay sau GĐ1; ngưỡng mức tự động chỉnh theo số liệu |
| Gateway timeout | Tác vụ nền chạy lâu | Chia nhỏ theo đơn vị, checkpoint, cache theo hash; xin luồng không timeout |
| Trích yêu cầu sai | Kho sai | Bắt buộc trích nguyên văn, duyệt danh sách thay đổi, hồi quy trước khi xuất bản |
| BO quen bỏ qua yêu cầu có hiệu lực | Kho học sai | Mục có nguồn văn bản không hạ bằng phiếu BO; báo cáo bất đồng |

## Cập nhật 18/10/2026: tìm kiếm theo nghĩa là hướng phát triển tiếp theo

Đã làm bước nền (connector embedding, lưu vector, `HybridIndex`, script đo; mặc định tắt, không đổi hành vi hiện tại). Đo trên bộ 39 câu hỏi cho thấy hybrid chưa vượt BM25 (xem `cloud-impact-lab/docs/plans/retrieval_baseline.md`), nhưng bộ câu hỏi chưa đủ phân biệt vì phần "diễn đạt khác chữ" do người lập kế hoạch viết. Vì vậy chuyển thành hướng tiếp theo, bật khi có điều kiện:
1. BO soạn khoảng 15 câu hỏi tự nhiên, gồm cả GNOC và Guide, kèm đoạn nguồn đúng.
2. Đo lại BM25, vector, hybrid; chỉ làm tickbox "Tìm kỹ" (T6–T7 trong `PLAN_EMBEDDING_TICKBOX.md`) nếu đạt tiêu chí ở T5.
3. Cần máy chủ chạy mô hình embedding (BGE-M3), vì máy phát triển chỉ còn khoảng 3 GB RAM trống.
Việc cải thiện tách từ cho tên node và IP (BM25 đang đạt 0,64 ở nhóm tìm theo mã) có thể làm độc lập.
