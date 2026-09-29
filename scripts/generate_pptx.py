import os
import collections
import collections.abc
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

# Initialize 16:9 widescreen presentation
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

# Color Palette Viettel Networks
COLOR_RED = RGBColor(238, 0, 51)          # #EE0033 Viettel Red
COLOR_NAVY = RGBColor(11, 25, 44)        # #0B192C Viettel Tech Navy
COLOR_DARK_GRAY = RGBColor(35, 40, 50)   # Text dark gray
COLOR_LIGHT_BG = RGBColor(246, 248, 251) # Light background
COLOR_WHITE = RGBColor(255, 255, 255)
COLOR_MUTED = RGBColor(115, 128, 145)
COLOR_GREEN = RGBColor(16, 185, 129)     # Emerald
COLOR_AMBER = RGBColor(245, 158, 11)     # Warning Amber
COLOR_BLUE = RGBColor(37, 99, 235)       # Tech Blue
COLOR_CARD_BORDER = RGBColor(220, 226, 235)

IMAGE_DIR = "/workspace/app/static/images"
LOGO_PATH = os.path.join(IMAGE_DIR, "viettel_logo.png")
LOGO_WHITE_PATH = os.path.join(IMAGE_DIR, "viettel_logo_white.png")

blank_layout = prs.slide_layouts[6]

def add_header_footer(slide, title_text, category_tag="VIETTEL NETWORKS · BÁO CÁO NGHIÊN CỨU CÔNG NGHỆ 2026", slide_num=1):
    # Top Category Tag
    tx_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.38), Inches(8), Inches(0.35))
    tf = tx_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = category_tag.upper()
    p.font.size = Pt(10)
    p.font.bold = True
    p.font.color.rgb = COLOR_RED

    # Viettel Logo image top right
    if os.path.exists(LOGO_PATH):
        slide.shapes.add_picture(LOGO_PATH, Inches(10.6), Inches(0.28), width=Inches(1.95))
    else:
        tx_logo = slide.shapes.add_textbox(Inches(10.5), Inches(0.35), Inches(2), Inches(0.4))
        p_logo = tx_logo.text_frame.paragraphs[0]
        p_logo.alignment = PP_ALIGN.RIGHT
        p_logo.text = "viettel networks"
        p_logo.font.size = Pt(13)
        p_logo.font.bold = True
        p_logo.font.color.rgb = COLOR_RED

    # Slide Title
    tx_title = slide.shapes.add_textbox(Inches(0.8), Inches(0.72), Inches(11.7), Inches(0.55))
    p_t = tx_title.text_frame.paragraphs[0]
    p_t.text = title_text
    p_t.font.size = Pt(21)
    p_t.font.bold = True
    p_t.font.color.rgb = COLOR_NAVY

    # Header Separator Line
    shape_line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.35), Inches(11.733), Inches(0.025)
    )
    shape_line.fill.solid()
    shape_line.fill.fore_color.rgb = COLOR_RED
    shape_line.line.color.rgb = COLOR_RED

    # Footer
    tx_foot = slide.shapes.add_textbox(Inches(0.8), Inches(7.05), Inches(5), Inches(0.3))
    p_foot = tx_foot.text_frame.paragraphs[0]
    p_foot.text = "AutoCAB — Hệ Thống Thẩm Định MOP & Tác Động Hạ Tầng"
    p_foot.font.size = Pt(9)
    p_foot.font.color.rgb = COLOR_MUTED

    tx_sec = slide.shapes.add_textbox(Inches(5.0), Inches(7.05), Inches(3.33), Inches(0.3))
    p_sec = tx_sec.text_frame.paragraphs[0]
    p_sec.alignment = PP_ALIGN.CENTER
    p_sec.text = "Báo cáo nghiên cứu kỹ thuật & đề xuất giải pháp"
    p_sec.font.size = Pt(9)
    p_sec.font.color.rgb = COLOR_MUTED

    tx_page = slide.shapes.add_textbox(Inches(10.5), Inches(7.05), Inches(2.0), Inches(0.3))
    p_page = tx_page.text_frame.paragraphs[0]
    p_page.alignment = PP_ALIGN.RIGHT
    p_page.text = f"Trang {slide_num}/12"
    p_page.font.size = Pt(9)
    p_page.font.bold = True
    p_page.font.color.rgb = COLOR_NAVY

def create_card(slide, left, top, width, height, border_color=COLOR_CARD_BORDER, bg_color=COLOR_WHITE):
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    card.fill.solid()
    card.fill.fore_color.rgb = bg_color
    card.line.color.rgb = border_color
    card.line.width = Pt(1.5)
    return card

# -------------------------------------------------------------
# SLIDE 1: TITLE COVER
# -------------------------------------------------------------
s1 = prs.slides.add_slide(blank_layout)
# Right geometric accent
rect = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.3), Inches(0), Inches(4.033), Inches(7.5))
rect.fill.solid()
rect.fill.fore_color.rgb = COLOR_NAVY
rect.line.fill.background()

line_red = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.24), Inches(0), Inches(0.06), Inches(7.5))
line_red.fill.solid()
line_red.fill.fore_color.rgb = COLOR_RED
line_red.line.fill.background()

# Viettel white logo on right
if os.path.exists(LOGO_WHITE_PATH):
    s1.shapes.add_picture(LOGO_WHITE_PATH, Inches(9.7), Inches(0.8), width=Inches(3.2))

