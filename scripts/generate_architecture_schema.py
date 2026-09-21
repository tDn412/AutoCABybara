import os
import matplotlib.pyplot as plt
import matplotlib.patches as patches

os.makedirs("docs/images", exist_ok=True)

# Khởi tạo canvas tỉ lệ chuẩn 16:10, 300 DPI với kích thước lớn tạo độ nét cao
fig, ax = plt.subplots(figsize=(22, 13.75), dpi=300)
fig.patch.set_facecolor("#F8FAFC")
ax.set_facecolor("#F8FAFC")

# ==============================================================================
# HÀM BỔ TRỢ ĐỒ HỌA CHUYÊN NGHIỆP
# ==============================================================================

def draw_container(ax, x, y, w, h, title, subtitle="", bg_color="#FFFFFF", border_color="#CBD5E1", 
                   title_color="#1E293B", title_x_offset=0.015, title_align="left", subtitle_align="right",
                   subtitle_y_offset=None):
    """Vẽ vùng bao container phân khu kiến trúc với title bar chuẩn không chạm card"""
    box = patches.FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.008,rounding_size=0.014",
        facecolor=bg_color, edgecolor=border_color, linewidth=1.4, zorder=1
    )
    ax.add_patch(box)
    
    # Tiêu đề đặt cách mép trên 0.018 đơn vị, đảm bảo khoảng cách an toàn với card
    title_x = x + title_x_offset if title_align == "left" else x + w - title_x_offset
    ax.text(title_x, y + h - 0.018, title,
            fontsize=10.0, fontweight="bold", color=title_color, zorder=2, ha=title_align, va="center")
    
    if subtitle:
        if subtitle_y_offset is not None:
            # Subtitle đặt bên dưới Title (dành cho container có luồng cắt phía trên phải)
            ax.text(title_x, y + h - subtitle_y_offset, subtitle,
                    fontsize=7.8, fontstyle="italic", color="#64748B", zorder=2, ha=title_align, va="center")
        else:
            sub_x = x + w - 0.015 if subtitle_align == "right" else x + title_x_offset
            ax.text(sub_x, y + h - 0.018, subtitle,
                    fontsize=7.8, fontstyle="italic", color="#64748B", zorder=2, ha=subtitle_align, va="center")

