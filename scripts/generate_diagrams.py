import os
import matplotlib.pyplot as plt
import matplotlib.patches as patches

os.makedirs("docs/images", exist_ok=True)

# Cấu hình chung matplotlib
plt.rcParams['font.sans-serif'] = 'DejaVu Sans'
plt.rcParams['axes.edgecolor'] = '#CBD5E1'
plt.rcParams['axes.linewidth'] = 0.8

# ==============================================================================
# HÌNH 1: SƠ ĐỒ KIẾN TRÚC ADAPTER BOUNDARY & LUỒNG NẠP DỮ LIỆU DCIM
# ==============================================================================
def generate_fig1():
    fig, ax = plt.subplots(figsize=(14, 6.5), dpi=300)
    ax.set_facecolor("#F8FAFC")
    fig.patch.set_facecolor("#FFFFFF")
    
    # 3 Khối kiến trúc chính
    boxes = [
        {
            "x": 0.05, "y": 0.45, "w": 0.22, "h": 0.40,
            "title": "TẦNG DỮ LIỆU NGUỒN",
            "subtitle": "NetBox 3.1.7 / Viettel DCIM",
            "items": ["• Sites & Racks (Physical)", "• Devices & Interfaces", "• VMs & Virtualization", "• IPAM (IP, Prefixes, VLANs)", "• Custom Fields & Owners"],
            "color": "#E2E8F0", "border": "#64748B", "title_color": "#1E293B"
        },
        {
            "x": 0.35, "y": 0.45, "w": 0.26, "h": 0.40,
            "title": "TẦNG ADAPTER CHUYỂN ĐỔI",
            "subtitle": "app/adapters/netbox317.py",
            "items": ["• Normalized Entities Mapper", "• Dependency Graph Extraction", "• Track 'missing_inputs[]'", "• Strict Schema Shielding", "• Zero AI Hallucination"],
            "color": "#EFF6FF", "border": "#3B82F6", "title_color": "#1D4ED8"
        },
        {
            "x": 0.69, "y": 0.45, "w": 0.26, "h": 0.40,
            "title": "TẦNG ĐỒ THỊ CHUẨN HÓA",
            "subtitle": "AutoCAB Canonical Topology",
            "items": ["• Site & Rack Hierarchy", "• Host & Device Nodes", "• VM -RUNS_ON-> Host", "• Service -RUNS_ON-> VM", "• Neo4j Graph Database"],
            "color": "#FEF3C7", "border": "#D97706", "title_color": "#B45309"
        }
    ]
    
    for b in boxes:
        # Shadow effect
        rect_shadow = patches.FancyBboxPatch(
            (b["x"] + 0.005, b["y"] - 0.01), b["w"], b["h"],
            boxstyle="round,pad=0.015,rounding_size=0.02",
            facecolor="#000000", alpha=0.08, zorder=1
        )
        ax.add_patch(rect_shadow)
        
        # Main box
        rect = patches.FancyBboxPatch(
            (b["x"], b["y"]), b["w"], b["h"],
            boxstyle="round,pad=0.015,rounding_size=0.02",
            facecolor=b["color"], edgecolor=b["border"], linewidth=1.5, zorder=2
        )
        ax.add_patch(rect)
        
        # Header banner
        ax.text(b["x"] + b["w"]/2, b["y"] + b["h"] - 0.045, b["title"],
                ha="center", va="center", fontsize=10.5, fontweight="bold", color=b["title_color"], zorder=3)
        ax.text(b["x"] + b["w"]/2, b["y"] + b["h"] - 0.085, b["subtitle"],
                ha="center", va="center", fontsize=8.5, fontstyle="italic", color="#475569", zorder=3)
        
        # Divider line
        ax.plot([b["x"] + 0.015, b["x"] + b["w"] - 0.015], [b["y"] + b["h"] - 0.11, b["y"] + b["h"] - 0.11],
                color=b["border"], linewidth=0.8, zorder=3)
        
        # Bullet items
        for i, item in enumerate(b["items"]):
            ax.text(b["x"] + 0.02, b["y"] + b["h"] - 0.155 - i*0.048, item,
                    ha="left", va="center", fontsize=8.5, color="#334155", zorder=3)

    # Mũi tên luồng dữ liệu giữa các khối
    arrow1 = patches.FancyArrowPatch(
        (0.275, 0.65), (0.345, 0.65),
        arrowstyle="-|>,head_length=8,head_width=5",
        color="#3B82F6", linewidth=2.5, zorder=4
    )
    ax.add_patch(arrow1)
    ax.text(0.31, 0.68, "JSON Export\nREST API", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#1E3A8A")

    arrow2 = patches.FancyArrowPatch(
        (0.615, 0.65), (0.685, 0.65),
        arrowstyle="-|>,head_length=8,head_width=5",
        color="#D97706", linewidth=2.5, zorder=4
    )
    ax.add_patch(arrow2)
    ax.text(0.65, 0.68, "Cypher\nBatch Ingest", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#92400E")

    # Khối bên dưới: Deterministic Impact Engine & Rule 1703
    lower_box = patches.FancyBboxPatch(
        (0.20, 0.08), 0.60, 0.25,
        boxstyle="round,pad=0.015,rounding_size=0.02",
        facecolor="#F0FDF4", edgecolor="#16A34A", linewidth=1.5, zorder=2
    )
    ax.add_patch(lower_box)
    
    ax.text(0.50, 0.27, "BỘ MÁY THẨM ĐỊNH TỰ ĐỘNG TIỀN ĐỊNH (Deterministic Impact Engine)",
            ha="center", va="center", fontsize=11, fontweight="bold", color="#15803D", zorder=3)
    ax.text(0.50, 0.22, "Tuân thủ Quyết định 1703/QĐ-VTNet & Đặc thù Mạng IP Viettel",
            ha="center", va="center", fontsize=9, fontstyle="italic", color="#166534", zorder=3)
    
    engine_details = [
        "1. Khung giờ vàng (Curfew): Xong trước 01h30 (Core) / 03h30 (CNTT)",
        "2. An toàn cô lập: Bắt buộc shutdown uplink trước reboot",
        "3. Blast Radius & Concurrency: Tác động đồng thời < 10% cùng KV",
        "4. Phân cấp thẩm quyền: Ban TGĐ TCT (R1) / Giám đốc TT (R2) / Lãnh đạo Phòng"
    ]
    for i, det in enumerate(engine_details):
        x_pos = 0.23 if i % 2 == 0 else 0.53
        y_pos = 0.165 if i < 2 else 0.12
        ax.text(x_pos, y_pos, det, ha="left", va="center", fontsize=8, color="#14532D", zorder=3)

    # Mũi tên từ Canonical Topology xuống Deterministic Engine
    arrow3 = patches.FancyArrowPatch(
        (0.82, 0.44), (0.75, 0.33),
        connectionstyle="arc3,rad=0.2",
        arrowstyle="-|>,head_length=8,head_width=5",
        color="#16A34A", linewidth=2.2, zorder=4
    )
    ax.add_patch(arrow3)
    ax.text(0.83, 0.38, "Truy vấn Topology\n& Blast Radius", ha="center", va="center", fontsize=7.5, fontweight="bold", color="#15803D")

    # Mũi tên ra kết quả
    arrow4 = patches.FancyArrowPatch(
        (0.20, 0.20), (0.05, 0.20),
        arrowstyle="-|>,head_length=8,head_width=5",
        color="#EE0033", linewidth=2.5, zorder=4
    )
    ax.add_patch(arrow4)
    ax.text(0.125, 0.25, "KẾT QUẢ CAB", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#B91C1C")
    ax.text(0.125, 0.15, "APPROVED / REJECTED\n/ REQUIRES_REVIEW", ha="center", va="center", fontsize=7.5, color="#7F1D1D")

    ax.set_xlim(0, 1)
    ax.set_ylim(0, 0.92)
    ax.axis("off")
    
    plt.title("HÌNH 1: SƠ ĐỒ KIẾN TRÚC TÍCH HỢP DỮ LIỆU DCIM VÀ BỘ MÁY THẨM ĐỊNH AUTOCAB",
              fontsize=12, fontweight="bold", color="#0F172A", pad=15)
    plt.tight_layout()
    plt.savefig("docs/images/fig1_dcim_adapter_architecture.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("Generated: docs/images/fig1_dcim_adapter_architecture.png")


# ==============================================================================
# HÌNH 2: MÔ HÌNH CHUỖI PHỤ THUỘC & ĐÁNH GIÁ VÙNG ẢNH HƯỞNG (BLAST RADIUS)
# ==============================================================================
def generate_fig2():
    fig, ax = plt.subplots(figsize=(14, 7), dpi=300)
    ax.set_facecolor("#F8FAFC")
    fig.patch.set_facecolor("#FFFFFF")

    layers = [
        {"y": 0.80, "name": "TẦNG 1: DỊCH VỤ NGHIỆP VỤ (Business Service)", "color": "#FEE2E2", "border": "#EF4444", "text_color": "#991B1B",
         "nodes": ["mBCCS 2.0 (Bán hàng)", "vOffice (Văn phòng điện tử)", "OCS 3.0 (Tính cước Realtime)", "Payment / VTPay"]},
        {"y": 0.63, "name": "TẦNG 2: THỰC THỂ DỊCH VỤ (Service Instances & Ports)", "color": "#FEF3C7", "border": "#F59E0B", "text_color": "#92400E",
         "nodes": ["mBCCS-Core:8080", "vOffice-Web:443", "OCS-Rating:9090", "VTPay-GW:8443"]},
        {"y": 0.46, "name": "TẦNG 3: MÁY ẢO & CONTAINER (Virtualization / Cloud)", "color": "#E0E7FF", "border": "#6366F1", "text_color": "#3730A3",
         "nodes": ["VM-mBCCS-App-01 (KVM)", "VM-vOffice-Web-02 (VMware)", "VM-OCS-Worker-03 (OpenStack)", "VM-VTPay-Core-01"]},
        {"y": 0.29, "name": "TẦNG 4: THIẾT BỊ VẬT LÝ (Physical Hosts & Network Nodes)", "color": "#DBEAFE", "border": "#3B82F6", "text_color": "#1E40AF",
         "nodes": ["Server-Compute-HN01", "Switch-Leaf-01 (Cisco N9K)", "Router-PE-01 (Juniper MX)", "Switch-Spine-02 (Huawei)"]},
        {"y": 0.12, "name": "TẦNG 5: VỊ TRÍ VẬT LÝ & NGUỒN (Failure Domain / Rack & Site)", "color": "#E2E8F0", "border": "#64748B", "text_color": "#1E293B",
         "nodes": ["Rack A01 (Row 1)", "PDU Dual Power A+B", "Rack B02 (Row 2)", "Site Hòa Lạc (DC1 - KV1)"]}
    ]

    for layer in layers:
        # Layer container
        rect = patches.FancyBboxPatch(
            (0.04, layer["y"]), 0.92, 0.13,
            boxstyle="round,pad=0.01,rounding_size=0.015",
            facecolor=layer["color"], edgecolor=layer["border"], linewidth=1.2, zorder=1
        )
        ax.add_patch(rect)
        ax.text(0.06, layer["y"] + 0.105, layer["name"],
                ha="left", va="center", fontsize=9.5, fontweight="bold", color=layer["text_color"], zorder=2)

        # 4 node boxes per layer
        for i, node in enumerate(layer["nodes"]):
            nx = 0.08 + i * 0.225
            ny = layer["y"] + 0.02
            n_box = patches.FancyBboxPatch(
                (nx, ny), 0.20, 0.065,
                boxstyle="round,pad=0.005,rounding_size=0.01",
                facecolor="#FFFFFF", edgecolor=layer["border"], linewidth=0.8, zorder=3
            )
            ax.add_patch(n_box)
            ax.text(nx + 0.10, ny + 0.0325, node,
                    ha="center", va="center", fontsize=8, fontweight="medium", color="#1E293B", zorder=4)

    # Dependency links (Vertical arrows cascading up)
    for i in range(4):
        for l_idx in range(4):
            y_start = layers[l_idx + 1]["y"] + 0.12
            y_end = layers[l_idx]["y"] + 0.01
            x_pos = 0.18 + i * 0.225
            
            # Subtle dashed dependency arrow
            ax.annotate("", xy=(x_pos, y_end), xytext=(x_pos, y_start),
                        arrowprops=dict(arrowstyle="->", color="#94A3B8", lw=1.0, ls="--"), zorder=5)

    # Highlight Impacted Physical Node (Leaf Switch 01)
    highlight_node = patches.FancyBboxPatch(
        (0.305, 0.31), 0.20, 0.065,
        boxstyle="round,pad=0.005,rounding_size=0.01",
        facecolor="#FEE2E2", edgecolor="#DC2626", linewidth=2.0, zorder=6
    )
    ax.add_patch(highlight_node)
    ax.text(0.405, 0.3425, "TARGET: Switch-Leaf-01", ha="center", va="center", fontsize=8, fontweight="bold", color="#B91C1C", zorder=7)

    # Blast Radius upward warning arrow
    blast_arrow = patches.FancyArrowPatch(
        (0.53, 0.35), (0.53, 0.85),
        arrowstyle="-|>,head_length=10,head_width=6",
        color="#DC2626", linewidth=2.5, linestyle="-", zorder=8
    )
    ax.add_patch(blast_arrow)
    ax.text(0.54, 0.60, "VÙNG ẢNH HƯỞNG (BLAST RADIUS)\nLan truyền phụ thuộc dịch vụ\nKiểm tra Active/Standby dự phòng",
            ha="left", va="center", fontsize=8.5, fontweight="bold", color="#B91C1C",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF2F2", edgecolor="#EF4444", lw=1.0), zorder=9)

    ax.set_xlim(0, 1)
    ax.set_ylim(0.08, 0.98)
    ax.axis("off")

    plt.title("HÌNH 2: MÔ HÌNH CHUỖI PHỤ THUỘC ĐA TẦNG VÀ LAN TRUYỀN VÙNG ẢNH HƯỞNG (BLAST RADIUS)",
              fontsize=12, fontweight="bold", color="#0F172A", pad=15)
    plt.tight_layout()
    plt.savefig("docs/images/fig2_topology_blast_radius.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("Generated: docs/images/fig2_topology_blast_radius.png")


if __name__ == "__main__":
    generate_fig1()
    generate_fig2()