# Title text box
tb = s1.shapes.add_textbox(Inches(0.8), Inches(1.3), Inches(8.1), Inches(4.5))
tf = tb.text_frame
tf.word_wrap = True

p_org = tf.paragraphs[0]
p_org.text = "TỔNG CÔNG TY MẠNG LƯỚI VIETTEL (VIETTEL NETWORKS)"
p_org.font.size = Pt(13)
p_org.font.bold = True
p_org.font.color.rgb = COLOR_RED
p_org.space_after = Pt(12)

p_title = tf.add_paragraph()
p_title.text = "AUTOCAB: HỆ THỐNG THẨM ĐỊNH MOP & ĐÁNH GIÁ TÁC ĐỘNG HẠ TẦNG"
p_title.font.size = Pt(27)
p_title.font.bold = True
p_title.font.color.rgb = COLOR_NAVY
p_title.space_after = Pt(12)

p_sub = tf.add_paragraph()
p_sub.text = "Tiếp Cận Tính Toán Xác Định (Deterministic Graph BFS) & Chuẩn Kỹ Thuật Hyperscale Kết Hợp GraphRAG Triệt Tiêu Ảo Giác"
p_sub.font.size = Pt(14)
p_sub.font.color.rgb = COLOR_DARK_GRAY
p_sub.space_after = Pt(28)

p_author = tf.add_paragraph()
p_author.text = "Báo cáo nghiên cứu chuyên sâu & Đề xuất giải pháp kỹ thuật · Tháng 09/2026"
p_author.font.size = Pt(12)
p_author.font.italic = True
p_author.font.color.rgb = COLOR_MUTED

# Right side bullets inside Navy block
tb_right = s1.shapes.add_textbox(Inches(9.6), Inches(2.2), Inches(3.4), Inches(4.8))
tf_r = tb_right.text_frame
tf_r.word_wrap = True
p_rh = tf_r.paragraphs[0]
p_rh.text = "TRỌNG TÂM NGHIÊN CỨU"
p_rh.font.size = Pt(13)
p_rh.font.bold = True
p_rh.font.color.rgb = RGBColor(255, 215, 0)
p_rh.space_after = Pt(14)

bullets = [
    "5 Tầng Linter bảo vệ cú pháp MOP (En-dash, SQL, rollback đối soát)",
    "Đồ thị Neo4j BFS lan truyền dự phòng SAN Storage & dm-multipath",
    "Phát hiện điểm mù Quorum xung đột & Tự động giãn lịch an toàn +15p",
    "Chuẩn Hyperscale: N-1 Contingency & Chốt chặn đo quang DOM Rx",
    "GraphRAG: Dẫn chứng đồ thị thực tế, triệt tiêu 100% ảo giác AI",
    "58/58 Tests tự động đạt 100% trong 0.41 giây"
]
for b in bullets:
    p = tf_r.add_paragraph()
    p.text = "✔  " + b
    p.font.size = Pt(10.5)
    p.font.color.rgb = RGBColor(230, 240, 255)
    p.space_after = Pt(10)

# -------------------------------------------------------------
# SLIDE 2: THỰC TRẠNG & NGHỊCH LÝ
# -------------------------------------------------------------
s2 = prs.slides.add_slide(blank_layout)
add_header_footer(s2, "THỰC TRẠNG: NGHỊCH LÝ TRONG CÔNG TÁC PHÊ DUYỆT THAY ĐỔI (CAB)", slide_num=2)

cols = [
    ("ÁP LỰC QUY MÔ", "500 - 1.000 CR / Tháng", [
        "Hàng tuần BO/CAB phải duyệt khối lượng khổng lồ CR cho các ca trực đêm.",
        "Mỗi CR đính kèm tài liệu MOP Word/PDF dài từ 10 - 30 trang và file Excel checklist.",
        "Thời gian đọc lướt thủ công chỉ 2-3 phút/CR → Bất khả thi để soi kỹ từng dòng lệnh."
    ], COLOR_CARD_BORDER),
    ("NGHỊCH LÝ QUY TRÌNH", "Càng Nhiều Thủ Tục, Rủi Ro Càng Lớn", [
        "Quy trình duyệt qua nhiều phòng ban, nhiều tầng chữ ký nhưng mang tính hình thức.",
        "Người duyệt chỉ kiểm tra tính đầy đủ của chữ ký, không có công cụ kiểm tra logic kỹ thuật.",
        "Không ai nhớ nổi topology 50.000 thiết bị kết nối đa tầng trong đầu."
    ], COLOR_RED),
    ("HẬU QUẢ VẬN HÀNH", "80% Sự Cố Từ Thao Tác Bảo Dưỡng", [
        "Sự cố không xuất phát từ phần cứng tự hỏng mà do can thiệp có chủ đích trong ca đêm.",
        "Lệnh gõ sai cú pháp, copy/paste lỗi dấu gạch ngang En-dash gây lỗi hệ thống.",
        "Các CR độc lập cùng thi công một giờ làm sập Quorum cụm thanh toán/billing."
    ], COLOR_NAVY)
]