def draw_card(ax, x, y, w, h, title, subtitle="", status="implemented", tech_tag="", icon_bg="#E2E8F0"):
    """Vẽ component card với status badge và tech badge không chồng lấn"""
    if status == "implemented":
        border_c = "#16A34A"
        card_bg = "#FFFFFF"
        title_c = "#0F172A"
        tag_bg = "#DCFCE7"
        tag_c = "#15803D"
        tag_txt = "ĐÃ CÓ CODE"
        ls = "-"
        lw = 1.3
    elif status == "partial":
        border_c = "#D97706"
        card_bg = "#FFFDF5"
        title_c = "#0F172A"
        tag_bg = "#FEF3C7"
        tag_c = "#B45309"
        tag_txt = "MỘT PHẦN"
        ls = "-"
        lw = 1.3
    else:  # planned
        border_c = "#64748B"
        card_bg = "#F8FAFC"
        title_c = "#334155"
        tag_bg = "#F1F5F9"
        tag_c = "#475569"
        tag_txt = "KẾ HOẠCH"
        ls = "--"
        lw = 1.2

    # Drop shadow nhẹ tạo chiều sâu như Figma / Whimsical
    shadow = patches.FancyBboxPatch(
        (x + 0.002, y - 0.003), w, h,
        boxstyle="round,pad=0.004,rounding_size=0.007",
        facecolor="#000000", alpha=0.04, zorder=2
    )
    ax.add_patch(shadow)

    # Thân card
    card = patches.FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.004,rounding_size=0.007",
        facecolor=card_bg, edgecolor=border_c, linewidth=lw, linestyle=ls, zorder=3
    )
    ax.add_patch(card)

    # Tech badge ở góc trên bên trái
    if tech_tag:
        badge_w = 0.038
        badge = patches.FancyBboxPatch(
            (x + 0.006, y + h - 0.015), badge_w, 0.010,
            boxstyle="round,pad=0.001,rounding_size=0.003",
            facecolor=icon_bg, edgecolor="none", zorder=4
        )
        ax.add_patch(badge)
        ax.text(x + 0.006 + badge_w/2, y + h - 0.010, tech_tag,
                fontsize=5.5, fontweight="bold", color="#1E293B", ha="center", va="center", zorder=5)

    # Status tag badge ở góc trên bên phải
    tag_w = 0.044
    stag = patches.FancyBboxPatch(
        (x + w - tag_w - 0.006, y + h - 0.015), tag_w, 0.010,
        boxstyle="round,pad=0.001,rounding_size=0.003",
        facecolor=tag_bg, edgecolor=border_c, linewidth=0.5, zorder=4
    )
    ax.add_patch(stag)
    ax.text(x + w - 0.006 - tag_w/2, y + h - 0.010, tag_txt,
            fontsize=5.0, fontweight="bold", color=tag_c, ha="center", va="center", zorder=5)

    # Tiêu đề & Subtitle canh đều với khoảng cách thoáng đãng
    if subtitle:
        ax.text(x + w/2, y + h * 0.48, title,
                fontsize=7.6, fontweight="bold", color=title_c, ha="center", va="center", zorder=5)
        ax.text(x + w/2, y + h * 0.22, subtitle,
                fontsize=6.3, color="#64748B", ha="center", va="center", zorder=5)
    else:
        ax.text(x + w/2, y + h * 0.40, title,
                fontsize=7.8, fontweight="bold", color=title_c, ha="center", va="center", zorder=5)

def draw_badge_step(ax, x, y, num_str, label="", label_pos="top", color="#2563EB"):
    """Vẽ huy hiệu số thứ tự luồng (1), (2)... kèm nhãn chuyên nghiệp"""
    circle = patches.Circle((x, y), 0.009, facecolor=color, edgecolor="#FFFFFF", linewidth=1.2, zorder=8)
    ax.add_patch(circle)
    ax.text(x, y, num_str, fontsize=6.5, fontweight="bold", color="#FFFFFF", ha="center", va="center", zorder=9)
    if label:
        offset_y = 0.013 if label_pos == "top" else -0.013
        ax.text(x, y + offset_y, label, fontsize=6.4, fontweight="bold", color=color, ha="center", va="center", zorder=9)


# ==============================================================================
# TIÊU ĐỀ TOÀN TRANG (SUPER TITLE)
# ==============================================================================
plt.suptitle("HỆ THỐNG AUTOCAB — SƠ ĐỒ KIẾN TRÚC TOÀN TRÌNH & TIẾN ĐỘ TRIỂN KHAI",
             fontsize=14.5, fontweight="bold", color="#0F172A", y=0.985)
ax.text(0.50, 0.963,
        "Phân mảng Mạng IP (TT VHKTTC) · Tích hợp Topology DCIM / NetBox 3.1.7 · Thẩm định Deterministic theo QĐ 1703/QĐ-VTNet",
        fontsize=8.5, fontstyle="italic", color="#475569", ha="center", va="center")


# ==============================================================================
# HÀNG 1: INTAKE & TOPOLOGY PIPELINES (y = 0.585 đến 0.940, h = 0.355)
# ==============================================================================

# ----------------- 1. CR INTAKE & INGESTION PIPELINE (CỘT TRÁI) -----------------
draw_container(ax, 0.018, 0.585, 0.472, 0.355,
               "1. CR INTAKE & INGESTION PIPELINE (TIẾP NHẬN & BÓC TÁCH HỒ SƠ)",
               "app/intake/ · app/mop/ · app/parsers/",
               "#EFF6FF", "#93C5FD", "#1D4ED8")

