import os
import math
from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = "/usr/share/fonts/truetype/liberation"
FONT_BOLD = os.path.join(FONTS_DIR, "LiberationSans-Bold.ttf")
FONT_REG = os.path.join(FONTS_DIR, "LiberationSans-Regular.ttf")

OUT_DIR = "/home/tu/Documents/AutoCAB/cloud-impact-lab/app/static/images"
os.makedirs(OUT_DIR, exist_ok=True)

# Brand colors
C_RED = (238, 0, 51)          # Viettel Red
C_NAVY = (11, 25, 44)         # Viettel Tech Navy
C_WHITE = (255, 255, 255)
C_DARK = (30, 35, 45)
C_LIGHT_BG = (246, 248, 251)
C_CARD_BG = (255, 255, 255)
C_BORDER = (220, 226, 235)
C_MUTED = (115, 128, 145)
C_GREEN = (16, 185, 129)      # Emerald
C_AMBER = (245, 158, 11)      # Warning Amber
C_BLUE = (37, 99, 235)        # Tech Blue
C_PURPLE = (124, 58, 237)     # Accent Purple
C_CYAN = (6, 182, 212)

def f_bold(size):
    return ImageFont.truetype(FONT_BOLD, size)

def f_reg(size):
    return ImageFont.truetype(FONT_REG, size)

def draw_header(d, w, title, subtitle):
    # Top banner background
    d.rectangle([0, 0, w, 90], fill=C_NAVY)
    # Viettel Red accent stripe
    d.rectangle([0, 86, w, 90], fill=C_RED)
    
    # Title & Subtitle
    d.text((35, 18), title, font=f_bold(28), fill=C_WHITE)
    d.text((35, 54), subtitle, font=f_reg(16), fill=(180, 195, 215))
    
    # Viettel tag right
    d.text((w - 230, 32), "VIETTEL NETWORKS", font=f_bold(18), fill=C_RED)