for i, (tag, title, items, bcolor) in enumerate(cols):
    left = Inches(0.8 + i * 4.0)
    create_card(s2, left, Inches(1.65), Inches(3.733), Inches(5.0), border_color=bcolor)
    tb_c = s2.shapes.add_textbox(left + Inches(0.2), Inches(1.85), Inches(3.333), Inches(4.6))
    tf_c = tb_c.text_frame
    tf_c.word_wrap = True
    p0 = tf_c.paragraphs[0]
    p0.text = tag
    p0.font.size = Pt(11)
    p0.font.bold = True
    p0.font.color.rgb = COLOR_RED
    p0.space_after = Pt(6)

    p1 = tf_c.add_paragraph()
    p1.text = title
    p1.font.size = Pt(15)
    p1.font.bold = True
    p1.font.color.rgb = COLOR_NAVY
    p1.space_after = Pt(14)

    for item in items:
        p = tf_c.add_paragraph()
        p.text = "• " + item
        p.font.size = Pt(12)
        p.font.color.rgb = COLOR_DARK_GRAY
        p.space_after = Pt(10)

# -------------------------------------------------------------
# SLIDE 3: HAI ĐIỂM MÙ CHÍ MẠNG
# -------------------------------------------------------------
s3 = prs.slides.add_slide(blank_layout)
add_header_footer(s3, "MỔ XẺ 2 ĐIỂM MÙ LỚN NHẤT TRONG BẢO DƯỠNG MẠNG LƯỚI", slide_num=3)

# Left Column: Blindspot 1
create_card(s3, Inches(0.8), Inches(1.65), Inches(5.7), Inches(5.0), border_color=COLOR_RED)
tb_l = s3.shapes.add_textbox(Inches(1.0), Inches(1.85), Inches(5.3), Inches(4.6))
tf_l = tb_l.text_frame
tf_l.word_wrap = True
p = tf_l.paragraphs[0]
p.text = "ĐIỂM MÙ 1: LỖI CÚ PHÁP & THAO TÁC TRONG MOP"
p.font.size = Pt(14)
p.font.bold = True
p.font.color.rgb = COLOR_RED
p.space_after = Pt(12)

points_l = [
    ("Lỗi Typography Microsoft Word:", "Dấu '--all' bị Word tự đổi thành En-dash '–all' hoặc ngoặc kép cong '“...”'. Ra Terminal Linux lập tức báo cú pháp sai hoặc chạy sai tham số."),
    ("Placeholder bị bỏ quên:", "Kỹ sư copy MOP mẫu nhưng để sót '<IP_SAN>', '<PORT_ID>' chưa thay giá trị thực tế."),
    ("Lệnh hủy hoại nguy hiểm:", "Lệnh dọn dẹp vô tình chứa 'rm -rf /' hoặc 'iptables -F' ngắt kết nối SSH."),
    ("Quên bước tiền kiểm sống còn:", "Thay SFP tủ đĩa mà quên kiểm tra 'multipath -ll'. Nếu Fabric kia đang đứt ngầm sẵn, rút cáp là mất luôn đường lưu trữ, sập server!"),
    ("Phương án hoàn trả bất đối xứng:", "Lệnh thực thi tắt port 1/12 nhưng lệnh ứng cứu rollback lại gõ bật port 2/15.")
]
for title, desc in points_l:
    p = tf_l.add_paragraph()
    p.text = "• " + title + " " + desc
    p.font.size = Pt(11)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(8)

# Right Column: Blindspot 2
create_card(s3, Inches(6.8), Inches(1.65), Inches(5.7), Inches(5.0), border_color=COLOR_NAVY)
tb_r = s3.shapes.add_textbox(Inches(7.0), Inches(1.85), Inches(5.3), Inches(4.6))
tf_r = tb_r.text_frame
tf_r.word_wrap = True
p = tf_r.paragraphs[0]
p.text = "ĐIỂM MÙ 2: VA CHẠM QUORUM ĐỒNG THỜI (CONCURRENT OUTAGE)"
p.font.size = Pt(14)
p.font.bold = True
p.font.color.rgb = COLOR_NAVY
p.space_after = Pt(12)

points_r = [
    ("CR-01 (Phòng SRE):", "Bảo dưỡng Server compute-17 (01:00 - 01:30). Mất 1 replica Payment, còn 2 replica -> Đánh giá đơn lẻ: AN TOÀN -> DUYỆT."),
    ("CR-02 (Phòng Hạ Tầng):", "Nâng cấp Server compute-22 (01:15 - 01:45). Mất 1 replica Payment, còn 2 replica -> Đánh giá đơn lẻ: AN TOÀN -> DUYỆT."),
    ("HIỂM HỌA KHUNG GIỜ GIAO NHAU (01:15 - 01:30):", "Cả 2 server cùng reboot đồng thời. Cụm thanh toán Payment mất 2/3 replica -> VỠ QUORUM!"),
    ("HẬU QUẢ NGHIÊM TRỌNG:", "Toàn bộ cụm dịch vụ thanh toán/billing sập hoàn toàn (Outage), giao dịch khách hàng gián đoạn."),
    ("Căn nguyên:", "Con người không thể nhớ nổi mối quan hệ phụ thuộc chéo giữa hàng chục nghìn máy chủ và dịch vụ phân tán.")
]
for title, desc in points_r:
    p = tf_r.add_paragraph()
    p.text = "• " + title + " " + desc
    p.font.size = Pt(11)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(8)