# Hàng 1 inside: 3 Nguồn nạp (Producers)
draw_card(ax, 0.030, 0.825, 0.125, 0.068, "CR Local Folder", "MOP .xlsx / GUIDE .docx", "implemented", "FOLDER", "#BAE6FD")
draw_card(ax, 0.175, 0.825, 0.125, 0.068, "VIPA Package", "Script .xlsx + Package .zip", "partial", "VIPA", "#FEF08A")
draw_card(ax, 0.320, 0.825, 0.125, 0.068, "CR Portal API", "Webhook / Event Polling", "planned", "PORTAL", "#CBD5E1")

# Bus tiếp nhận hồ sơ đầu vào (Submitting Bus)
ax.plot([0.092, 0.092], [0.825, 0.785], color="#2563EB", lw=1.2)
ax.plot([0.237, 0.237], [0.825, 0.785], color="#2563EB", lw=1.2, linestyle="--")
ax.plot([0.382, 0.382], [0.825, 0.785], color="#64748B", lw=1.2, linestyle=":")
ax.plot([0.092, 0.382], [0.785, 0.785], color="#2563EB", lw=1.2)
# Mũi tên từ Bus vào FastAPI Service
ax.annotate("", xy=(0.092, 0.774), xytext=(0.092, 0.785), arrowprops=dict(arrowstyle="->", lw=1.4, color="#2563EB"))
draw_badge_step(ax, 0.145, 0.785, "1", "submit CR", "top")

# Hàng 2 inside: FastAPI Service & File Inventory & Quarantine
draw_card(ax, 0.030, 0.705, 0.125, 0.068, "FastAPI Service", "CR Package API (/process)", "implemented", "FASTAPI", "#A7F3D0")
draw_card(ax, 0.175, 0.705, 0.125, 0.068, "File Inventory", "SHA-256 / Phân loại file", "implemented", "SHA256", "#E0E7FF")
draw_card(ax, 0.320, 0.705, 0.125, 0.068, "Quarantine / Alert", "Unsupported / Corrupted", "implemented", "ALERT", "#FECDD3")

# FastAPI -> File Inventory (bước 2)
ax.annotate("", xy=(0.173, 0.739), xytext=(0.157, 0.739), arrowprops=dict(arrowstyle="->", lw=1.3, color="#2563EB"))
draw_badge_step(ax, 0.165, 0.739, "2", "", "top")

# File Inventory -> Quarantine (lỗi/corrupt)
ax.annotate("", xy=(0.318, 0.739), xytext=(0.302, 0.739), arrowprops=dict(arrowstyle="->", lw=1.3, color="#DC2626", ls="--"))

# Hàng 3 inside: Engine bóc tách (Parsers)
draw_card(ax, 0.030, 0.595, 0.132, 0.068, "MOP & GUIDE Parser", "Openpyxl / python-docx", "implemented", "PARSER", "#C7D2FE")
draw_card(ax, 0.175, 0.595, 0.138, 0.068, "BO IP Extractor", "DeepSeek-V4.1-Flash (Modal)", "partial", "LLM", "#FDE68A")
draw_card(ax, 0.326, 0.595, 0.132, 0.068, "Auxiliary Parsers", "KPI / Form Test / Checklist", "partial", "AUX", "#E2E8F0")

# File Inventory -> Parsers (bước 3)
ax.annotate("", xy=(0.096, 0.665), xytext=(0.200, 0.703),
            arrowprops=dict(arrowstyle="->", lw=1.3, color="#2563EB", connectionstyle="arc3,rad=0.1"))
ax.annotate("", xy=(0.244, 0.665), xytext=(0.244, 0.703), arrowprops=dict(arrowstyle="->", lw=1.3, color="#2563EB"))
draw_badge_step(ax, 0.150, 0.678, "3", "extract MOP", "top")


