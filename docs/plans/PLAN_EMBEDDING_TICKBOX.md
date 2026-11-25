# Kế hoạch: thêm embedding (BGE-M3) vào tìm kiếm, bật/tắt bằng tickbox "Tìm chính xác"

Ngày lập: 18/10/2026. Liên quan: `docs/plans/KE_HOACH_PHAT_TRIEN_KHO_TRI_THUC.md` (GĐ0, GĐ2), `docs/plans/DE_XUAT_KHO_TRI_THUC_CHUNG.md`.
Phạm vi code: `cloud-impact-lab/`. Người thực hiện dự kiến: 1 người, ~6–8 ngày công.

---

## 1. Đánh giá số đo đã chạy

### 1.1 Kết luận ngắn

Vector thuần **không tốt hơn BM25** trên bộ câu đã thử: 1/5 câu vector thắng rõ (câu "giờ hành chính" ra đúng
QĐ1703:L134-141), 4/5 câu vector trả về đoạn MOP/GNOC thay vì điều khoản QĐ 1703, trong khi BM25 ra đúng
QĐ1703:L385-393 cho câu "cặp dự phòng HSRP". Số mẫu 5 câu là quá nhỏ để kết luận chắc; nhưng đủ để nói:
**không được bật embedding làm mặc định, và không được đổi cách tìm kiếm trước khi có bộ đo có đáp án.**

Điểm đáng chú ý: cả hai cách đều tìm ra tài liệu đúng ở một số câu, chỉ khác thứ tự → đây là bài toán
**gộp + xếp hạng lại**, không phải bài toán "thay BM25 bằng vector".

### 1.2 Vì sao vector kém ở nhiều câu

Theo code hiện tại (`app/knowledge/index.py`):

1. **Chunk MOP nhiễu nặng.** `cr_passages()` gom `STEP_CHUNK = 12` bước thành một đoạn, mỗi dòng là
   `[Execute!E42] phase | node | command => expected`. Một đoạn như vậy là hỗn hợp CLI, tên node, số hiệu ô —
   vector trung bình hoá cả khối thành một điểm "chung chung về thiết bị mạng", nên khớp yếu với mọi câu hỏi
   nghiệp vụ. Số đoạn MOP lại áp đảo trong chỉ mục → vector MOP tràn vào top-k và đẩy điều khoản QĐ 1703 ra.
   Đây là nguyên nhân chính của 4 câu hỏng, không phải lỗi model.
2. **Đoạn POLICY dài, không đồng đều.** `policy_passages()` cắt theo tiêu đề `#` hoặc khi vượt 1200 ký tự;
   một đoạn có thể chứa nhiều khoản khác nhau, vector bị pha loãng. BM25 không bị ảnh hưởng nhiều vì chỉ cần
   một từ hiếm khớp.
3. **Truncation 2000 ký tự trong script đo.** Cắt cứng ở giữa đoạn chính sách có thể bỏ mất đúng khoản cần tìm;
   đoạn MOP thì ngược lại, 2000 ký tự vẫn đầy lệnh.
4. **Thiếu prefix/instruction.** BGE-M3 không bắt buộc prefix như E5, nhưng đưa `title` vào trước `text`
   (như BM25 đang làm ở `Index.__init__`) giúp rõ loại nội dung; script đo hiện nhúng text thô.
5. **Bất đối xứng độ dài.** Câu hỏi 5–10 từ so với đoạn 1200 ký tự: cosine thiên về đoạn ngắn hoặc đoạn
   "trung bình chung". BM25 có chuẩn hoá độ dài (b=0.75) nên chịu được, vector thì không.

### 1.3 Điều chỉnh đáng thử (xếp theo tỷ lệ lợi ích/công)