# -------------------------------------------------------------
# SLIDE 4: BÀI HỌC TỪ CÁC HYPERSCALE
# -------------------------------------------------------------
s4 = prs.slides.add_slide(blank_layout)
add_header_footer(s4, "BÀI HỌC TỪ HYPERSCALE: GOOGLE, AWS, META & AZURE", slide_num=4)

hypers = [
    ("GOOGLE SRE", "Safe Change Management (SCM)", [
        "Hơn 70% sự cố xuất phát từ các đợt thay đổi.",
        "Xây dựng Service Dependency Graph tự động.",
        "Hermetic Boundaries: Cấm 2 thay đổi cùng diễn ra trên tài nguyên chia sẻ chung."
    ], COLOR_RED),
    ("AMAZON AWS", "Cellular Blast Radius Containment", [
        "Chia nhỏ hạ tầng thành các Cell độc lập.",
        "Một CR chỉ được chạm vào 1 Cell tại một thời điểm.",
        "Automated Reasoning (SMT Solvers): Chứng minh bằng toán học cấu hình không gây sập mạng."
    ], COLOR_NAVY),
    ("META (FACEBOOK)", "FCR & Digital Twin Emulation", [
        "Static Analyzer kiểm tra tính toàn vẹn câu lệnh.",
        "Chạy thử lệnh trên bản sao số (Digital Twin) topology mạng.",
        "Nếu đường quang còn lại bị quá tải > 85% traffic -> Tự động từ chối CR."
    ], COLOR_NAVY),
    ("MICROSOFT AZURE", "Safe Deployment & Batfish", [
        "Batfish kiểm định mặt phẳng chuyển tiếp (Forwarding Plane) trước khi nạp lệnh.",
        "Health Gates: Kiểm tra công suất quang và lỗi CRC trước khi ngắt cáp.",
        "Tự động Rollback nếu telemetry đường truyền suy thoái."
    ], COLOR_RED)
]

for i, (org, title, items, bcolor) in enumerate(hypers):
    left = Inches(0.8 + i * 2.95)
    create_card(s4, left, Inches(1.65), Inches(2.85), Inches(5.0), border_color=bcolor)
    tb = s4.shapes.add_textbox(left + Inches(0.15), Inches(1.85), Inches(2.55), Inches(4.6))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = org
    p0.font.size = Pt(11)
    p0.font.bold = True
    p0.font.color.rgb = COLOR_RED
    p0.space_after = Pt(4)

    p1 = tf.add_paragraph()
    p1.text = title
    p1.font.size = Pt(13)
    p1.font.bold = True
    p1.font.color.rgb = COLOR_NAVY
    p1.space_after = Pt(10)

    for item in items:
        p = tf.add_paragraph()
        p.text = "• " + item
        p.font.size = Pt(10.5)
        p.font.color.rgb = COLOR_DARK_GRAY
        p.space_after = Pt(8)

# -------------------------------------------------------------
# SLIDE 5: TRỤ CỘT 1 - DEEP LINTER 5 TẦNG (WITH SCHEMA)
# -------------------------------------------------------------
s5 = prs.slides.add_slide(blank_layout)
add_header_footer(s5, "TRỤ CỘT 1: BẢO VỆ CÚ PHÁP VỚI HỆ THỐNG LINTER 5 TẦNG", slide_num=5)

img_linter = os.path.join(IMAGE_DIR, "schema_5layer_linter.png")
if os.path.exists(img_linter):
    s5.shapes.add_picture(img_linter, Inches(0.8), Inches(1.55), width=Inches(11.733), height=Inches(3.85))

# Bottom highlights row (3 cards)
c1 = create_card(s5, Inches(0.8), Inches(5.55), Inches(3.733), Inches(1.35), border_color=COLOR_BLUE)
tb1 = s5.shapes.add_textbox(Inches(0.95), Inches(5.62), Inches(3.45), Inches(1.2))
tf1 = tb1.text_frame
tf1.word_wrap = True
p = tf1.paragraphs[0]
p.text = "1. CHỐNG LỖI TYPOGRAPHY & SHELL"
p.font.size = Pt(11)
p.font.bold = True
p.font.color.rgb = COLOR_BLUE
p1 = tf1.add_paragraph()
p1.text = "Lọc sạch dấu En-dash (–), ngoặc cong (“”), khoảng trắng tàng hình. Bảo vệ tuyệt đối shell CLI."
p1.font.size = Pt(9.5)
p1.font.color.rgb = COLOR_DARK_GRAY

c2 = create_card(s5, Inches(4.8), Inches(5.55), Inches(3.733), Inches(1.35), border_color=COLOR_RED)
tb2 = s5.shapes.add_textbox(Inches(4.95), Inches(5.62), Inches(3.45), Inches(1.2))
tf2 = tb2.text_frame
tf2.word_wrap = True
p = tf2.paragraphs[0]
p.text = "2. CHẶN LỆNH PHÁ HỦY & THIẾU TIỀN KIỂM"
p.font.size = Pt(11)
p.font.bold = True
p.font.color.rgb = COLOR_RED
p2 = tf2.add_paragraph()
p2.text = "Chặn rm -rf /, format đĩa thô, shutdown uplink. Ép buộc tiền kiểm tra multipath -ll khi thay SFP."
p2.font.size = Pt(9.5)
p2.font.color.rgb = COLOR_DARK_GRAY