# ----------------- 2. TOPOLOGY & MASTER GRAPH PIPELINE (CỘT PHẢI) -----------------
draw_container(ax, 0.510, 0.585, 0.472, 0.355,
               "2. TOPOLOGY & MASTER GRAPH PIPELINE (HẠ TẦNG DCIM / NETBOX)",
               "app/adapters/ · app/graph/",
               "#F0FDF4", "#86EFAC", "#15803D")

# Nguồn dữ liệu topology (Trái)
draw_card(ax, 0.525, 0.825, 0.125, 0.068, "NetBox 3.1.7 Export", "REST API / Dumps", "implemented", "NETBOX", "#BBF7D0")
draw_card(ax, 0.525, 0.710, 0.125, 0.068, "Live IP Topology", "BGP / VLAN / Routing", "planned", "SNMP", "#CBD5E1")
draw_card(ax, 0.525, 0.595, 0.125, 0.068, "Seed Topology", "Mock Labs & Fixtures", "implemented", "SEED", "#DDD6FE")

# Tầng Adapters (Giữa)
draw_card(ax, 0.675, 0.780, 0.130, 0.082, "NetBox Adapter", "Site / Rack / Host / VM", "implemented", "ADAPTER", "#A7F3D0")
draw_card(ax, 0.675, 0.620, 0.130, 0.082, "Network Adapter V2", "12 Node Contracts", "partial", "GRAPH V2", "#FED7AA")

# Master Graph Core (Phải)
draw_card(ax, 0.832, 0.620, 0.136, 0.242, "Neo4j Master Graph", "Spatial & Topology Core\nNodes · Paths · Redundancy\nActive / Standby Pairs", "implemented", "NEO4J", "#6EE7B7")

# Mũi tên Topology
ax.annotate("", xy=(0.672, 0.821), xytext=(0.652, 0.859), arrowprops=dict(arrowstyle="->", lw=1.3, color="#16A34A"))
ax.annotate("", xy=(0.672, 0.661), xytext=(0.652, 0.629), arrowprops=dict(arrowstyle="->", lw=1.3, color="#16A34A"))
draw_badge_step(ax, 0.662, 0.741, "4", "adapt", "top", "#16A34A")

ax.annotate("", xy=(0.828, 0.770), xytext=(0.807, 0.821), arrowprops=dict(arrowstyle="->", lw=1.3, color="#16A34A"))
ax.annotate("", xy=(0.828, 0.690), xytext=(0.807, 0.661), arrowprops=dict(arrowstyle="->", lw=1.3, color="#16A34A"))
draw_badge_step(ax, 0.818, 0.741, "5", "index", "bottom", "#16A34A")


# ==============================================================================
# HÀNG 2: CHUẨN HÓA & PHÂN TÍCH RỦI RO CAB (y = 0.265 đến 0.555, h = 0.290)
# ==============================================================================

# ----------------- 3. NORMALIZATION & ENTITY RESOLUTION (CỘT TRÁI) -----------------
# Tiêu đề ngắn gọn bắt đầu từ x + 0.160, subtitle bên phải kết thúc trước mép container -> Không va chạm!
draw_container(ax, 0.018, 0.265, 0.472, 0.290,
               "3. CHUẨN HÓA & ĐỐI SOÁT THỰC THỂ",
               "app/rules/bo_ip_models.py",
               "#FFF7ED", "#FDBA74", "#C2410C", title_x_offset=0.160, title_align="left")

draw_card(ax, 0.030, 0.385, 0.130, 0.105, "BOIPNormalizedCR", "Pydantic Unified Model\nSteps · Rollback · Curfew", "partial", "SCHEMA", "#FED7AA")
draw_card(ax, 0.030, 0.278, 0.130, 0.082, "Durable Storage", "MinIO / PostgreSQL\n(Package storage bền vững)", "planned", "STORE", "#CBD5E1")