| # | Điều chỉnh | Kỳ vọng | Công |
|---|---|---|---|
| 1 | **Hybrid RRF** (BM25 top-50 + vector top-50, k=60) thay vì chỉ vector | Cao — giữ được thế mạnh từ khoá, thêm được câu diễn đạt khác chữ | Thấp |
| 2 | **Lọc theo `kind` khi nhúng**: chỉ embed POLICY / GNOC / GUIDE; MOP để BM25 lo (MOP là mã lệnh, tìm theo từ khoá vẫn đúng hơn) | Cao — bỏ hẳn nguồn nhiễu chính, giảm ~60–70% số đoạn phải nhúng → giảm thời gian dựng chỉ mục | Thấp |
| 3 | **Embed `title + "\n" + text`**, bỏ dòng lệnh khỏi phần nhúng của đoạn MOP nếu vẫn muốn giữ MOP (giữ phase/node/expected) | Trung bình | Thấp |
| 4 | **Cắt đoạn POLICY nhỏ hơn** (400–600 ký tự, giữ ref dòng) riêng cho chỉ mục vector | Trung bình–cao, nhưng đổi ref → phải kiểm tra phần xác minh trích dẫn | Trung bình |
| 5 | **Cache vector theo hash nội dung** (`kb_vectors`) | Bắt buộc về vận hành, không ảnh hưởng chất lượng | Thấp |
| 6 | **Rerank** (bge-reranker-v2-m3) top-20 | Chất lượng tốt nhất, nhưng trên CPU máy này sẽ rất chậm → chỉ thử sau khi 1–4 đã đo xong | Cao |

Thứ tự thử: 2 → 1 → 3 → 4, đo lại sau mỗi bước bằng cùng một bộ câu. Chỉ xét 6 nếu 1–4 chưa đạt.

### 1.4 Rủi ro