c3 = create_card(s5, Inches(8.8), Inches(5.55), Inches(3.733), Inches(1.35), border_color=COLOR_GREEN)
tb3 = s5.shapes.add_textbox(Inches(8.95), Inches(5.62), Inches(3.45), Inches(1.2))
tf3 = tb3.text_frame
tf3.word_wrap = True
p = tf3.paragraphs[0]
p.text = "3. ĐỐI SOÁT ROLLBACK SONG ÁNH 1:1"
p.font.size = Pt(11)
p.font.bold = True
p.font.color.rgb = COLOR_GREEN
p3 = tf3.add_paragraph()
p3.text = "Mọi lệnh thay đổi bắt buộc phải có lệnh đảo chính xác tương ứng. Từ chối MOP 'vé một chiều'."
p3.font.size = Pt(9.5)
p3.font.color.rgb = COLOR_DARK_GRAY

# -------------------------------------------------------------
# SLIDE 6: KIẾN TRÚC TỔNG THỂ AUTOCAB (WITH MASTER PIPELINE SCHEMA)
# -------------------------------------------------------------
s6 = prs.slides.add_slide(blank_layout)
add_header_footer(s6, "KIẾN TRÚC TỔNG THỂ AUTOCAB: SƠ ĐỒ QUY TRÌNH XỬ LÝ TOÀN DIỆN (5 GIAI ĐOẠN)", slide_num=6)

img_master = os.path.join(IMAGE_DIR, "schema_autocab_master_pipeline.png")
if os.path.exists(img_master):
    s6.shapes.add_picture(img_master, Inches(0.8), Inches(1.55), width=Inches(11.733), height=Inches(5.35))
else:
    img_hybrid = os.path.join(IMAGE_DIR, "schema_hybrid_graphrag.png")
    if os.path.exists(img_hybrid):
        s6.shapes.add_picture(img_hybrid, Inches(0.8), Inches(1.55), width=Inches(7.8), height=Inches(5.35))


# -------------------------------------------------------------
# SLIDE 7: TRỤ CỘT 2 - STORAGE MULTIPATH (WITH SCHEMA)
# -------------------------------------------------------------
s7 = prs.slides.add_slide(blank_layout)
add_header_footer(s7, "TRỤ CỘT 2: LAN TRUYỀN DỰ PHÒNG SAN STORAGE & DM-MULTIPATH", slide_num=7)

img_storage = os.path.join(IMAGE_DIR, "schema_storage_multipath.png")
if os.path.exists(img_storage):
    s7.shapes.add_picture(img_storage, Inches(0.8), Inches(1.55), width=Inches(7.8), height=Inches(5.35))

# Right column details
create_card(s7, Inches(8.8), Inches(1.55), Inches(3.733), Inches(2.6), border_color=COLOR_GREEN)
tb_s1 = s7.shapes.add_textbox(Inches(8.95), Inches(1.68), Inches(3.45), Inches(2.35))
tf_s1 = tb_s1.text_frame
tf_s1.word_wrap = True
p = tf_s1.paragraphs[0]
p.text = "KỊCH BẢN 1: BẢO DƯỠNG ĐƠN LẺ"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_GREEN
p.space_after = Pt(6)

s_lines1 = [
    "• Thao tác trên Switch Fabric A.",
    "• Linux dm-multipath tự động chuyển luồng I/O sang Fabric B.",
    "• Trạng thái: DEGRADED (An toàn).",
    "• 0 Giây Gián Đoạn Dịch Vụ.",
    "• AutoCAB: Tự động phê duyệt [PASS]."
]
for l in s_lines1:
    p = tf_s1.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

create_card(s7, Inches(8.8), Inches(4.3), Inches(3.733), Inches(2.6), border_color=COLOR_RED)
tb_s2 = s7.shapes.add_textbox(Inches(8.95), Inches(4.42), Inches(3.45), Inches(2.35))
tf_s2 = tb_s2.text_frame
tf_s2.word_wrap = True
p = tf_s2.paragraphs[0]
p.text = "KỊCH BẢN 2: XUNG ĐỘT TRÙNG LỊCH"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_RED
p.space_after = Pt(6)

s_lines2 = [
    "• 2 CR cùng can thiệp Fabric A & Fabric B.",
    "• Mất toàn bộ 2 đường kết nối tủ đĩa.",
    "• Hậu quả: Treo I/O -> Host Kernel Panic -> Sập toàn bộ VM thanh toán!",
    "• Trạng thái: UNAVAILABLE (Outage).",
    "• AutoCAB Graph: Chặn đứng [BLOCK]."
]
for l in s_lines2:
    p = tf_s2.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

# -------------------------------------------------------------
# SLIDE 8: TRỤ CỘT 3 - QUORUM CONFLICT & AUTO-STAGGER (WITH SCHEMA)
# -------------------------------------------------------------
s8 = prs.slides.add_slide(blank_layout)
add_header_footer(s8, "TRỤ CỘT 3: PHÁT HIỆN XUNG ĐỘT QUORUM & TỰ ĐỘNG GIÃN LỊCH +15 PHÚT", slide_num=8)

img_quorum = os.path.join(IMAGE_DIR, "schema_quorum_conflict.png")
if os.path.exists(img_quorum):
    s8.shapes.add_picture(img_quorum, Inches(0.8), Inches(1.55), width=Inches(7.8), height=Inches(5.35))

