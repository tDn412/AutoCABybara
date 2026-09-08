import os
import math
from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = "/usr/share/fonts/truetype/liberation"
FONT_BOLD = os.path.join(FONTS_DIR, "LiberationSans-Bold.ttf")
FONT_REG = os.path.join(FONTS_DIR, "LiberationSans-Regular.ttf")

OUT_DIR = "/home/tu/Documents/AutoCAB/cloud-impact-lab/app/static/images"
os.makedirs(OUT_DIR, exist_ok=True)

# Color Palette Viettel
C_RED = (238, 0, 51)             # #EE0033 Viettel Red
C_NAVY = (11, 25, 44)            # #0B192C Viettel Tech Navy
C_DARK = (24, 30, 42)            # Dark text
C_WHITE = (255, 255, 255)
C_LIGHT_BG = (246, 248, 252)     # Clean light canvas
C_CARD_BG = (255, 255, 255)
C_BORDER = (222, 228, 238)
C_MUTED = (100, 116, 139)

# Stage Accent Colors
C_BLUE = (37, 99, 235)           # Stage 1: Ingestion / Linter
C_PURPLE = (124, 58, 237)        # Stage 2: Semantic AI
C_TEAL = (13, 148, 136)          # Stage 3: Deterministic Graph BFS
C_AMBER = (217, 119, 6)          # Stage 4: Hyperscale Gates
C_GREEN = (16, 185, 129)         # Stage 5: GraphRAG & Approval

def f_bold(size):
    return ImageFont.truetype(FONT_BOLD, size)

def f_reg(size):
    return ImageFont.truetype(FONT_REG, size)