draw_card(ax, 0.180, 0.325, 0.135, 0.145, "Entity Resolution", "Map Hostname / IP / Port\nsang Neo4j Graph IDs", "planned", "RESOLVER", "#CBD5E1")

draw_card(ax, 0.335, 0.325, 0.135, 0.145, "Review Exception Queue", "REQUIRES_REVIEW\nKỹ sư đối soát trường hợp lệch", "partial", "REVIEW", "#FED7AA")

# Luồng Parser (Hàng 1) -> BOIPNormalizedCR (Hàng 2) - THẲNG ĐỨNG HOÀN TOÀN KHÔNG CHẠM CHỮ
ax.annotate("", xy=(0.095, 0.492), xytext=(0.095, 0.593), arrowprops=dict(arrowstyle="->", lw=1.5, color="#EA580C"))
draw_badge_step(ax, 0.095, 0.545, "6", "feed CR", "left", "#EA580C")

# Luồng trong Normalization
ax.annotate("", xy=(0.178, 0.415), xytext=(0.162, 0.438), arrowprops=dict(arrowstyle="->", lw=1.3, color="#EA580C"))
ax.annotate("", xy=(0.333, 0.400), xytext=(0.317, 0.400), arrowprops=dict(arrowstyle="->", lw=1.3, color="#EA580C"))


# ----------------- 4. CAB ANALYSIS & EVALUATION PIPELINE (CỘT PHẢI) -----------------
# Tiêu đề và Subtitle đều đặt bên trái (stacked) để khoảng trống x = 0.75 đến 0.98 hoàn toàn sạch chữ
draw_container(ax, 0.510, 0.265, 0.472, 0.290,
               "4. CAB ANALYSIS PIPELINE (QUY ĐỊNH 1703 & IMPACT ENGINE)",
               "Quy định 1703/QĐ-VTNet · Temporal Conflict · Blast Radius",
               "#FAF5FF", "#C4B5FD", "#7E22CE",
               title_x_offset=0.015, title_align="left", subtitle_y_offset=0.030)

# Hàng 1 inside Container 4: Đặt y=0.385, h=0.105 -> top = 0.490 (Cực kỳ an toàn dưới title & subtitle ở 0.525!)
draw_card(ax, 0.525, 0.385, 0.135, 0.105, "Deterministic Engine", "Quy định 1703 / VTNet\nCurfew · Isolation · Blackout", "implemented", "RULE 1703", "#DDD6FE")
draw_card(ax, 0.675, 0.385, 0.135, 0.105, "Graph Impact Engine", "Blast Radius · Chuỗi dịch vụ\nActive/Standby Redundancy", "implemented", "IMPACT", "#C4B5FD")
draw_card(ax, 0.825, 0.385, 0.140, 0.105, "Conflict & Concurrency", "Temporal Conflict Check\nGiới hạn < 10% AGG/CT", "implemented", "CONFLICT", "#E9D5FF")

# Hàng 2 inside Container 4: Báo cáo CAB hợp nhất
draw_card(ax, 0.580, 0.278, 0.330, 0.078, "Unified CAB Evaluation Report", "Biên bản họp CAB chuẩn VTNet · Phân cấp duyệt (< 10s)", "planned", "REPORT", "#CBD5E1")

# Luồng từ Neo4j Master Graph xuống Container 4 (bước 7) - Rơi thẳng đứng ở x = 0.860 trong khoảng trống sạch chữ!
ax.annotate("", xy=(0.860, 0.492), xytext=(0.860, 0.618),
            arrowprops=dict(arrowstyle="->", lw=1.5, color="#16A34A"))
# Nhánh rẽ sang Graph Impact Engine
ax.annotate("", xy=(0.780, 0.492), xytext=(0.860, 0.540),
            arrowprops=dict(arrowstyle="->", lw=1.2, color="#16A34A", linestyle=":"))