create_card(s8, Inches(8.8), Inches(1.55), Inches(3.733), Inches(2.6), border_color=COLOR_RED)
tb_q1 = s8.shapes.add_textbox(Inches(8.95), Inches(1.68), Inches(3.45), Inches(2.35))
tf_q1 = tb_q1.text_frame
tf_q1.word_wrap = True
p = tf_q1.paragraphs[0]
p.text = "CÔNG THỨC TOÁN QUORUM"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_RED
p.space_after = Pt(6)

q_lines1 = [
    "• Cụm 3 Node (OVN, Galera, Etcd):",
    "  Quorum = Floor(N/2) + 1 = 2/3 Nodes.",
    "• 2 CR lệch nhau 5 phút cùng can thiệp làm số node sống còn 1/3.",
    "• Mất đa số -> Cụm tự sập (Split-Brain).",
    "• Con người không thể phát hiện nếu nhìn từng CR riêng lẻ."
]
for l in q_lines1:
    p = tf_q1.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

create_card(s8, Inches(8.8), Inches(4.3), Inches(3.733), Inches(2.6), border_color=COLOR_GREEN)
tb_q2 = s8.shapes.add_textbox(Inches(8.95), Inches(4.42), Inches(3.45), Inches(2.35))
tf_q2 = tb_q2.text_frame
tf_q2.word_wrap = True
p = tf_q2.paragraphs[0]
p.text = "GIẢI PHÁP AUTO-STAGGERING"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_GREEN
p.space_after = Pt(6)

q_lines2 = [
    "• Tự động phát hiện va chạm đa tầng.",
    "• Gom nhóm thành Conflict Group (Màu Đỏ).",
    "• Chèn khoảng đệm an toàn: +15 phút.",
    "• Bắt buộc chạy Post-check kiểm tra sức khỏe Node 1 trước khi kích hoạt CR 2.",
    "• Giữ vững 2/3 Quorum xuyên suốt ca đêm."
]
for l in q_lines2:
    p = tf_q2.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

# -------------------------------------------------------------
# SLIDE 9: CHUẨN HYPERSCALE: TELEMETRY & N-1 (WITH SCHEMA)
# -------------------------------------------------------------
s9 = prs.slides.add_slide(blank_layout)
add_header_footer(s9, "CHUẨN HYPERSCALE: ĐO QUANG THỜI GIAN THỰC & N-1 CONTINGENCY", slide_num=9)

img_hyper = os.path.join(IMAGE_DIR, "schema_hyperscale_gates.png")
if os.path.exists(img_hyper):
    s9.shapes.add_picture(img_hyper, Inches(0.8), Inches(1.55), width=Inches(7.8), height=Inches(5.35))

create_card(s9, Inches(8.8), Inches(1.55), Inches(3.733), Inches(2.6), border_color=COLOR_NAVY)
tb_h1 = s9.shapes.add_textbox(Inches(8.95), Inches(1.68), Inches(3.45), Inches(2.35))
tf_h1 = tb_h1.text_frame
tf_h1.word_wrap = True
p = tf_h1.paragraphs[0]
p.text = "CHỐT CHẶN ĐO QUANG DOM"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_NAVY
p.space_after = Pt(6)

h_lines1 = [
    "• Bài học Azure SDP & Meta FCR.",
    "• Đo trực tiếp công suất thu Rx thực tế trước khi điều chuyển lưu lượng.",
    "• Chuẩn an toàn: -3 dBm đến -12 dBm.",
    "• Chặn đứng nếu Rx < -18 dBm hoặc CRC > 0.",
    "• Chấm dứt sự cố 'chuyển tải sang sợi quang hỏng ngầm'."
]
for l in h_lines1:
    p = tf_h1.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

create_card(s9, Inches(8.8), Inches(4.3), Inches(3.733), Inches(2.6), border_color=COLOR_RED)
tb_h2 = s9.shapes.add_textbox(Inches(8.95), Inches(4.42), Inches(3.45), Inches(2.35))
tf_h2 = tb_h2.text_frame
tf_h2.word_wrap = True
p = tf_h2.paragraphs[0]
p.text = "N-1 CONTINGENCY ANALYSIS"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_RED
p.space_after = Pt(6)

h_lines2 = [
    "• Mô phỏng sự cố kép bất khả kháng:",
    "  Trong lúc bảo dưỡng 1 link, nếu đứt thêm 1 link ngẫu nhiên thì sao?",
    "• Tái phân bổ tải lượng theo thuật toán Dijkstra.",
    "• Cảnh báo nếu tải link dự phòng vượt ngưỡng 80% (Buffer Bloat).",
    "• Đưa độ tin cậy đạt chuẩn 5 số 9 (99.999%)."
]
for l in h_lines2:
    p = tf_h2.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

# -------------------------------------------------------------
# SLIDE 10: GRAPHRAG: TRIỆT TIÊU ẢO GIÁC AI (WITH SCHEMA)
# -------------------------------------------------------------
s10 = prs.slides.add_slide(blank_layout)
add_header_footer(s10, "GRAPHRAG: TRUY XUẤT TRI THỨC ĐỒ THỊ & TRIỆT TIÊU ẢO GIÁC AI", slide_num=10)