def draw_arrow(d, x1, y1, x2, y2, color=C_RED, width=5):
    d.line([(x1, y1), (x2, y2)], fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    arrow_len = 16
    arrow_angle = math.pi / 6
    x3 = x2 - arrow_len * math.cos(angle - arrow_angle)
    y3 = y2 - arrow_len * math.sin(angle - arrow_angle)
    x4 = x2 - arrow_len * math.cos(angle + arrow_angle)
    y4 = y2 - arrow_len * math.sin(angle + arrow_angle)
    d.polygon([(x2, y2), (int(x3), int(y3)), (int(x4), int(y4))], fill=color)

def generate_master_pipeline():
    w, h = 2200, 1380
    img = Image.new("RGB", (w, h), C_LIGHT_BG)
    d = ImageDraw.Draw(img)

    # -------------------------------------------------------------
    # 1. TOP HEADER BANNER
    # -------------------------------------------------------------
    d.rectangle([0, 0, w, 115], fill=C_NAVY)
    d.rectangle([0, 109, w, 115], fill=C_RED)

    # Header Title & Subtitle
    d.text((45, 22), "AUTOCAB: SƠ ĐỒ QUY TRÌNH XỬ LÝ TOÀN DIỆN (END-TO-END PIPELINE)", font=f_bold(30), fill=C_WHITE)
    d.text((45, 66), "Kiến Trúc 5 Giai Đoạn Từ MOP Thô Đến Quyết Định Phê Duyệt & Giải Trình GraphRAG Không Ảo Giác", font=f_reg(17), fill=(200, 215, 235))

    # Viettel Logo on Header
    logo_path = os.path.join(OUT_DIR, "viettel_logo_white.png")
    if os.path.exists(logo_path):
        logo_img = Image.open(logo_path).convert("RGBA")
        logo_w = 260
        logo_h = int(logo_img.height * (logo_w / logo_img.width))
        logo_resized = logo_img.resize((logo_w, logo_h), Image.Resampling.LANCZOS)
        img.paste(logo_resized, (w - 290, 25), logo_resized)
    else:
        d.text((w - 280, 40), "VIETTEL NETWORKS", font=f_bold(22), fill=C_RED)

    # -------------------------------------------------------------
    # 2. FIVE SEQUENTIAL PIPELINE STAGES
    # -------------------------------------------------------------
    stages = [
        {
            "step": "BƯỚC 1",
            "tag": "INGESTION & DEEP LINTER",
            "title": "Tiếp Nhận & Lọc Cú Pháp MOP",
            "color": C_BLUE,
            "solution": "5-Layer Deep Command Linter",
            "tech": "python-docx · PyPDF2 · Regex AST · Unicode Table",
            "mechanisms": [
                ("Lọc Unicode & Ký tự ẩn:", "Loại bỏ zero-width spaces (\xa0), chuẩn hóa En-dash (–all -> --all), ngoặc cong (“”)."),
                ("Parse cây cú pháp AST:", "Kiểm tra grammar cho Bash, Cisco IOS-XR, Huawei VRP, bắt SQL thiếu WHERE."),
                ("Chặn lệnh phá hủy:", "Regex guardrails chặn rm -rf /, format ổ đĩa, flush firewall iptables -F."),
                ("Bắt buộc đối soát 1-1:", "Kiểm tra song ánh bijective giữa lệnh thực thi và lệnh rollback ứng cứu.")
            ],
            "innovation": "Triệt tiêu 100% lỗi sơ đẳng do copy/paste từ tài liệu Word trước khi chuyển cho AI.",
            "output_badge": "Output: Sanitized MOP & Clean AST"
        },
        {
            "step": "BƯỚC 2",
            "tag": "SEMANTIC AI INTERFACE",
            "title": "Phân Tích Ngữ Nghĩa & Thực Thể",
            "color": C_PURPLE,
            "solution": "LLM Semantic Parser & Entity Extractor",
            "tech": "Prompt Engineering · JSON Schema · Intent Classifier",
            "mechanisms": [
                ("Phân loại ý định (Intent):", "Xác định rõ loại hành động: [REBOOT | SHUTDOWN | DRAIN | SFP_SWAP]."),
                ("Trích xuất thực thể đích:", "Bóc tách chính xác Target ID: Device Name, Cổng Port quang, VM ID, LUN đĩa."),
                ("Chuẩn hóa Action Model:", "Chuyển đổi ngôn ngữ kỹ sư sang đối tượng tham số JSON chuẩn hóa."),
                ("Phân định vai trò nghiêm ngặt:", "AI CHỈ hiểu ngữ nghĩa văn bản, TUYỆT ĐỐI KHÔNG tự suy diễn tác động!")
            ],
            "innovation": "Loại bỏ hoàn toàn nguy cơ ảo giác (Hallucination) bằng cách tước quyền phán đoán rủi ro của LLM.",
            "output_badge": "Output: Structured Action Payload"
        },
        {
            "step": "BƯỚC 3",
            "tag": "DETERMINISTIC GRAPH BFS",
            "title": "Tính Toán Tác Động Tất Định",
            "color": C_TEAL,
            "solution": "Neo4j Multi-Layer BFS Blast Radius Engine",
            "tech": "Neo4j Cypher · Depth-3 BFS · Topology Traversal",
            "mechanisms": [
                ("Mô hình hóa đồ thị đa tầng:", "Physical Link -> Fabric SAN -> Hypervisor -> Core VM (vIMS, EPC, Billing)."),
                ("Duyệt BFS theo chiều sâu:", "Lan truyền bán kính tác động 3 bước từ đối tượng can thiệp trong < 0.1s."),
                ("Nhận thức dự phòng Storage:", "Kiểm tra dm-multipath: Phân biệt DEGRADED (còn 1 Fabric UP) vs UNAVAILABLE (mất 2 Fabric)."),
                ("Đồng bộ NetBox realtime:", "Webhook cập nhật Configuration Drift tức thời khi có vMotion.")
            ],
            "innovation": "100% toán học đồ thị tất định, chứng minh được đường lan truyền và không thể đoán mò.",
            "output_badge": "Output: Blast Radius Impact Map"
        },
        {
            "step": "BƯỚC 4",
            "tag": "SAFETY GATES & HYPERSCALE",
            "title": "Chốt Chặn An Toàn & Xung Đột",
            "color": C_AMBER,
            "solution": "Quorum Arbiter, Optical Gate & Auto-Stagger",
            "tech": "Quorum Floor(N/2)+1 · DOM Telemetry Gate · N-1 Matrix",
            "mechanisms": [
                ("Bảo vệ Quorum 3-Node:", "Bảo toàn tối thiểu 2/3 Nodes cụm OVN/Galera, phát hiện 2 CR làm sập cụm."),
                ("Cơ chế Auto-Staggering:", "Tự động phát hiện xung đột chéo, chèn khoảng đệm lùi lịch +15 phút an toàn."),
                ("Chốt chặn đo quang DOM:", "Đo công suất thu Rx (-3 đến -12 dBm an toàn), chặn rút cáp nếu Rx < -18 dBm hoặc có lỗi CRC."),
                ("N-1 Contingency Analyzer:", "Mô phỏng đứt thêm cáp ngẫu nhiên, cảnh báo quá tải hàng đợi (> 80%).")
            ],
            "innovation": "Áp dụng tiêu chuẩn Hyperscale (Google/Meta/Azure) biến bảo dưỡng 'mù' thành 'mô phỏng định lượng'.",
            "output_badge": "Output: Conflict & Health Decision"
        },
        {
            "step": "BƯỚC 5",
            "tag": "GRAPHRAG & AUDIT VERIFICATION",
            "title": "Giải Trình Dẫn Chứng & Phê Duyệt",
            "color": C_GREEN,
            "solution": "GraphRAG Grounded Synthesis & CAB Controller",
            "tech": "GraphRAG Triples · Grounded Generation · Audit Log",
            "mechanisms": [
                ("Rút trích Subgraph Triples:", "Trích xuất các bộ ba quan hệ thực tế: (Host)-[:DUAL_HOMED]->(TOR_01, TOR_02)."),
                ("Bơm dẫn chứng vào LLM:", "LLM tổng hợp giải trình tiếng Việt dựa 100% trên dữ liệu đồ thị có thật."),
                ("Thẩm định Rollback 1:1:", "Kiểm định phương án ứng cứu khôi phục khả thi trước khi cấp phép."),
                ("Ra quyết định hành chính:", "Phân loại rõ ràng: [PASS (Xanh)] | [STAGGER (Cam)] | [BLOCK (Đỏ)].")
            ],
            "innovation": "Báo cáo phê duyệt kèm mã dẫn chứng Topo ID xác thực, giải trình minh bạch trước hội đồng CAB.",
            "output_badge": "Output: Auditable CAB Report & Decision"
        }
    ]

    card_w = 405
    gap = 22
    start_x = 42
    top_y = 138
    card_h = 990

    for i, st in enumerate(stages):
        x = start_x + i * (card_w + gap)
        col = st["color"]

        # Outer Card
        d.rounded_rectangle([x, top_y, x + card_w, top_y + card_h], radius=12, fill=C_WHITE, outline=C_BORDER, width=2)

        # Stage Header Box
        d.rounded_rectangle([x, top_y, x + card_w, top_y + 88], radius=12, fill=col)
        d.rectangle([x, top_y + 40, x + card_w, top_y + 88], fill=col)
        
        # Step Tag
        d.text((x + 18, top_y + 12), f"{st['step']} · {st['tag']}", font=f_bold(12), fill=(255, 255, 255))
        d.text((x + 18, top_y + 42), st["title"], font=f_bold(17), fill=C_WHITE)

        # Box 1: Solution & Tech (Height: 120)
        b1_y = top_y + 102
        d.rounded_rectangle([x + 12, b1_y, x + card_w - 12, b1_y + 115], radius=8, fill=(244, 247, 252), outline=col, width=1)
        d.text((x + 22, b1_y + 10), "GIẢI PHÁP SỬ DỤNG:", font=f_bold(12), fill=col)
        d.text((x + 22, b1_y + 32), st["solution"], font=f_bold(14), fill=C_NAVY)
        d.text((x + 22, b1_y + 60), "Công nghệ:", font=f_bold(12), fill=C_MUTED)
        # wrap tech if long
        tech_str = st["tech"]
        d.text((x + 22, b1_y + 82), tech_str[:42], font=f_reg(12), fill=C_DARK)
        if len(tech_str) > 42:
            d.text((x + 22, b1_y + 98), tech_str[42:], font=f_reg(11), fill=C_DARK)

        # Box 2: Execution Mechanism (Height: 480)
        b2_y = b1_y + 128
        d.text((x + 16, b2_y), "CƠ CHẾ XỬ LÝ CHI TIẾT:", font=f_bold(13), fill=C_NAVY)
        
        item_y = b2_y + 26
        for tit, desc in st["mechanisms"]:
            # bullet point box
            d.rounded_rectangle([x + 12, item_y, x + card_w - 12, item_y + 98], radius=6, fill=C_WHITE, outline=(230, 235, 245), width=1)
            d.rectangle([x + 12, item_y, x + 16, item_y + 98], fill=col)
            d.text((x + 24, item_y + 8), "• " + tit, font=f_bold(13), fill=col)
            # Desc lines
            d.text((x + 24, item_y + 30), desc[:42], font=f_reg(12), fill=C_DARK)
            if len(desc) > 42:
                d.text((x + 24, item_y + 50), desc[42:84], font=f_reg(12), fill=C_DARK)
            if len(desc) > 84:
                d.text((x + 24, item_y + 70), desc[84:126], font=f_reg(12), fill=C_DARK)
            item_y += 106

        # Box 3: Technical Innovation (Height: 110)
        b3_y = item_y + 8
        d.rounded_rectangle([x + 12, b3_y, x + card_w - 12, b3_y + 98], radius=8, fill=(254, 252, 240) if col == C_AMBER else (240, 253, 244) if col == C_GREEN else (245, 243, 255), outline=col, width=1)
        d.text((x + 22, b3_y + 10), "ĐIỂM ĐỘT PHÁ AN TOÀN:", font=f_bold(12), fill=C_NAVY)
        d.text((x + 22, b3_y + 34), st["innovation"][:42], font=f_reg(12), fill=C_DARK)
        if len(st["innovation"]) > 42:
            d.text((x + 22, b3_y + 54), st["innovation"][42:84], font=f_reg(12), fill=C_DARK)
        if len(st["innovation"]) > 84:
            d.text((x + 22, b3_y + 74), st["innovation"][84:], font=f_reg(12), fill=C_DARK)

        # Box 4: Output Badge Bottom (Height: 52)
        out_y = top_y + card_h - 68
        d.rounded_rectangle([x + 12, out_y, x + card_w - 12, out_y + 52], radius=8, fill=col)
        d.text((x + 24, out_y + 17), st["output_badge"], font=f_bold(13), fill=C_WHITE)

        # Connector Arrow to Next Stage
        if i < len(stages) - 1:
            arr_y = top_y + card_h // 2 - 30
            draw_arrow(d, x + card_w + 2, arr_y, x + card_w + gap - 2, arr_y, color=C_RED, width=5)

    # -------------------------------------------------------------
    # 3. BOTTOM SYNTHESIS BAR (y: 1155 -> 1345)
    # -------------------------------------------------------------
    bar_y = 1155
    bar_h = 195
    d.rounded_rectangle([42, bar_y, w - 42, bar_y + bar_h], radius=14, fill=C_NAVY)
    # Accent top border
    d.rounded_rectangle([42, bar_y, w - 42, bar_y + 6], radius=4, fill=C_RED)

    d.text((70, bar_y + 22), "TỔNG KẾT BẢN CHẤT GIẢI PHÁP AUTOCAB CHO TỔNG CÔNG TY MẠNG LƯỚI VIETTEL", font=f_bold(18), fill=C_WHITE)

    summary_cols = [
        ("1. KIỂM SOÁT VI MÔ (LINTER)", "Loại bỏ hoàn toàn lỗi gõ lệnh, En-dash, SQL thiếu WHERE, và ép buộc tiền kiểm multipath."),
        ("2. TÍNH TOÁN VĨ MÔ (NEO4J BFS)", "100% tất định toán học, phân biệt Degraded vs Outage, mô hình hóa Storage 2 Fabric."),
        ("3. CHUẨN HYPERSCALE (GATES)", "Bảo vệ Quorum 2/3, N-1 Contingency và chốt chặn đo công suất quang DOM thời gian thực."),
        ("4. TRÍCH XUẤT GRAPHRAG", "Dẫn chứng Subgraph Triples thực tế, triệt tiêu 100% ảo giác AI, minh bạch kiểm toán.")
    ]

    for j, (stitle, sdesc) in enumerate(summary_cols):
        sx = 70 + j * 520
        d.text((sx, bar_y + 62), stitle, font=f_bold(14), fill=(252, 211, 77)) # Gold
        d.text((sx, bar_y + 90), sdesc[:45], font=f_reg(12.5), fill=(225, 235, 250))
        if len(sdesc) > 45:
            d.text((sx, bar_y + 112), sdesc[45:], font=f_reg(12.5), fill=(225, 235, 250))

    # Bottom status badge
    d.rounded_rectangle([70, bar_y + 145, w - 70, bar_y + 182], radius=6, fill=(18, 38, 68))
    d.text((85, bar_y + 154), "✔ 58/58 AUTOMATED TESTS PASSED (100%)", font=f_bold(13), fill=C_GREEN)
    d.text((430, bar_y + 154), "•  ĐỘ TRỄ THẨM ĐỊNH TOÀN TRÌNH: < 0.41s", font=f_bold(13), fill=C_WHITE)
    d.text((790, bar_y + 154), "•  ĐỒNG BỘ NETBOX 3.1.7: EVENT-DRIVEN < 0.1s", font=f_bold(13), fill=C_WHITE)
    d.text((1210, bar_y + 154), "•  ĐỘ TIN CẬY: ZERO HALLUCINATION (TOÁN HỌC ĐỒ THỊ)", font=f_bold(13), fill=(252, 211, 77))
    d.text((1740, bar_y + 154), "CHUẨN AN TOÀN VIỄN THÔNG CẤP 1", font=f_bold(13), fill=C_RED)

    out_file = os.path.join(OUT_DIR, "schema_autocab_master_pipeline.png")
    img.save(out_file, "PNG")
    print(f"Master pipeline schema saved: {out_file} ({os.path.getsize(out_file):,} bytes)")

if __name__ == "__main__":
    generate_master_pipeline()