draw_badge_step(ax, 0.860, 0.555, "7", "query topology", "right", "#16A34A")

# Luồng TỪ TRÁI SANG PHẢI: Entity Resolution -> Deterministic Engine (bước 8)
ax.annotate("", xy=(0.522, 0.438), xytext=(0.472, 0.400), arrowprops=dict(arrowstyle="->", lw=1.6, color="#7E22CE"))
draw_badge_step(ax, 0.497, 0.420, "8", "evaluate", "top", "#7E22CE")

# Connectors nội bộ Analysis
ax.annotate("", xy=(0.672, 0.438), xytext=(0.662, 0.438), arrowprops=dict(arrowstyle="->", lw=1.3, color="#7E22CE"))
ax.annotate("", xy=(0.822, 0.438), xytext=(0.812, 0.438), arrowprops=dict(arrowstyle="->", lw=1.3, color="#7E22CE"))

# Từ Engine xuống Unified Report (bước 9)
ax.annotate("", xy=(0.742, 0.358), xytext=(0.742, 0.383), arrowprops=dict(arrowstyle="->", lw=1.3, color="#7E22CE"))
draw_badge_step(ax, 0.742, 0.370, "9", "report", "right", "#7E22CE")


# ==============================================================================
# HÀNG 3: SERVING, OBSERVABILITY & REGISTRY (y = 0.045 đến 0.245, h = 0.200)
# ==============================================================================

# ----------------- 5. SERVING & APPROVAL PIPELINE (DƯỚI TRÁI) -----------------
draw_container(ax, 0.018, 0.045, 0.320, 0.200,
               "5. SERVING & APPROVAL PIPELINE",
               "app/api/ · Gateways",
               "#FFF1F2", "#FDA4AF", "#BE123C")

# Top của cards: y=0.122, h=0.070 -> top=0.192 (An toàn tuyệt đối dưới title ở 0.227!)
draw_card(ax, 0.030, 0.122, 0.090, 0.070, "Kỹ sư / Reviewer", "GNOC CM / Portal", "implemented", "USER", "#FEE2E2")
draw_card(ax, 0.135, 0.122, 0.090, 0.070, "API Gateway", "Nginx / Auth / SSL", "implemented", "NGINX", "#BBF7D0")
draw_card(ax, 0.240, 0.122, 0.086, 0.070, "Serving Engine", "FastAPI Serving API", "implemented", "SERVE", "#FECDD3")

draw_card(ax, 0.030, 0.055, 0.296, 0.052, "Approval Matrix", "Cấp 1: Ban TGĐ TCT (R1) · Cấp 2: Giám đốc TT (R2) · Cấp 3: Lãnh đạo Phòng", "planned", "ROUTING", "#CBD5E1")

ax.annotate("", xy=(0.133, 0.157), xytext=(0.122, 0.157), arrowprops=dict(arrowstyle="->", lw=1.2, color="#BE123C"))
ax.annotate("", xy=(0.238, 0.157), xytext=(0.227, 0.157), arrowprops=dict(arrowstyle="->", lw=1.2, color="#BE123C"))
draw_badge_step(ax, 0.128, 0.157, "10", "request", "bottom", "#BE123C")


# ----------------- 6. OBSERVABILITY & AUDIT (DƯỚI GIỮA) -----------------
# Tiêu đề bên trái, không để subtitle bên phải để luồng (11) rơi thẳng đứng vào Neo4j Audit History
draw_container(ax, 0.352, 0.045, 0.312, 0.200,
               "6. OBSERVABILITY & AUDIT",
               "",
               "#F8FAFC", "#CBD5E1", "#475569")