- **Thời gian dựng chỉ mục.** 710 ms/đoạn × 1722 đoạn ≈ 20 phút cho lần đầu. Nếu bỏ MOP khỏi chỉ mục vector
  (điều chỉnh #2) thì còn khoảng 500–700 đoạn ≈ 6–8 phút. Vẫn quá dài để làm trong luồng request →
  **bắt buộc dựng nền + có trạng thái "đang chuẩn bị chỉ mục"**.
- **RAM.** Máy còn ~3 GB trống; BGE-M3 ở Ollama chiếm ~2,5 GB. Chạy embedding song song với job AutoCAB có thể
  gây OOM hoặc swap. Phải có giới hạn đồng thời riêng (1 luồng) và không chạy cùng lúc với job rà soát.
- **Vector trong RAM.** 1722 × 1024 float32 ≈ 7 MB — không đáng lo; đọc từ SQLite rồi giữ numpy array là đủ,
  chưa cần vector DB.
- **Ollama có thể tắt.** Mọi đường đi phải lùi về BM25 và báo rõ cho người dùng, không được trả lỗi.
- **Độ trễ truy vấn** 44–117 ms là chấp nhận được, không phải rủi ro.

---

## 2. Đánh giá thiết kế tickbox "Tìm chính xác"

Thiết kế đúng hướng. Các điểm cần chốt trước khi code:

- **Tên tickbox.** "Tìm chính xác" dễ hiểu nhầm là "khớp chính xác chuỗi" (ngược với nghĩa thật). Đề xuất
  **"Tìm kỹ (chậm hơn)"** kèm tooltip "Tìm thêm theo nghĩa, không chỉ theo từ khoá; mất thêm vài giây".
- **Tham số.** Thêm `mode: Literal["fast", "deep"] = "fast"` vào `ChatRequest` (`app/api/cab_schemas.py`),
  áp dụng cho cả `POST /api/chat` và `/api/chat/stream`. Không thêm query param — giữ một chỗ khai báo.
- **Đường truyền.** `ChatRequest.mode` → `workspace_chat.Workspace(..., mode=...)` → `Workspace.search()` →
  `HybridIndex.search(..., mode=...)`. Công cụ `search_knowledge` **không** nhận `mode` từ LLM (người dùng quyết
  định, không phải model). Chat theo CR (`POST /api/crs/{id}/chat`, `app/chat/service.py`,
  `capabilities/registry._search`) ở giai đoạn này giữ nguyên BM25 — ghi rõ là out of scope.
- **Chỉ mục bền.** Bảng `kb_vectors(passage_hash, model, dim, vector BLOB, created_at)` trong cùng file SQLite
  mà `CRRepository` đang dùng (`repo.path`), để `tests/conftest.py` tự chuyển sang `tmp_path`. Khoá theo
  sha256 của `kind|ref|title|text` + tên model → đổi nội dung CR thì chỉ tính lại đoạn đổi.
- **Trạng thái "đang chuẩn bị".** Khi mode=deep mà còn thiếu vector: trả lời bằng BM25 **ngay**, kèm trường
  `retrieval: {"mode": "fast", "reason": "indexing", "ready": 310, "total": 540}` để UI hiện băng chữ
  "Đang chuẩn bị chỉ mục tìm kỹ (310/540)". Không chặn người dùng chờ 8 phút.
- **Fallback.** `AUTOCAB_EMBEDDING_SOURCE=off` hoặc Ollama không trả lời → BM25, `reason: "off"` /
  `"unavailable"`. Không bao giờ ném 5xx vì embedding.
- **Connector.** `app/connectors/embedding.py` theo đúng mẫu `dcim.py`/`vipa.py`: `enabled()`, `embed(texts)`,
  biến `AUTOCAB_EMBEDDING_SOURCE` (`http`|`mock`|`off`, mặc định `off`), `AUTOCAB_EMBEDDING_URL`,
  `AUTOCAB_EMBEDDING_MODEL`, `AUTOCAB_EMBEDDING_BATCH`. Không đọc biến `LLM_*`, không dùng `app/llm/gateway.py`
  (gateway dành cho chat completions; embedding có endpoint và giới hạn đồng thời riêng).
- **ENGINE_VERSION.** Giai đoạn này **không tăng**: chat là đường người dùng chọn, không đổi kết quả đánh giá
  (advisory). Chỉ tăng nếu sau này lấy hybrid làm mặc định cho `search_documents` trong job AutoCAB.
- **UI.** Tickbox nằm trong `.wc-composer-bar` (`app/static/dashboard/chat.html`), trạng thái lưu localStorage
  cùng khoá `autocab.workspace-chat.v1`; `chat.js` gửi `mode` trong body; tăng `?v=` của `chat.html`,
  `chat.js`, `chat.css`.

---

## 3. Kế hoạch thực thi

Thứ tự bắt buộc. **T1 phải xong trước mọi thay đổi tìm kiếm** — quyết định bật/tắt hybrid dựa trên số đo của T1,
không dựa trên cảm nhận.

### T1. Bộ đo tìm kiếm (bắt buộc làm trước)

File chạm: `tests/fixtures/retrieval_gold.jsonl` (mới), `scripts/eval_retrieval.py` (mới),
`tests/test_eval_retrieval.py` (mới), `docs/plans/retrieval_baseline.md` (mới).

```
Task: Bộ câu hỏi có đáp án + script đo recall/MRR cho tìm kiếm

Completion Criteria:
- [ ] tests/fixtures/retrieval_gold.jsonl: 30–50 dòng, mỗi dòng
      {"id": str, "query": str, "cr_id": str|null, "relevant_refs": [str], "group": "lexical"|"paraphrase"|"code"}
      - lexical: dùng đúng thuật ngữ có trong hồ sơ (~12 câu)
      - paraphrase: diễn đạt khác chữ, gồm 5 câu đã thử trong /tmp/embed_bench.py (~18 câu)
      - code: hỏi theo mã node/VRF/IP/ô MOP (~10 câu)
      Ref phải là ref thật do người chọn, lấy từ 13 CR trong workspace và QĐ 1703. Không để LLM sinh đáp án.
- [ ] scripts/eval_retrieval.py: đọc fixture, dựng Workspace index (hoặc knowledge.Index khi có cr_id),
      in bảng recall@5, recall@10, MRR theo từng group và tổng; tham số --method bm25|vector|hybrid|hybrid-rerank
      (ở T1 chỉ bm25 chạy được, các method khác in "chưa có"); --json để xuất số đo máy đọc được
- [ ] Chạy offline, không gọi LLM gateway; không ghi vào DB thật
- [ ] Số đo BM25 ghi vào docs/plans/retrieval_baseline.md (ngày, commit, bảng số)
- [ ] tests/test_eval_retrieval.py ≥ 4 ca: recall@k đúng trên bộ dựng tay, MRR đúng, ref không tồn tại
      trong chỉ mục → báo lỗi rõ chứ không tính là trượt ngầm, fixture rỗng → thoát sạch
- [ ] pytest tests/ -q → 0 failed

Out of Scope: thay đổi bất kỳ logic tìm kiếm nào.
```

### T2. Connector embedding

File chạm: `app/connectors/embedding.py` (mới), `app/main.py` (health), `.env.example`,
`tests/test_embedding_connector.py` (mới), `requirements.txt` (numpy nếu chưa có).

```
Task: Connector embedding với 3 nguồn http|mock|off

Completion Criteria:
- [ ] enabled() -> bool; source() -> str; dim() -> int
- [ ] embed(texts: list[str], *, client: httpx.Client | None = None) -> list[list[float]] | None
      - gọi POST {AUTOCAB_EMBEDDING_URL}/v1/embeddings, body {"model": ..., "input": [...]}
      - gom lô theo AUTOCAB_EMBEDDING_BATCH (mặc định 16), tuần tự (1 lô một lúc, máy ít RAM)
      - timeout mỗi lô 120 s; thử lại 2 lần với backoff 1 s / 3 s khi lỗi mạng hoặc 5xx
      - sai số chiều vector giữa các đoạn → ValueError
      - trả None khi source=off hoặc hết lượt thử (không ném ra ngoài)
- [ ] mock: vector tất định dim=64 sinh từ băm token (dùng app.advisor.policy.tokens), chuẩn hoá L2,
      không cần mạng — để test và CI chạy được
- [ ] GET /api/health thêm "embedding": {"source": ..., "model": ..., "dim": ...}
- [ ] tests/test_embedding_connector.py ≥ 6 ca (httpx.MockTransport): lô đúng kích thước, thử lại rồi thành công,
      thử lại hết lượt trả None, off trả None, lệch chiều ném ValueError, mock tất định (gọi 2 lần ra 1 kết quả)
- [ ] .env.example có 4 biến mới kèm chú thích tiếng Việt
- [ ] pytest tests/ -q → 0 failed

Out of Scope: rerank, lưu vector, đổi tìm kiếm.
```

### T3. Lưu vector bền + dựng chỉ mục nền

File chạm: `app/knowledge/vector_store.py` (mới), `app/knowledge/index.py` (thêm `passage_hash`),
`tests/test_vector_store.py` (mới).

```
Task: Bảng kb_vectors và việc dựng chỉ mục chạy nền

Completion Criteria:
- [ ] SCHEMA: kb_vectors(passage_hash TEXT, model TEXT, dim INTEGER, vector BLOB, created_at TEXT,
      PRIMARY KEY(passage_hash, model)); dùng app.storage.sqlite.sqlite_transaction, raw SQL có tham số
- [ ] knowledge.passage_hash(p) = sha256("{kind}|{ref}|{title}|{text}") — hàm thuần, có test
- [ ] VectorStore(path, model): get_many(hashes) -> dict[hash, np.ndarray]; put_many(items); count(hashes) -> int
- [ ] vector BLOB là float32 little-endian (np.asarray(v, dtype="<f4").tobytes()); đọc lại bằng np.frombuffer
- [ ] ensure(passages, *, budget_seconds: float | None) -> dict{"ready": int, "total": int, "done": bool}:
      chỉ nhúng đoạn chưa có hash, dừng khi hết budget (checkpoint sau mỗi lô → chạy lại là tiếp tục)
- [ ] Chỉ nhúng đoạn có kind trong EMBED_KINDS = {"POLICY", "GNOC", "GUIDE"}; MOP để BM25 lo
      (lý do: mục 1.2 của tài liệu này — ghi comment trong code)
- [ ] Văn bản đem nhúng là title + "\n" + text, cắt ở 1200 ký tự
- [ ] Một luồng nền duy nhất (threading.Lock toàn tiến trình); không chạy khi source=off
- [ ] tests/test_vector_store.py ≥ 6 ca (dùng source=mock, tmp_path): ghi/đọc đúng vector, không nhúng lại đoạn
      đã có, đổi text → hash đổi → nhúng lại, hết budget → done=False và lần sau tiếp tục,
      lọc đúng EMBED_KINDS, hai lần ensure song song không ghi trùng
- [ ] pytest tests/ -q → 0 failed

Out of Scope: gộp kết quả, API, UI.
```

### T4. HybridIndex (gộp RRF)

File chạm: `app/knowledge/index.py`, `tests/test_hybrid_index.py` (mới).

```
Task: HybridIndex gộp BM25 và vector bằng RRF

Completion Criteria:
- [ ] class HybridIndex(Index): thêm tham số store (VectorStore | None)
- [ ] search(query, k, kinds, mode="fast"):
      - mode="fast" → y hệt Index.search hiện tại (so sánh kết quả bằng test hồi quy)
      - mode="deep" → BM25 top-50 + vector cosine top-50 (chỉ trên đoạn đã có vector),
        gộp RRF score = Σ 1/(60 + rank), cắt top-k
      - đoạn không có vector vẫn vào qua nhánh BM25, không bị loại
- [ ] Đầu ra giữ nguyên hình dạng {ref, title, text, kind, score} → chat, search_knowledge,
      search_documents không phải sửa; thêm trường "method": "bm25"|"vector"|"both" cho mỗi hit để debug
- [ ] mode="deep" mà store None / embedding off / query embed lỗi → tự lùi về fast, không ném lỗi
- [ ] Vector của câu hỏi không lưu vào kb_vectors (query khác passage)
- [ ] tests/test_hybrid_index.py ≥ 7 ca: fast giống hệt bản cũ, RRF xếp hạng đúng trên dữ liệu dựng tay,
      đoạn chỉ có ở một nhánh vẫn xuất hiện, lọc kinds vẫn đúng ở deep, store rỗng → lùi fast,
      k lớn hơn số đoạn, query rỗng
- [ ] pytest tests/ -q → 0 failed

Out of Scope: rerank.
```

### T5. Đo lại và chốt cấu hình (cổng quyết định)

File chạm: `scripts/eval_retrieval.py` (bật method vector/hybrid), `docs/plans/retrieval_baseline.md`.

```
Task: Đo BM25 / vector / hybrid trên bộ T1 và chốt có dùng hybrid không

Completion Criteria:
- [ ] Chạy đủ 3 method với embedding thật (Ollama bge-m3), ghi bảng số vào retrieval_baseline.md
- [ ] Ghi cả thời gian dựng chỉ mục thật và thời gian trung bình mỗi truy vấn
- [ ] Tiêu chí chấp nhận hybrid: recall@5 nhóm "paraphrase" tăng ≥ 10 điểm phần trăm tuyệt đối so với BM25,
      VÀ recall@5 nhóm "code" không giảm quá 2 điểm, VÀ độ trễ truy vấn thêm < 500 ms
- [ ] Không đạt → ghi rõ kết luận "không bật", thử tiếp điều chỉnh #3/#4 ở mục 1.3 rồi đo lại (tối đa 2 vòng);
      vẫn không đạt thì dừng ở T5, không làm T6–T7
- [ ] Đạt → tiếp T6

Out of Scope: đổi mặc định của job AutoCAB.
```

### T6. Tham số mode trong API

File chạm: `app/api/cab_schemas.py`, `app/api/cab_capabilities.py`, `app/chat/workspace.py`,
`tests/test_workspace_chat.py` (có sẵn) hoặc `tests/test_chat_mode.py` (mới).

```
Task: ChatRequest.mode và trạng thái chỉ mục trong câu trả lời

Completion Criteria:
- [ ] ChatRequest thêm mode: Literal["fast", "deep"] = "fast" (Pydantic v2)
- [ ] POST /api/chat và /api/chat/stream truyền mode xuống Workspace; response_model giữ ChatAnswer,
      thêm trường retrieval: {"mode": str, "reason": str|None, "ready": int, "total": int}
- [ ] Ở stream, trạng thái chỉ mục phát ngay trong sự kiện đầu tiên (event "retrieval"), trước các event "tool"
- [ ] mode="deep": nếu chỉ mục chưa đủ thì khởi động việc dựng nền (budget 20 s mỗi lượt hỏi),
      trả lời bằng BM25 với reason="indexing"; nếu embedding off → reason="off"; lỗi gọi → reason="unavailable"
- [ ] mode không hợp lệ → 422 (Pydantic lo)
- [ ] Công cụ search_knowledge của LLM KHÔNG có tham số mode (mô tả công cụ không đổi)
- [ ] Test ≥ 6 ca: mặc định fast, deep với embedding mock cho kết quả, deep khi off lùi fast + reason,
      mode sai → 422, sự kiện retrieval có trong SSE, chat theo CR (/api/crs/{id}/chat) không đổi hành vi
- [ ] pytest tests/ -q → 0 failed

Out of Scope: UI.
```

### T7. Tickbox trên giao diện

File chạm: `app/static/dashboard/chat.html`, `chat.js`, `chat.css`,
`tests/frontend_chat_mode.test.cjs` (mới).

```
Task: Tickbox "Tìm kỹ (chậm hơn)" ở khung soạn câu hỏi

Completion Criteria:
- [ ] <label class="wc-deep"><input type="checkbox" id="wc-deep"> Tìm kỹ (chậm hơn)</label> trong .wc-composer-bar,
      có title giải thích "Tìm thêm theo nghĩa, không chỉ theo từ khoá; mất thêm vài giây"
- [ ] chat.js gửi mode: deep ? "deep" : "fast" trong body của /api/chat/stream
- [ ] Lưu lựa chọn vào localStorage (khoá autocab.workspace-chat.v1), nạp lại khi mở trang
- [ ] Sự kiện retrieval với reason="indexing" → hiện dòng "Đang chuẩn bị chỉ mục tìm kỹ (ready/total)";
      reason="off"/"unavailable" → "Chưa bật tìm kỹ, đang dùng tìm theo từ khoá"
- [ ] fetch() thuần, không thư viện ngoài, không inline style; tăng ?v= cho chat.html/js/css
- [ ] tests/frontend_chat_mode.test.cjs ≥ 4 ca: mặc định không tick → body có mode "fast";
      tick → "deep"; lựa chọn giữ lại sau khi nạp lại; băng chữ hiện đúng theo từng reason
- [ ] pytest tests/ -q → 0 failed; node --test tests/frontend_chat_mode.test.cjs pass

Out of Scope: tickbox cho màn CAB Studio.
```

### T8. Hoàn tất tài liệu

File chạm: `AGENTS.md` (mục 3 và 4.6), `docs/FAILURE_LOG.md`, `docs/plans/retrieval_baseline.md`,
`docs/plans/KE_HOACH_PHAT_TRIEN_KHO_TRI_THUC.md` (đánh dấu GĐ0/GĐ2 đã làm tới đâu).

```
Task: Cập nhật harness

Completion Criteria:
- [ ] AGENTS.md mục 3: thêm app/knowledge/vector_store.py, app/connectors/embedding.py
- [ ] AGENTS.md mục 4.6: một đoạn về tìm kiếm lai, biến AUTOCAB_EMBEDDING_*, quy tắc "deep là lựa chọn của
      người dùng, mặc định vẫn BM25, không tăng ENGINE_VERSION cho đường chat"
- [ ] FAILURE_LOG ghi lại việc vector thuần kém BM25 (layer L1 — thiếu bộ đo trước khi làm)
- [ ] pytest tests/ -q → 0 failed
```

---

## 4. Những việc KHÔNG làm trong kế hoạch này

- Rerank (bge-reranker-v2-m3) — chỉ xét sau khi T5 có số đo; CPU máy hiện tại nhiều khả năng không kham nổi.
- Vector DB riêng (FAISS, Qdrant) — numpy + SQLite đủ cho ~2000 đoạn.
- Đổi tìm kiếm trong job AutoCAB / `search_documents` / chat theo CR.
- Fine-tune hay đổi model embedding.
- Nạp tài liệu mới vào kho (GĐ4 của kế hoạch tổng).