def draw_arrow(d, x1, y1, x2, y2, color=C_RED, width=4):
    d.line([(x1, y1), (x2, y2)], fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    arrow_len = 16
    arrow_angle = math.pi / 6
    x3 = x2 - arrow_len * math.cos(angle - arrow_angle)
    y3 = y2 - arrow_len * math.sin(angle - arrow_angle)
    x4 = x2 - arrow_len * math.cos(angle + arrow_angle)
    y4 = y2 - arrow_len * math.sin(angle + arrow_angle)
    d.polygon([(x2, y2), (int(x3), int(y3)), (int(x4), int(y4))], fill=color)

def draw_card(d, bbox, title="", header_bg=None, border_color=C_BORDER, fill=C_CARD_BG, radius=12):
    x1, y1, x2, y2 = bbox
    d.rounded_rectangle(bbox, radius=radius, fill=fill, outline=border_color, width=2)
    if header_bg:
        # header box
        d.rounded_rectangle([x1, y1, x2, y1 + 42], radius=radius, fill=header_bg)
        d.rectangle([x1, y1 + 25, x2, y1 + 42], fill=header_bg)
        d.text((x1 + 18, y1 + 10), title, font=f_bold(18), fill=C_WHITE)

# -------------------------------------------------------------
# 1. SCHEMA HYBRID GRAPHRAG
# -------------------------------------------------------------
def gen_schema_hybrid_graphrag():
    w, h = 1600, 920
    img = Image.new("RGB", (w, h), C_LIGHT_BG)
    d = ImageDraw.Draw(img)
    draw_header(d, w, "AutoCAB: Dual-Engine Hybrid Architecture", "Kết Hợp LLM Semantic Interface & Neo4j Deterministic Graph Guardrail")
    
    # Col 1: Input Layer
    draw_card(d, (40, 120, 320, 870), "1. INPUT LAYER", header_bg=C_NAVY)
    inputs = [
        ("MOP Word / PDF", "Tài liệu quy trình bảo dưỡng từ kỹ sư", C_BLUE),
        ("Natural Language", "Câu hỏi tra cứu tác động bằng tiếng Việt", C_PURPLE),
        ("CLI / Bash Script", "Kịch bản lệnh can thiệp hạ tầng", C_DARK),
        ("NetBox Webhook", "Sự kiện DCIM vMotion / Interface state", C_GREEN),
        ("Pre-flight Telemetry", "Số liệu suy hao quang & CRC realtime", C_AMBER)
    ]
    y_cur = 185
    for title, desc, col in inputs:
        d.rounded_rectangle([60, y_cur, 300, y_cur + 115], radius=8, fill=C_WHITE, outline=col, width=2)
        d.rectangle([60, y_cur, 68, y_cur + 115], fill=col)
        d.text((80, y_cur + 15), title, font=f_bold(16), fill=col)
        # wrap text
        d.text((80, y_cur + 45), desc[:30], font=f_reg(13), fill=C_DARK)
        if len(desc) > 30:
            d.text((80, y_cur + 68), desc[30:], font=f_reg(13), fill=C_DARK)
        y_cur += 135

    # Arrow 1 -> 2
    draw_arrow(d, 325, 480, 395, 480, color=C_RED, width=5)

    # Col 2: LLM Interface
    draw_card(d, (400, 120, 750, 480), "2. LLM SEMANTIC PARSER", header_bg=C_BLUE)
    llm_steps = [
        "• Unicode & Special Character Sanitization",
        "• Intent Classification: [REBOOT | SHUTDOWN | UPGRADE]",
        "• Entity Extraction: Device ID, Interfaces, LUNs",
        "• Abstract Command AST Normalization"
    ]
    y_l = 185
    for st in llm_steps:
        d.text((425, y_l), st, font=f_bold(15), fill=C_DARK)
        y_l += 35
    d.rounded_rectangle([425, 335, 725, 455], radius=8, fill=(238, 242, 255), outline=C_BLUE, width=1)
    d.text((440, 350), "AI Role: Semantic Understanding Only", font=f_bold(15), fill=C_BLUE)
    d.text((440, 380), "Phân tích ngữ nghĩa lệnh, tuyệt đối KHÔNG", font=f_reg(14), fill=C_DARK)
    d.text((440, 405), "được tự suy diễn bán kính tác động.", font=f_reg(14), fill=C_DARK)

    # Col 2 Bottom: GraphRAG Synthesis
    draw_card(d, (400, 510, 750, 870), "4. GRAPHRAG SYNTHESIS", header_bg=C_PURPLE)
    gr_steps = [
        "• Query Subgraph Expansion (Depth 1-3)",
        "• Extract Deterministic Triples: (Node)-[REL]->(Dest)",
        "• Evidence Injection into Grounded Context",
        "• Strict Zero-Hallucination Audit Citation"
    ]
    y_g = 575
    for st in gr_steps:
        d.text((425, y_g), st, font=f_bold(15), fill=C_DARK)
        y_g += 35
    d.rounded_rectangle([425, 725, 725, 845], radius=8, fill=(245, 243, 255), outline=C_PURPLE, width=1)
    d.text((440, 740), "Evidence-Based Output:", font=f_bold(15), fill=C_PURPLE)
    d.text((440, 770), "Câu trả lời luôn đi kèm dẫn chứng topology", font=f_reg(14), fill=C_DARK)
    d.text((440, 795), "chính xác 100% từ cơ sở dữ liệu đồ thị.", font=f_reg(14), fill=C_DARK)

    # Flow arrows
    draw_arrow(d, 575, 485, 575, 505, color=C_PURPLE, width=4)
    draw_arrow(d, 755, 300, 825, 300, color=C_RED, width=5)
    draw_arrow(d, 825, 680, 755, 680, color=C_PURPLE, width=5)

    # Col 3: Neo4j Deterministic Graph Guardrail
    draw_card(d, (830, 120, 1200, 870), "3. NEO4J DETERMINISTIC GRAPH", header_bg=C_RED)
    d.rounded_rectangle([855, 180, 1175, 330], radius=8, fill=(255, 241, 242), outline=C_RED, width=2)
    d.text((875, 200), "DETERMINISTIC GUARDRAIL", font=f_bold(17), fill=C_RED)
    d.text((875, 235), "• Bidirectional Multi-Layer Graph (BFS)", font=f_bold(15), fill=C_DARK)
    d.text((875, 265), "• 100% Toán học Tất định (0% Hallucination)", font=f_bold(15), fill=C_DARK)
    d.text((875, 295), "• Độ trễ thẩm định cực thấp (< 0.5s)", font=f_bold(15), fill=C_DARK)

    g_modules = [
        ("Blast Radius Analyzer", "Lan truyền tác động Physical -> Network -> VM -> Service", C_NAVY),
        ("Storage Multipath Engine", "Kiểm tra dự phòng FC SAN Fabric A / B & dm-multipath", C_BLUE),
        ("Quorum Collision Detector", "Bảo vệ đa số cụm 3-node OVN/Galera +15m stagger", C_AMBER),
        ("N-1 Contingency Engine", "Mô phỏng đứt cáp, tính tải ngầm tránh nghẽn luồng", C_PURPLE)
    ]
    y_gm = 355
    for tit, desc, col in g_modules:
        d.rounded_rectangle([855, y_gm, 1175, y_gm + 105], radius=8, fill=C_WHITE, outline=col, width=2)
        d.rectangle([855, y_gm, 863, y_gm + 105], fill=col)
        d.text((875, y_gm + 12), tit, font=f_bold(16), fill=col)
        d.text((875, y_gm + 40), desc[:36], font=f_reg(13), fill=C_DARK)
        if len(desc) > 36:
            d.text((875, y_gm + 63), desc[36:], font=f_reg(13), fill=C_DARK)
        y_gm += 120

    # Arrow 3 -> 4
    draw_arrow(d, 1205, 480, 1275, 480, color=C_GREEN, width=5)

    # Col 4: Safe Execution & Gatekeeper
    draw_card(d, (1280, 120, 1560, 870), "5. SAFETY GATEKEEPER", header_bg=C_GREEN)
    d.rounded_rectangle([1305, 180, 1535, 340], radius=8, fill=(236, 253, 245), outline=C_GREEN, width=2)
    d.text((1325, 200), "GATE VERIFICATION", font=f_bold(16), fill=C_GREEN)
    d.text((1325, 235), "1. Quorum OK: 2/3 Nodes", font=f_bold(14), fill=C_DARK)
    d.text((1325, 265), "2. Multipath OK: Fabric B UP", font=f_bold(14), fill=C_DARK)
    d.text((1325, 295), "3. Optical DOM: Rx > -12 dBm", font=f_bold(14), fill=C_DARK)

    d.rounded_rectangle([1305, 360, 1535, 530], radius=8, fill=C_WHITE, outline=C_AMBER, width=2)
    d.text((1325, 380), "ACTION CONTROLLER", font=f_bold(16), fill=C_AMBER)
    d.text((1325, 415), "[PASS] Cho phép thực hiện MOP", font=f_bold(14), fill=C_GREEN)
    d.text((1325, 445), "[STAGGER] Lùi lịch +15 phút", font=f_bold(14), fill=C_AMBER)
    d.text((1325, 475), "[BLOCK] Ngăn chặn nguy cơ", font=f_bold(14), fill=C_RED)

    d.rounded_rectangle([1305, 550, 1535, 845], radius=8, fill=C_NAVY)
    d.text((1325, 575), "AUDIT & EXPLAIN", font=f_bold(16), fill=C_WHITE)
    d.text((1325, 615), "• Báo cáo thẩm định tự động", font=f_reg(14), fill=(200, 215, 235))
    d.text((1325, 645), "• Giải trình GraphRAG", font=f_reg(14), fill=(200, 215, 235))
    d.text((1325, 675), "• Sẵn sàng Rollback 1:1", font=f_reg(14), fill=(200, 215, 235))
    d.text((1325, 705), "• Đồng bộ trạng thái NetBox", font=f_reg(14), fill=(200, 215, 235))
    d.text((1325, 770), "CHÍNH XÁC 100%", font=f_bold(18), fill=C_RED)

    out = os.path.join(OUT_DIR, "schema_hybrid_graphrag.png")
    img.save(out, "PNG")
    print("Saved:", out)

# -------------------------------------------------------------
# 2. SCHEMA 5-LAYER LINTER
# -------------------------------------------------------------
def gen_schema_5layer_linter():
    w, h = 1600, 850
    img = Image.new("RGB", (w, h), C_LIGHT_BG)
    d = ImageDraw.Draw(img)
    draw_header(d, w, "AutoCAB: 5-Layer Deep MOP Linter Pipeline", "Quy Trình Kiểm Tra 5 Lớp Chuyên Sâu Ngăn Ngừa Lỗi Cú Pháp & Lỗi Logic Tác Động")

    layers = [
        ("LAYER 1", "Unicode & Lexical", C_BLUE, [
            "Lọc ký tự ẩn Zero-Width",
            "Chuẩn hóa Curly Quotes \"”",
            "Loại bỏ ký tự lạ từ Word/PDF",
            "Bảo vệ CLI Shell injection"
        ]),
        ("LAYER 2", "Syntax & AST Grammar", C_PURPLE, [
            "Parse cây ngữ pháp lệnh (AST)",
            "Hỗ trợ Bash, Cisco IOS-XR,",
            "Huawei VRP, OpenStack CLI",
            "Bắt lỗi cú pháp gõ nhầm"
        ]),
        ("LAYER 3", "Destructive Guardrail", C_RED, [
            "Phát hiện mẫu lệnh hủy diệt",
            "Chặn: rm -rf, mkfs, format",
            "Chặn: shutdown cổng Uplink",
            "Chặn: drop table, delete DB"
        ]),
        ("LAYER 4", "Multipath Pre-Check", C_AMBER, [
            "Truy vấn đồ thị sống (Graph)",
            "Xác nhận Fabric B đang Active",
            "Xác nhận Uplink thứ 2 UP",
            "Ngăn chặn đơn điểm cô lập"
        ]),
        ("LAYER 5", "Bijective Rollback", C_GREEN, [
            "Khớp nối song ánh 1:1",
            "Mỗi lệnh đổi phải có lệnh đảo",
            "Lệnh đảo được kiểm tra hợp lệ",
            "Từ chối MOP 'vé một chiều'"
        ])
    ]

    card_w = 275
    gap = 25
    x_start = 55
    y_top = 135
    card_h = 560

    for i, (l_tag, l_name, col, bullets) in enumerate(layers):
        x = x_start + i * (card_w + gap)
        # Card
        draw_card(d, (x, y_top, x + card_w, y_top + card_h), l_tag, header_bg=col)
        
        # Subtitle
        d.rectangle([x, y_top + 42, x + card_w, y_top + 95], fill=(240, 244, 250))
        d.text((x + 15, y_top + 55), l_name, font=f_bold(17), fill=C_NAVY)

        # Bullets
        y_b = y_top + 120
        for b in bullets:
            d.text((x + 15, y_b), "• " + b[:24], font=f_reg(14), fill=C_DARK)
            if len(b) > 24:
                d.text((x + 25, y_b + 20), b[24:], font=f_reg(14), fill=C_DARK)
                y_b += 42
            else:
                y_b += 35

        # Badge at bottom
        d.rounded_rectangle([x + 15, y_top + card_h - 75, x + card_w - 15, y_top + card_h - 20], radius=8, fill=col)
        d.text((x + 25, y_top + card_h - 60), f"CHECK {i+1}: 100% OK", font=f_bold(14), fill=C_WHITE)

        # Arrow to next
        if i < len(layers) - 1:
            draw_arrow(d, x + card_w + 3, y_top + card_h // 2, x + card_w + gap - 3, y_top + card_h // 2, color=C_RED, width=4)

    # Bottom summary bar
    d.rounded_rectangle([55, 725, 1545, 815], radius=10, fill=C_NAVY)
    d.text((80, 745), "KẾT QUẢ:", font=f_bold(18), fill=C_RED)
    d.text((195, 745), "MOP sau khi đi qua 5 tầng linter loại bỏ 100% lỗi cú pháp và hành vi nguy hiểm trước khi vào phòng CAB.", font=f_reg(16), fill=C_WHITE)

    out = os.path.join(OUT_DIR, "schema_5layer_linter.png")
    img.save(out, "PNG")
    print("Saved:", out)

# -------------------------------------------------------------
# 3. SCHEMA STORAGE MULTIPATH
# -------------------------------------------------------------
def gen_schema_storage_multipath():
    w, h = 1600, 950
    img = Image.new("RGB", (w, h), C_LIGHT_BG)
    d = ImageDraw.Draw(img)
    draw_header(d, w, "SAN Storage Dual-Fabric Multipath & Graph Blast Radius", "Mô Hình Lan Truyền Bán Kính Tác Động Qua Hệ Thống Lưu Trữ Kép (Fabric A vs Fabric B)")

    # Left: Architecture diagram
    draw_card(d, (40, 115, 960, 915), "KIẾN TRÚC LƯU TRỮ SAN & DUAL FABRIC MULTIPATH", header_bg=C_NAVY)

    # Top: Compute Hypervisors
    d.rounded_rectangle([80, 180, 920, 290], radius=10, fill=C_WHITE, outline=C_BLUE, width=2)
    d.rectangle([80, 180, 920, 215], fill=C_BLUE)
    d.text((100, 190), "COMPUTE HYPERVISOR CLUSTER (OpenStack / KVM / ESXi)", font=f_bold(16), fill=C_WHITE)
    d.text((100, 230), "Workloads: vIMS Telephony Core, EPC 4G/5G, Realtime Billing Databases", font=f_bold(15), fill=C_DARK)
    d.text((100, 258), "Linux dm-multipath Active: /dev/mapper/mpatha (round-robin / failover)", font=f_reg(14), fill=C_BLUE)

    # Middle Left: Fabric A
    d.rounded_rectangle([80, 360, 460, 560], radius=10, fill=C_WHITE, outline=C_GREEN, width=2)
    d.rectangle([80, 360, 460, 400], fill=C_GREEN)
    d.text((100, 372), "SAN FABRIC A (Primary)", font=f_bold(16), fill=C_WHITE)
    d.text((100, 420), "• Switch: SAN-SW-HANOI-01", font=f_bold(15), fill=C_DARK)
    d.text((100, 455), "• Port: fc1/1 -> HBA 0", font=f_reg(14), fill=C_DARK)
    d.text((100, 485), "• Zoning: Zone_Compute_CtrlA", font=f_reg(14), fill=C_DARK)
    d.rounded_rectangle([100, 515, 440, 545], radius=6, fill=(236, 253, 245))
    d.text((115, 522), "STATUS: ACTIVE PATH (Normal I/O)", font=f_bold(13), fill=C_GREEN)

    # Middle Right: Fabric B
    d.rounded_rectangle([540, 360, 920, 560], radius=10, fill=C_WHITE, outline=C_AMBER, width=2)
    d.rectangle([540, 360, 920, 400], fill=C_AMBER)
    d.text((560, 372), "SAN FABRIC B (Redundant)", font=f_bold(16), fill=C_WHITE)
    d.text((560, 420), "• Switch: SAN-SW-HANOI-02", font=f_bold(15), fill=C_DARK)
    d.text((560, 455), "• Port: fc1/1 -> HBA 1", font=f_reg(14), fill=C_DARK)
    d.text((560, 485), "• Zoning: Zone_Compute_CtrlB", font=f_reg(14), fill=C_DARK)
    d.rounded_rectangle([560, 515, 900, 545], radius=6, fill=(254, 243, 199))
    d.text((575, 522), "STATUS: STANDBY / ALTERNATE PATH", font=f_bold(13), fill=C_AMBER)

    # Connectors Compute -> Fabric A/B
    draw_arrow(d, 270, 290, 270, 355, color=C_GREEN, width=4)
    draw_arrow(d, 730, 290, 730, 355, color=C_AMBER, width=4)

    # Bottom: Enterprise Storage Array
    d.rounded_rectangle([80, 630, 920, 890], radius=10, fill=C_WHITE, outline=C_NAVY, width=2)
    d.rectangle([80, 630, 920, 670], fill=C_NAVY)
    d.text((100, 642), "STORAGE ARRAY: HUAWEI OCEANSTOR DUAL-CONTROLLER", font=f_bold(16), fill=C_WHITE)
    
    d.rounded_rectangle([110, 690, 470, 800], radius=8, fill=(240, 244, 250), outline=C_GREEN, width=1)
    d.text((130, 705), "Controller A (Active)", font=f_bold(15), fill=C_GREEN)
    d.text((130, 735), "Cache Mirroring Sync", font=f_reg(14), fill=C_DARK)
    d.text((130, 765), "LUN Group: Telco_DB_Pool", font=f_bold(14), fill=C_NAVY)

    d.rounded_rectangle([530, 690, 890, 800], radius=8, fill=(240, 244, 250), outline=C_AMBER, width=1)
    d.text((550, 705), "Controller B (Standby/Sync)", font=f_bold(15), fill=C_AMBER)
    d.text((550, 735), "Cache Mirroring Sync", font=f_reg(14), fill=C_DARK)
    d.text((550, 765), "LUN Group: Telco_DB_Pool", font=f_bold(14), fill=C_NAVY)

    d.text((110, 830), "RAID / LUN SHARED STORAGE POOL (Zero-Loss Storage Tier)", font=f_bold(15), fill=C_NAVY)
    d.text((110, 858), "Tất cả VM viễn thông ánh xạ trực tiếp I/O qua LUN đa đường dẫn.", font=f_reg(14), fill=C_MUTED)

    draw_arrow(d, 270, 560, 270, 625, color=C_GREEN, width=4)
    draw_arrow(d, 730, 560, 730, 625, color=C_AMBER, width=4)

    # Right: Scenarios Comparison
    draw_card(d, (990, 115, 1560, 915), "SO SÁNH BÁN KÍNH TÁC ĐỘNG", header_bg=C_RED)

    # Scenario 1: Safe
    d.rounded_rectangle([1020, 180, 1530, 500], radius=10, fill=(236, 253, 245), outline=C_GREEN, width=2)
    d.text((1040, 205), "KỊCH BẢN 1: BẢO DƯỠNG ĐỘC LẬP", font=f_bold(18), fill=C_GREEN)
    d.text((1040, 245), "• Thao tác MOP: Khởi động lại SAN-SW-01", font=f_bold(15), fill=C_DARK)
    d.text((1040, 280), "• Fabric A ngắt kết nối tạm thời", font=f_reg(14), fill=C_DARK)
    d.text((1040, 310), "• Linux dm-multipath lập tức failover sang Fabric B", font=f_reg(14), fill=C_DARK)
    d.text((1040, 340), "• Trễ chuyển mạch: < 50ms (Storage I/O không rớt)", font=f_reg(14), fill=C_DARK)
    d.text((1040, 370), "• Dịch vụ Viettel: 0 GIÂY GIÁN ĐOẠN", font=f_bold(15), fill=C_GREEN)
    
    d.rounded_rectangle([1040, 420, 1510, 475], radius=8, fill=C_GREEN)
    d.text((1065, 438), "AUTOCAB ĐÁNH GIÁ: [SAFE / APPROVE]", font=f_bold(16), fill=C_WHITE)

    # Scenario 2: Danger
    d.rounded_rectangle([1020, 535, 1530, 890], radius=10, fill=(255, 241, 242), outline=C_RED, width=2)
    d.text((1040, 560), "KỊCH BẢN 2: XUNG ĐỘT TRÙNG LỊCH", font=f_bold(18), fill=C_RED)
    d.text((1040, 600), "• CAB 1: Thao tác SAN-SW-01 (Fabric A)", font=f_bold(15), fill=C_DARK)
    d.text((1040, 630), "• CAB 2: Cùng lúc reload SAN-SW-02 (Fabric B)", font=f_bold(15), fill=C_RED)
    d.text((1040, 665), "• MẤT ĐỒNG THỜI CẢ 2 ĐƯỜNG FC PATHS!", font=f_bold(15), fill=C_RED)
    d.text((1040, 695), "• Hậu quả: I/O Hang -> Host Kernel Panic -> Sập Core VM", font=f_reg(14), fill=C_DARK)
    d.text((1040, 725), "• Thảm họa rớt mạng trên diện rộng!", font=f_bold(15), fill=C_RED)

    d.rounded_rectangle([1040, 790, 1510, 855], radius=8, fill=C_RED)
    d.text((1065, 812), "AUTOCAB GRAPH PHÁT HIỆN: [HARD BLOCK]", font=f_bold(16), fill=C_WHITE)

    out = os.path.join(OUT_DIR, "schema_storage_multipath.png")
    img.save(out, "PNG")
    print("Saved:", out)

# -------------------------------------------------------------
# 4. SCHEMA QUORUM CONFLICT
# -------------------------------------------------------------
def gen_schema_quorum_conflict():
    w, h = 1600, 950
    img = Image.new("RGB", (w, h), C_LIGHT_BG)
    d = ImageDraw.Draw(img)
    draw_header(d, w, "Telecom Quorum Conflict Detection & Auto-Staggering", "Bảo Vệ Đa Số Cụm Điều Khiển (OVN/Galera/K8s) & Tự Động Giãn Lịch +15 Phút")

    # Formula card top
    draw_card(d, (40, 115, 1560, 215), fill=C_WHITE, border_color=C_RED)
    d.rectangle([40, 115, 52, 215], fill=C_RED)
    d.text((70, 135), "QUY TẮC QUORUM HẠ TẦNG ĐIỀU KHIỂN VIỄN THÔNG (3-NODE CLUSTER)", font=f_bold(18), fill=C_NAVY)
    d.text((70, 168), "Công thức Quorum: Floor(N / 2) + 1  -->  Với N = 3 Nodes, bắt buộc tối thiểu 2 / 3 Nodes phải hoạt động liên tục.", font=f_bold(16), fill=C_RED)
    d.text((70, 192), "Nếu số node sống < 2, cụm rơi vào Split-Brain hoặc tự Freeze toàn bộ API viễn thông.", font=f_reg(14), fill=C_MUTED)

    # Timeline 1: Disaster
    draw_card(d, (40, 240, 1560, 560), "THỰC TẾ HIỆN NAY: XUNG ĐỘT QUORUM GÂY SẬP CỤM (KHÔNG CÓ AUTOCAB)", header_bg=C_RED)
    
    # 3 Nodes status at 02:00
    d.rounded_rectangle([70, 310, 480, 460], radius=8, fill=C_WHITE, outline=C_BORDER, width=2)
    d.text((90, 325), "02:00 - CAB 1 Reboot Node 1", font=f_bold(16), fill=C_NAVY)
    d.text((90, 360), "• Node 1: REBOOTING (DOWN)", font=f_bold(14), fill=C_AMBER)
    d.text((90, 390), "• Node 2: ALIVE (Active)", font=f_reg(14), fill=C_GREEN)
    d.text((90, 420), "• Node 3: ALIVE (Active)", font=f_reg(14), fill=C_GREEN)
    d.rounded_rectangle([90, 450, 460, 485], radius=6, fill=(236, 253, 245))
    d.text((110, 460), "Quorum: 2/3 Nodes -> OK", font=f_bold(14), fill=C_GREEN)

    draw_arrow(d, 485, 400, 565, 400, color=C_RED, width=4)

    # Collision at 02:05
    d.rounded_rectangle([570, 310, 1000, 460], radius=8, fill=(255, 241, 242), outline=C_RED, width=2)
    d.text((590, 325), "02:05 - CAB 2 Can Thiệp Node 2!", font=f_bold(16), fill=C_RED)
    d.text((590, 360), "• Node 1: Chưa hoàn tất khởi động!", font=f_bold(14), fill=C_RED)
    d.text((590, 390), "• Node 2: Bị ngắt kết nối bảo dưỡng!", font=f_bold(14), fill=C_RED)
    d.text((590, 420), "• Node 3: Chỉ còn duy nhất 1 node!", font=f_bold(14), fill=C_AMBER)
    d.rounded_rectangle([590, 450, 980, 485], radius=6, fill=C_RED)
    d.text((610, 460), "QUORUM = 1/3 -> MẤT QUORUM!", font=f_bold(14), fill=C_WHITE)

    draw_arrow(d, 1005, 400, 1085, 400, color=C_RED, width=4)

    # Result
    d.rounded_rectangle([1090, 310, 1530, 490], radius=8, fill=C_NAVY)
    d.text((1110, 335), "HẬU QUẢ NGHIÊM TRỌNG", font=f_bold(18), fill=C_RED)
    d.text((1110, 375), "• Toàn bộ cụm điều khiển sập (Cluster Split-Brain)", font=f_reg(14), fill=C_WHITE)
    d.text((1110, 405), "• OVN không cấp được IP / OpenStack khóa API", font=f_reg(14), fill=C_WHITE)
    d.text((1110, 435), "• Mất hàng giờ khôi phục thủ công trong đêm", font=f_reg(14), fill=(254, 243, 199))

    # Timeline 2: AutoCAB Solution
    draw_card(d, (40, 580, 1560, 920), "GIẢI PHÁP AUTOCAB: TỰ ĐỘNG PHÁT HIỆN XUNG ĐỘT & GIÃN LỊCH +15 PHÚT", header_bg=C_GREEN)
    
    # Step 1
    d.rounded_rectangle([70, 650, 480, 860], radius=8, fill=C_WHITE, outline=C_BORDER, width=2)
    d.text((90, 665), "02:00 - Thực Hiện CAB 1", font=f_bold(16), fill=C_NAVY)
    d.text((90, 705), "• Node 1 bắt đầu reboot", font=f_reg(14), fill=C_DARK)
    d.text((90, 735), "• Cụm duy trì 2/3 Nodes", font=f_bold(14), fill=C_GREEN)
    d.text((90, 765), "• AutoCAB khóa cụm, cấm can thiệp", font=f_bold(14), fill=C_AMBER)
    d.text((90, 795), "  vào Node 2 & 3 đồng thời.", font=f_reg(14), fill=C_DARK)

    draw_arrow(d, 485, 755, 565, 755, color=C_GREEN, width=4)

    # Step 2: Auto Staggering
    d.rounded_rectangle([570, 650, 1000, 860], radius=8, fill=(236, 253, 245), outline=C_GREEN, width=2)
    d.text((590, 665), "AutoCAB Auto-Staggering Engine", font=f_bold(16), fill=C_GREEN)
    d.text((590, 705), "• Phát hiện CAB 2 tác động cùng cụm!", font=f_bold(14), fill=C_NAVY)
    d.text((590, 735), "• TỰ ĐỘNG CHÈN LÙI LỊCH: +15 PHÚT", font=f_bold(15), fill=C_RED)
    d.text((590, 768), "• Chờ Node 1 khởi động xong", font=f_reg(14), fill=C_DARK)
    d.text((590, 798), "• Chạy Post-check kiểm tra đồng bộ Galera", font=f_reg(14), fill=C_DARK)

    draw_arrow(d, 1005, 755, 1085, 755, color=C_GREEN, width=4)

    # Step 3: Success
    d.rounded_rectangle([1090, 650, 1530, 860], radius=8, fill=C_WHITE, outline=C_GREEN, width=2)
    d.text((1110, 665), "02:20 - CAB 2 Mới Được Kích Hoạt", font=f_bold(16), fill=C_GREEN)
    d.text((1110, 705), "• Node 1 đã 100% HEALTHY", font=f_bold(14), fill=C_GREEN)
    d.text((1110, 735), "• Cho phép bảo dưỡng Node 2", font=f_reg(14), fill=C_DARK)
    d.text((1110, 765), "• Cụm giữ vững 2/3 Quorum an toàn", font=f_bold(14), fill=C_GREEN)
    d.text((1110, 805), "100% DỊCH VỤ VIỄN THÔNG THÔNG SUỐT", font=f_bold(15), fill=C_RED)

    out = os.path.join(OUT_DIR, "schema_quorum_conflict.png")
    img.save(out, "PNG")
    print("Saved:", out)

# -------------------------------------------------------------
# 5. SCHEMA HYPERSCALE GATES
# -------------------------------------------------------------
def gen_schema_hyperscale_gates():
    w, h = 1600, 950
    img = Image.new("RGB", (w, h), C_LIGHT_BG)
    d = ImageDraw.Draw(img)
    draw_header(d, w, "Hyperscale Gates: Real-Time Optical Telemetry & N-1 Contingency", "Học Tập Kinh Nghiệm Meta/Google: Chặn Lỗi Vật Lý Ngầm Trước Khi Điều Chuyển Lưu Lượng")

    # Left Card: Optical Telemetry Gate
    draw_card(d, (40, 115, 780, 915), "1. CỔNG ĐO SUY HAO QUANG THỜI GIAN THỰC (DOM GATE)", header_bg=C_NAVY)
    
    d.rounded_rectangle([70, 180, 750, 310], radius=8, fill=C_WHITE, outline=C_BLUE, width=2)
    d.text((90, 195), "BÀI HỌC THỰC TẾ TỪ HYPERSCALE (GOOGLE/META):", font=f_bold(16), fill=C_RED)
    d.text((90, 230), "• Thiết bị mạng báo UP về logic nhưng cáp quang bị bẩn/suy hao.", font=f_reg(14), fill=C_DARK)
    d.text((90, 258), "• Khi rút tải sang đường dự phòng, lưu lượng hàng trăm Gbps đổ dồn", font=f_reg(14), fill=C_DARK)
    d.text((90, 282), "  vào sợi quang lỗi gây nghẽn và rớt gói hàng loạt (Silent Drop).", font=f_reg(14), fill=C_DARK)

    # DOM Rx Power Meter Visual
    d.rounded_rectangle([70, 335, 750, 600], radius=8, fill=(245, 248, 255), outline=C_BORDER, width=2)
    d.text((90, 355), "QUY CHUẨN THẨM ĐỊNH SỐ LIỆU QUANG SFP/QSFP (DOM):", font=f_bold(16), fill=C_NAVY)

    # Zone 1: Safe
    d.rounded_rectangle([90, 395, 730, 450], radius=6, fill=(236, 253, 245), outline=C_GREEN, width=1)
    d.text((110, 405), "Rx Power: -3 dBm đến -12 dBm  [AN TOÀN / SAFE]", font=f_bold(15), fill=C_GREEN)
    d.text((110, 428), "Mức thu quang tiêu chuẩn, CRC Errors = 0, cho phép chuyển dịch lưu lượng.", font=f_reg(13), fill=C_DARK)

    # Zone 2: Warning
    d.rounded_rectangle([90, 465, 730, 520], radius=6, fill=(254, 243, 199), outline=C_AMBER, width=1)
    d.text((110, 475), "Rx Power: -13 dBm đến -16 dBm  [CẢNH BÁO / MARGINAL]", font=f_bold(15), fill=C_AMBER)
    d.text((110, 498), "Suy hao tiệm cận ngưỡng nhạy cảm, khuyến cáo vệ sinh connector trước.", font=f_reg(13), fill=C_DARK)

    # Zone 3: Critical
    d.rounded_rectangle([90, 535, 730, 590], radius=6, fill=(255, 241, 242), outline=C_RED, width=1)
    d.text((110, 545), "Rx Power < -18 dBm HOẶC CRC > 0  [CHẶN TÁC ĐỘNG / BLOCK]", font=f_bold(15), fill=C_RED)
    d.text((110, 568), "Cáp suy hao nặng hoặc có lỗi bit, AutoCAB lập tức hủy quy trình drain traffic.", font=f_reg(13), fill=C_DARK)

    # Action box
    d.rounded_rectangle([70, 630, 750, 885], radius=8, fill=C_NAVY)
    d.text((90, 655), "KẾT QUẢ TÍCH HỢP TRÊN AUTOCAB:", font=f_bold(17), fill=C_RED)
    d.text((90, 695), "1. Kết nối trực tiếp Telemetry Gate trước khi duyệt MOP.", font=f_reg(15), fill=C_WHITE)
    d.text((90, 730), "2. Tự động đọc chỉ số DOM & bộ đếm CRC trên Switch vật lý.", font=f_reg(15), fill=C_WHITE)
    d.text((90, 765), "3. Chặn đứng 100% rủi ro chuyển tải sang đường cáp lỗi.", font=f_bold(15), fill=C_GREEN)
    d.text((90, 815), "KHÔNG CÒN HIỆN TƯỢNG 'RỚT GÓI VÌ DÂY QUANG HỎNG'", font=f_bold(16), fill=(254, 243, 199))

    # Right Card: N-1 Contingency Analyzer
    draw_card(d, (820, 115, 1560, 915), "2. PHÂN TÍCH TẢI DỰ PHÒNG N-1 (N-1 CONTINGENCY)", header_bg=C_RED)

    d.rounded_rectangle([850, 180, 1530, 310], radius=8, fill=C_WHITE, outline=C_PURPLE, width=2)
    d.text((870, 195), "NGUYÊN LÝ N-1 CONTINGENCY MATRIX:", font=f_bold(16), fill=C_NAVY)
    d.text((870, 230), "• Trong mạng Spine-Leaf, khi ngắt 1 Switch/Link bảo dưỡng,", font=f_reg(14), fill=C_DARK)
    d.text((870, 258), "  toàn bộ băng thông sẽ phân bổ lại trên các đường còn lại qua ECMP.", font=f_reg(14), fill=C_DARK)
    d.text((870, 282), "• Nếu các đường còn lại quá 80% tải, hiện tượng buffer bloat xuất hiện.", font=f_reg(14), fill=C_DARK)

    # Visual Matrix
    d.rounded_rectangle([850, 335, 1530, 600], radius=8, fill=(255, 245, 245), outline=C_BORDER, width=2)
    d.text((870, 355), "MÔ PHỎNG N-1 TRÊN ĐỒ THỊ AUTOCAB:", font=f_bold(16), fill=C_RED)

    d.rounded_rectangle([870, 395, 1510, 450], radius=6, fill=C_WHITE, outline=C_GREEN, width=1)
    d.text((890, 405), "Trạng thái bình thường: 4 x 100Gbps Uplinks, mỗi link chạy 40Gbps (40%)", font=f_bold(14), fill=C_NAVY)
    d.text((890, 428), "Tải tổng 160Gbps phân bổ đều trên toàn mạng hạ tầng.", font=f_reg(13), fill=C_MUTED)

    d.rounded_rectangle([870, 465, 1510, 520], radius=6, fill=C_WHITE, outline=C_AMBER, width=1)
    d.text((890, 475), "Mô phỏng ngắt Spine-01: 3 Uplinks còn lại nhận tải = 160 / 3 = 53.3 Gbps", font=f_bold(14), fill=C_AMBER)
    d.text((890, 498), "Tải mới = 53.3% (< 80% Threshold) --> [N-1 TEST PASSED: AN TOÀN]", font=f_bold(13), fill=C_GREEN)

    d.rounded_rectangle([870, 535, 1510, 590], radius=6, fill=(255, 235, 235), outline=C_RED, width=1)
    d.text((890, 545), "Nếu 1 link khác bị đứt trước đó (N-2): Tải = 160 / 2 = 80 Gbps (80-100%)", font=f_bold(14), fill=C_RED)
    d.text((890, 568), "Nguy cơ tràn hàng đợi (Queue overflow) --> [AUTOCAB CẢNH BÁO / TỪ CHỐI]", font=f_bold(13), fill=C_RED)

    # Action box right
    d.rounded_rectangle([850, 630, 1530, 885], radius=8, fill=C_NAVY)
    d.text((870, 655), "GIÁ TRỊ CỐT LÕI CHO VIETTEL NETWORKS:", font=f_bold(17), fill=C_RED)
    d.text((870, 695), "1. Tính toán tải trước khi thợ máy rút dây thực tế.", font=f_reg(15), fill=C_WHITE)
    d.text((870, 730), "2. Tích hợp DCIM NetBox realtime cập nhật topo.", font=f_reg(15), fill=C_WHITE)
    d.text((870, 765), "3. Chuyển đổi từ 'bảo dưỡng mù' sang 'bảo dưỡng có mô phỏng định lượng'.", font=f_bold(15), fill=C_GREEN)
    d.text((870, 815), "CHUẨN HÓA VẬN HÀNH THEO TIÊU CHUẨN HYPERSCALE TOÀN CẦU", font=f_bold(16), fill=(254, 243, 199))

    out = os.path.join(OUT_DIR, "schema_hyperscale_gates.png")
    img.save(out, "PNG")
    print("Saved:", out)

# -------------------------------------------------------------
# 6. SCHEMA GRAPHRAG PIPELINE
# -------------------------------------------------------------
def gen_schema_graphrag_pipeline():
    w, h = 1600, 950
    img = Image.new("RGB", (w, h), C_LIGHT_BG)
    d = ImageDraw.Draw(img)
    draw_header(d, w, "AutoCAB GraphRAG: Elimination of LLM Hallucinations", "Khắc Phục Hoàn Toàn Ảo Giác AI Bằng Tri Thức Đồ Thị Liên Kết Thực Tế (Deterministic Knowledge Triples)")

    # Left Card: Traditional Vector RAG
    draw_card(d, (40, 115, 780, 915), "TRUYỀN THỐNG: VECTOR RAG THƯỜNG GẶP ẢO GIÁC", header_bg=C_NAVY)
    
    d.rounded_rectangle([70, 180, 750, 480], radius=8, fill=(255, 241, 242), outline=C_RED, width=2)
    d.text((90, 200), "CƠ CHẾ TÌM KIẾM THEO VECTOR ĐỘNG (EMBEDDING):", font=f_bold(16), fill=C_RED)
    d.text((90, 240), "• Văn bản MOP chia thành các đoạn rời rạc (Text Chunks).", font=f_reg(14), fill=C_DARK)
    d.text((90, 275), "• Tìm kiếm bằng cosine similarity (độ tương đồng ngữ nghĩa).", font=f_reg(14), fill=C_DARK)
    d.text((90, 310), "• HOÀN TOÀN MÙ VỀ QUAN HỆ KẾT NỐI HẠ TẦNG (Topology Blind):", font=f_bold(15), fill=C_RED)
    d.text((110, 345), "- Không biết Switch A nối với Port nào của Host B", font=f_reg(14), fill=C_DARK)
    d.text((110, 375), "- Không biết Fabric A và Fabric B có độc lập vật lý hay không", font=f_reg(14), fill=C_DARK)
    d.text((110, 405), "- Không biết Node 1 và Node 2 nằm chung 1 cụm OVN", font=f_reg(14), fill=C_DARK)
    d.text((90, 445), "HẬU QUẢ: AI BỊA ĐẶT DƯ THỪA / BỎ SÓT NGUY CƠ CHẾT NGƯỜI!", font=f_bold(15), fill=C_RED)

    d.rounded_rectangle([70, 510, 750, 885], radius=8, fill=C_WHITE, outline=C_BORDER, width=2)
    d.text((90, 535), "VÍ DỤ ẢO GIÁC ĐIỂN HÌNH CỦA LLM THƯỜNG:", font=f_bold(16), fill=C_NAVY)
    d.text((90, 575), "Kỹ sư hỏi: \"Nếu reboot Spine-01 thì VM Billing có bị mất mạng không?\"", font=f_reg(14), fill=C_BLUE)
    
    d.rounded_rectangle([90, 615, 730, 720], radius=6, fill=(245, 245, 245))
    d.text((105, 630), "LLM thuần túy trả lời (Dựa trên ngữ nghĩa chung chung):", font=f_bold(13), fill=C_DARK)
    d.text((105, 655), "\"Spine-01 là thiết bị quan trọng nên khởi động lại sẽ làm sập VM!\"", font=f_bold(14), fill=C_RED)
    d.text((105, 685), "---> HOÀN TOÀN SAI LỆCH! (Thực tế VM có Leaf dự phòng).", font=f_reg(13), fill=C_RED)

    d.rounded_rectangle([90, 745, 730, 850], radius=6, fill=(255, 235, 235))
    d.text((105, 760), "Hoặc nguy hiểm hơn: LLM bảo \"An toàn\"", font=f_bold(13), fill=C_RED)
    d.text((105, 785), "trong khi cả 2 đường cáp dự phòng thực tế đều đã bị đứt trước đó!", font=f_reg(13), fill=C_DARK)
    d.text((105, 815), "KHÔNG THỂ CHẤP NHẬN ĐƯỢC TRONG MẠNG VIỄN THÔNG VIETTEL.", font=f_bold(14), fill=C_RED)

    # Right Card: AutoCAB GraphRAG
    draw_card(d, (820, 115, 1560, 915), "ĐỘT PHÁ: AUTOCAB GRAPHRAG XÁC THỰC BẰNG ĐỒ THỊ", header_bg=C_GREEN)

    d.rounded_rectangle([850, 180, 1530, 480], radius=8, fill=(236, 253, 245), outline=C_GREEN, width=2)
    d.text((870, 200), "QUY TRÌNH 4 BƯỚC GRAPHRAG TẤT ĐỊNH (ZERO HALLUCINATION):", font=f_bold(16), fill=C_GREEN)
    
    steps = [
        ("1. Subgraph Traversal", "Dùng Cypher duyệt đồ thị bán kính 1-3 bước từ đối tượng can thiệp.", C_NAVY),
        ("2. Evidence Extraction", "Rút trích các liên kết cứng: (Node_A)-[:CONNECTS_TO]->(Node_B).", C_BLUE),
        ("3. Context Injection", "Bơm trực tiếp dữ liệu đồ thị dạng Triple vào ngữ cảnh prompt LLM.", C_PURPLE),
        ("4. Grounded Synthesis", "LLM chỉ được trả lời dựa trên dẫn chứng đồ thị đã được cấp.", C_GREEN)
    ]
    y_st = 240
    for tit, dsc, col in steps:
        d.text((870, y_st), tit, font=f_bold(15), fill=col)
        d.text((1050, y_st), dsc, font=f_reg(14), fill=C_DARK)
        y_st += 35

    d.text((870, 390), "DẪN CHỨNG ĐỒ THỊ CHÍNH XÁC (EVIDENCE TRIPLES):", font=f_bold(15), fill=C_NAVY)
    d.rounded_rectangle([870, 420, 1510, 465], radius=6, fill=C_NAVY)
    d.text((885, 432), "(TOR-01)-[:UPLINK]->(SPINE-01), (HOST-01)-[:DUAL_HOMED]->(TOR-01, TOR-02)", font=f_bold(14), fill=C_WHITE)

    # GraphRAG Answer Box
    d.rounded_rectangle([850, 510, 1530, 885], radius=8, fill=C_WHITE, outline=C_GREEN, width=2)
    d.text((870, 535), "CÂU TRẢ LỜI CỦA AUTOCAB GRAPHRAG (CHÍNH XÁC 100%):", font=f_bold(16), fill=C_GREEN)

    d.rounded_rectangle([870, 575, 1510, 850], radius=8, fill=(240, 253, 244))
    ans_lines = [
        "\"Thẩm định MOP: Thao tác reboot SW-TOR-01 ảnh hưởng đến:",
        "• 02 Compute Hosts: compute-node-01, compute-node-02.",
        "• Đánh giá Dự phòng Multipath: AN TOÀN.",
        "  Cả 2 host đều có cổng thứ 2 nối sang SW-TOR-02 đang ở trạng thái UP.",
        "• Phân tích Tải N-1: SW-TOR-02 sẽ nhận thêm 38Gbps, tổng tải đạt 62% (< 80%).",
        "• Cụm Quorum OVN: KHÔNG BỊ ẢNH HƯỞNG (Các node DB nằm trên TOR khác).",
        "--> KẾT LUẬN: MOP ĐƯỢC PHÊ DUYỆT (Kèm dẫn chứng topo ID: #G-8492).\""
    ]
    y_al = 595
    for l in ans_lines:
        if "KẾT LUẬN" in l:
            d.text((890, y_al), l, font=f_bold(14), fill=C_GREEN)
        elif "AN TOÀN" in l:
            d.text((890, y_al), l, font=f_bold(14), fill=C_GREEN)
        else:
            d.text((890, y_al), l, font=f_reg(14), fill=C_NAVY)
        y_al += 32

    out = os.path.join(OUT_DIR, "schema_graphrag_pipeline.png")
    img.save(out, "PNG")
    print("Saved:", out)

if __name__ == "__main__":
    gen_schema_hybrid_graphrag()
    gen_schema_5layer_linter()
    gen_schema_storage_multipath()
    gen_schema_quorum_conflict()
    gen_schema_hyperscale_gates()
    gen_schema_graphrag_pipeline()
    print("All schemas successfully generated!")