# Top của cards: y=0.122, h=0.070 -> top=0.192 (An toàn tuyệt đối dưới title ở 0.227!)
draw_card(ax, 0.364, 0.122, 0.138, 0.070, "OpenTelemetry Logs", "Request ID / Tracing", "implemented", "OTEL", "#F1F5F9")
draw_card(ax, 0.514, 0.122, 0.138, 0.070, "Neo4j Audit History", "Lịch sử tác động & bằng chứng", "implemented", "AUDIT", "#6EE7B7")
draw_card(ax, 0.364, 0.055, 0.288, 0.052, "Executive Dashboard", "Dashboard đồ thị phân tích / Bằng chứng thẩm định", "implemented", "UI", "#E2E8F0")

# Luồng Report -> Audit rơi thẳng đứng từ góc trái dưới của Report xuống Audit History
ax.annotate("", xy=(0.583, 0.194), xytext=(0.583, 0.276),
            arrowprops=dict(arrowstyle="->", lw=1.4, color="#475569"))
draw_badge_step(ax, 0.583, 0.235, "11", "audit trail", "left", "#475569")


# ----------------- 7. RULE REGISTRY & DEV HARNESS (DƯỚI PHẢI) -----------------
draw_container(ax, 0.678, 0.045, 0.304, 0.200,
               "7. RULE REGISTRY & TEST HARNESS",
               "Knowledge & Golden Corpus",
               "#FEFCE8", "#FDE047", "#854D0E")

# Top của cards: y=0.122, h=0.070 -> top=0.192 (An toàn tuyệt đối dưới title ở 0.227!)
draw_card(ax, 0.690, 0.122, 0.136, 0.070, "Rule Registry", "cab_rules_1703.json\ncab_rules_bo_ip.json", "implemented", "RULES", "#FEF08A")
draw_card(ax, 0.836, 0.122, 0.136, 0.070, "Golden Corpus 9 CR", "Benchmark Dataset\nManual & VIPA", "implemented", "CORPUS", "#FED7AA")
draw_card(ax, 0.690, 0.055, 0.282, 0.052, "Pytest Harness (43+ Tests)", "Kiểm thử hồi quy · Zero AI Hallucination", "implemented", "PYTEST", "#BBF7D0")


# ==============================================================================
# THANH CHÚ THÍCH (LEGEND BAR Ở CHÂN TRANG)
# ==============================================================================
legend_box = patches.FancyBboxPatch(
    (0.018, 0.008), 0.964, 0.026,
    boxstyle="round,pad=0.003,rounding_size=0.006",
    facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=1.0, zorder=10
)
ax.add_patch(legend_box)

ax.text(0.028, 0.021, "TRẠNG THÁI KIẾN TRÚC & TIẾN ĐỘ THỰC HIỆN (THEO BÁO CÁO 21/09/2026):",
        fontsize=8.0, fontweight="bold", color="#1E293B", va="center", zorder=11)

legend_items = [
    ("#16A34A", "#DCFCE7", "-", "XANH LÁ: Đã có code thực thi (43+ Tests Passed)"),
    ("#D97706", "#FEF3C7", "-", "VÀNG CAM: Đã có module một phần / Chưa tích hợp nối luồng"),
    ("#64748B", "#F1F5F9", "--", "NÉT ĐỨT: Kế hoạch cần bổ sung / Hợp đồng kết nối nguồn")
]

for i, (bc, fc, ls, txt) in enumerate(legend_items):
    lx = 0.40 + i * 0.20
    rect = patches.FancyBboxPatch(
        (lx, 0.013), 0.016, 0.016,
        boxstyle="round,pad=0.002,rounding_size=0.003",
        facecolor=fc, edgecolor=bc, linewidth=1.2, linestyle=ls, zorder=11
    )
    ax.add_patch(rect)
    ax.text(lx + 0.022, 0.021, txt, fontsize=7.2, color="#334155", va="center", zorder=11)

ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")

plt.tight_layout()
out_file = "docs/images/autocab_architecture_schema_2026.png"
plt.savefig(out_file, dpi=300, bbox_inches="tight")
plt.close()
print(f"Successfully generated clean 2-column architecture schema at: {out_file}")
