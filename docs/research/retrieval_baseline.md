# Số đo tìm kiếm cơ sở (BM25)

Ngày: 2026-10-18 · bộ câu hỏi: `tests/fixtures/retrieval_gold.jsonl` (39 dòng, **bản nháp chờ người duyệt**)

Chạy: `PYTHONPATH=. .venv/bin/python scripts/eval_retrieval.py --method bm25`

| Nhóm | n | recall@5 | recall@10 | MRR |
|---|---|---|---|---|
| lexical (đúng thuật ngữ) | 12 | 0,917 | 1,000 | 0,875 |
| paraphrase (khác chữ) | 17 | 0,882 | 0,941 | 0,743 |
| code (mã node/VRF/IP/ô) | 10 | 0,643 | 0,747 | 0,711 |
| tất cả | 39 | 0,832 | 0,909 | 0,775 |

## Lưu ý khi đọc số
- Câu hỏi lexical và paraphrase do người soạn **sau khi đã đọc đoạn nguồn**, nên có thể vô tình trùng chữ với đoạn đúng; số BM25 ở nhóm paraphrase vì thế có thể cao hơn thực tế. Cần BO viết thêm câu hỏi tự nhiên trước khi dùng số này để quyết định.
- Câu hỏi lexical và paraphrase mới chỉ hỏi về QĐ 1703, chưa có câu về mô tả GNOC, Guide.
- Nhóm code: đáp án sinh bằng khớp chuỗi chính xác trong chỉ mục (không do LLM), chỉ giữ chuỗi có 1–5 đoạn đúng.
- Câu có hơn 5 đoạn đúng thì recall@5 không thể đạt 1.

---

# Vòng đo T5: BM25 so với vector so với hybrid (18/10/2026)

Embedding: bge-m3 qua Ollama trên CPU, chỉ nhúng đoạn QĐ 1703, GNOC, Guide (đoạn MOP để BM25). Dựng vector lần đầu mất 74 giây.

| Phương pháp | lexical | paraphrase | code | tất cả (recall@5) | MRR | ms/câu |
|---|---|---|---|---|---|---|
| BM25 | 0,917 | 0,882 | 0,643 | 0,832 | 0,775 | 9 |
| Vector | 1,000 | 0,765 | 0,070 | 0,659 | 0,489 | 110 |
| Hybrid, RRF 1:1 (vòng 1) | 1,000 | 0,814 | 0,373 | 0,758 | 0,689 | 137 |

Vòng 2 (thử trọng số RRF và chuyển câu hỏi dạng mã về BM25, vector lấy từ vòng 1):

| Biến thể | lexical | paraphrase | code | tất cả | MRR |
|---|---|---|---|---|---|
| RRF 2:1 (BM25:vector) | 1,000 | 0,902 | 0,367 | 0,795 | 0,688 |
| RRF 3:1 | 1,000 | 0,902 | 0,527 | 0,836 | 0,706 |
| RRF 2:1 + câu hỏi dạng mã chạy BM25 | 1,000 | 0,902 | 0,577 | 0,849 | 0,743 |

## Kết luận: không bật hybrid
Tiêu chí chấp nhận là paraphrase tăng ít nhất 10 điểm so với BM25 (0,882 → ≥ 0,982) và code không giảm quá 2 điểm. Biến thể tốt nhất chỉ tăng paraphrase 2 điểm (0,902) và code vẫn giảm 6 điểm. Độ trễ thêm khoảng 130 ms (đạt, dưới 500 ms).

## Vì sao số đo chưa quyết định được
- Câu hỏi paraphrase do người soạn sau khi đọc đoạn nguồn nên BM25 đã đạt 0,88, không còn chỗ để embedding cải thiện. Một câu ở nhóm này tương đương khoảng 6 điểm phần trăm.
- Nhóm code: vector gần như vô dụng (0,07) và kéo hybrid xuống, đúng như dự đoán; đáp án của nhóm này phần lớn là đoạn MOP vốn không được nhúng.
- Cần câu hỏi do BO tự viết, gồm cả câu hỏi về GNOC và Guide, rồi đo lại trước khi kết luận về giá trị của embedding.

---

# Cải thiện tách từ cho tên node, VRF và IP (18/10/2026)

Nguyên nhân nhóm "code" thấp: địa chỉ IP bị chẻ thành các số rời (`10.29.88.145` → `10`, `29`, `88`, `145`) và octet một chữ số bị bỏ (`10.10.2.1` chỉ còn `10`, `10`); tên VRF chỉ khớp theo từng mảnh. Bộ tách từ riêng của chỉ mục (`index_tokens` trong `app/knowledge/index.py`) giữ nguyên địa chỉ IPv4 (kèm dạng không có `/độ dài`) và giữ cả tên ghép lẫn từng mảnh. Bộ tách từ truy xuất QĐ 1703 (`app.advisor.policy.tokens`) không đổi.

| BM25 (recall@5) | lexical | paraphrase | code | tất cả | MRR |
|---|---|---|---|---|---|
| Trước | 0,917 | 0,882 | 0,643 | 0,832 | 0,775 |
| Sau | 0,917 | 0,882 | 0,967 | 0,915 | 0,849 |

Lưu ý: bộ câu hỏi nhóm code (10 câu) cũng là bộ dùng để tìm ra nguyên nhân, nên mức tăng có thể lạc quan; hai nhóm còn lại không đổi cho thấy thay đổi không làm kém đi ở chỗ khác. Cần thêm câu hỏi tra theo mã do BO nêu để kiểm lại.