img_graphrag = os.path.join(IMAGE_DIR, "schema_graphrag_pipeline.png")
if os.path.exists(img_graphrag):
    s10.shapes.add_picture(img_graphrag, Inches(0.8), Inches(1.55), width=Inches(7.8), height=Inches(5.35))

create_card(s10, Inches(8.8), Inches(1.55), Inches(3.733), Inches(2.6), border_color=COLOR_AMBER)
tb_g1 = s10.shapes.add_textbox(Inches(8.95), Inches(1.68), Inches(3.45), Inches(2.35))
tf_g1 = tb_g1.text_frame
tf_g1.word_wrap = True
p = tf_g1.paragraphs[0]
p.text = "VECTOR RAG THẤT BẠI"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_AMBER
p.space_after = Pt(6)

g_lines1 = [
    "• Dựa vào cosine similarity của các đoạn text.",
    "• Hoàn toàn 'mù' về liên kết topo vật lý:",
    "  Không biết Switch nào nối Host nào.",
    "• Ảo giác xác suất: Đưa ra lời khuyên chung chung, bỏ sót nguy cơ chết người.",
    "• Không thể chấp nhận trong mạng viễn thông."
]
for l in g_lines1:
    p = tf_g1.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

create_card(s10, Inches(8.8), Inches(4.3), Inches(3.733), Inches(2.6), border_color=COLOR_GREEN)
tb_g2 = s10.shapes.add_textbox(Inches(8.95), Inches(4.42), Inches(3.45), Inches(2.35))
tf_g2 = tb_g2.text_frame
tf_g2.word_wrap = True
p = tf_g2.paragraphs[0]
p.text = "AUTOCAB GRAPHRAG THÀNH CÔNG"
p.font.size = Pt(12)
p.font.bold = True
p.font.color.rgb = COLOR_GREEN
p.space_after = Pt(6)

g_lines2 = [
    "• Trích xuất Evidence Triples từ Neo4j:",
    "  (Host)-[:DUAL_HOMED]->(TOR_01, TOR_02)",
    "• Bơm dẫn chứng đồ thị vào Prompt LLM.",
    "• LLM chỉ được tổng hợp dựa trên sự thật.",
    "• Câu trả lời kèm dẫn chứng ID topo rõ ràng.",
    "• Độ tin cậy 100% kiểm chứng được (Auditable)."
]
for l in g_lines2:
    p = tf_g2.add_paragraph()
    p.text = l
    p.font.size = Pt(10.5)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(3)

# -------------------------------------------------------------
# SLIDE 11: KẾT QUẢ KIỂM THỬ THỰC TẾ
# -------------------------------------------------------------
s11 = prs.slides.add_slide(blank_layout)
add_header_footer(s11, "KẾT QUẢ THỰC NGHIỆM LAB: 58/58 TESTS TỰ ĐỘNG ĐẠT 100% (0.41 GIÂY)", slide_num=11)

# Top Banner 100% Passed
banner = s11.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.55), Inches(11.733), Inches(0.95))
banner.fill.solid()
banner.fill.fore_color.rgb = COLOR_NAVY
banner.line.color.rgb = COLOR_RED
banner.line.width = Pt(2)
tb_b = s11.shapes.add_textbox(Inches(1.0), Inches(1.6), Inches(11.333), Inches(0.85))
p_b = tb_b.text_frame.paragraphs[0]
p_b.alignment = PP_ALIGN.CENTER
p_b.text = "58/58 BÀI KIỂM THỬ TỰ ĐỘNG VƯỢT QUA 100% TRONG 0.41 GIÂY"
p_b.font.size = Pt(17)
p_b.font.bold = True
p_b.font.color.rgb = RGBColor(255, 215, 0)

# 3 Test Category Cards
test_cats = [
    ("BỘ KIỂM THỬ VIỄN THÔNG VIETTEL", "tests/test_realcase_scenarios.py", [
        "✔ MOP Word thực tế: Phát hiện đủ 5 lỗi (En-dash, SQL, placeholder, rm -rf /, thiếu tiền kiểm).",
        "✔ MOP SFP chuẩn hóa: Đạt chuẩn phê duyệt tự động (Auto-approve).",
        "✔ Vỡ Quorum cụm thanh toán: Bắt điểm mù 2 CR trùng giờ.",
        "✔ Mất 2 Fabric tủ đĩa OceanStor: Bắt sự cố sập I/O."
    ]),
    ("BỘ KIỂM THỬ HYPERSCALE & DOM", "tests/test_hyperscale_advancements.py", [
        "✔ N-1 Contingency Storage: Bắt sự cố kép đứt cáp Fabric B.",
        "✔ N-1 Contingency Quorum: Bắt sự cố kép sập host đối ứng.",
        "✔ Telemetry Gate: Chấp thuận cáp sạch, chặn đứng cáp suy hao quang (-18.5 dBm) và lỗi CRC.",
        "✔ NetBox Webhook: Bắt di trú vMotion thời gian thực."
    ]),
    ("BỘ KIỂM THỬ GRAPHRAG & LINTER", "tests/test_graph_rag.py & test_mop_linter.py", [
        "✔ GraphRAG Engine: Tra cứu Sub-graph và sinh dẫn chứng Triples chính xác 100%.",
        "✔ 7 Tests cho 5 tầng Linter và Parser DOCX/XLSX.",
        "✔ 8 Tests thuật toán lan truyền đồ thị BFS.",
        "✔ 6 Tests bộ lập lịch phân cụm và dãn lịch +15 phút."
    ])
]

for i, (cat_title, file_path, items) in enumerate(test_cats):
    left = Inches(0.8 + i * 4.0)
    create_card(s11, left, Inches(2.75), Inches(3.733), Inches(4.1), border_color=COLOR_CARD_BORDER)
    tb = s11.shapes.add_textbox(left + Inches(0.15), Inches(2.85), Inches(3.4), Inches(3.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = cat_title
    p0.font.size = Pt(11)
    p0.font.bold = True
    p0.font.color.rgb = COLOR_RED
    p0.space_after = Pt(2)

    p_file = tf.add_paragraph()
    p_file.text = file_path
    p_file.font.size = Pt(9)
    p_file.font.color.rgb = COLOR_MUTED
    p_file.space_after = Pt(8)

    for item in items:
        p = tf.add_paragraph()
        p.text = item
        p.font.size = Pt(10)
        p.font.color.rgb = COLOR_DARK_GRAY
        p.space_after = Pt(6)

# -------------------------------------------------------------
# SLIDE 12: TỔNG KẾT & HƯỚNG PHÁT TRIỂN
# -------------------------------------------------------------
s12 = prs.slides.add_slide(blank_layout)
add_header_footer(s12, "TỔNG KẾT NGHIÊN CỨU & ĐỊNH HƯỚNG MỞ RỘNG TRONG TƯƠNG LAI", slide_num=12)

create_card(s12, Inches(0.8), Inches(1.55), Inches(5.7), Inches(5.1), border_color=COLOR_RED)
tb_l = s12.shapes.add_textbox(Inches(1.0), Inches(1.75), Inches(5.3), Inches(4.7))
tf_l = tb_l.text_frame
tf_l.word_wrap = True
p = tf_l.paragraphs[0]
p.text = "3 ĐÓNG GÓP KHOA HỌC CỐT LÕI CỦA ĐỀ XUẤT"
p.font.size = Pt(13)
p.font.bold = True
p.font.color.rgb = COLOR_RED
p.space_after = Pt(12)

concl_items = [
    ("1. Chứng minh tính ưu việt của Deterministic Engine:", "Trong an toàn mạng viễn thông quốc gia, hướng tiếp cận Linter kết hợp Graph BFS xác định vượt trội hoàn toàn so với mô hình AI/ML xác suất về độ tin cậy và khả năng giải trình."),
    ("2. Kết hợp toàn diện Vi mô (Linter) & Vĩ mô (Graph):", "Lần đầu tiên kết hợp đồng thời việc kiểm soát vi mô (từng lệnh trong MOP) với việc phân tích vĩ mô (vỡ Quorum và mất đường lưu trữ SAN đa tầng)."),
    ("3. Hiện thực hóa tiêu chuẩn Hyperscale & GraphRAG:", "Đưa N-1 Contingency, chốt chặn Telemetry quang và GraphRAG vào thực tiễn Viettel, chứng minh qua 58 bài kiểm thử thực chiến đạt 100%.")
]
for title, desc in concl_items:
    p = tf_l.add_paragraph()
    p.text = "• " + title + " " + desc
    p.font.size = Pt(11)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(10)

create_card(s12, Inches(6.8), Inches(1.55), Inches(5.7), Inches(5.1), border_color=COLOR_NAVY)
tb_r = s12.shapes.add_textbox(Inches(7.0), Inches(1.75), Inches(5.3), Inches(4.7))
tf_r = tb_r.text_frame
tf_r.word_wrap = True
p = tf_r.paragraphs[0]
p.text = "HƯỚNG NGHIÊN CỨU TIẾP TỤC ĐÀO SÂU"
p.font.size = Pt(13)
p.font.bold = True
p.font.color.rgb = COLOR_NAVY
p.space_after = Pt(12)

future_items = [
    ("Làm giàu bộ từ điển quy tắc (Rule Dictionary):", "Tiếp tục thu thập thêm các mẫu MOP và checklist thực tế từ các trung tâm vận hành để mở rộng bộ luật linter cho Cisco IOS-XR, Juniper JunOS, Huawei VRP."),
    ("Mở rộng kịch bản định tuyến IP Core / MPLS:", "Nghiên cứu áp dụng thuật toán lan truyền cho các kịch bản chuyển mạch mạng phức tạp (BGP failover, MPLS traffic engineering re-routing)."),
    ("eBPF Runtime Blast Radius Guardrail:", "Nghiên cứu can thiệp lớp Kernel bằng eBPF để giám sát tức thời hành vi thực thi câu lệnh trên máy chủ viễn thông."),
    ("Đóng gói thành thư viện CLI & API Microservice:", "Sẵn sàng hoạt động độc lập như một công cụ hỗ trợ kỹ sư tự kiểm tra MOP trước khi nộp lên hệ thống quản lý.")
]
for title, desc in future_items:
    p = tf_r.add_paragraph()
    p.text = "• " + title + " " + desc
    p.font.size = Pt(11)
    p.font.color.rgb = COLOR_DARK_GRAY
    p.space_after = Pt(10)

# Save presentation
output_path = "/workspace/app/static/AutoCAB_Nghien_Cuu_Viettel_Networks.pptx"
prs.save(output_path)
print(f"Presentation saved successfully to {output_path}")
