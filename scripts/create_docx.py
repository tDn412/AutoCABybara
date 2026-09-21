import os
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import qn, nsdecls

def create_styled_document():
    doc = docx.Document()
    
    # 1. Cấu hình lề trang chuẩn A4
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        section.page_width = Inches(8.27)
        section.page_height = Inches(11.69)
        
        # Header
        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run("TỔNG CÔNG TY MẠNG LƯỚI VIETTEL | AUTOCAB - MODULE MẠNG IP & DCIM")
        hrun.font.name = "Times New Roman"
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = RGBColor(100, 116, 139)
        
        # Footer
        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fp.add_run("Tài liệu kỹ thuật nội bộ VTNet - Lưu hành theo Quyết định số 1703/QĐ-VTNet")
        frun.font.name = "Times New Roman"
        frun.font.size = Pt(8.5)
        frun.font.color.rgb = RGBColor(148, 163, 184)

    # 2. Định nghĩa hàm tiện ích định dạng font Times New Roman
    def add_para(text="", style='Normal', space_before=0, space_after=6, line_spacing=1.15, align=WD_ALIGN_PARAGRAPH.LEFT):
        p = doc.add_paragraph(text, style=style)
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        p.alignment = align
        return p

    def add_run(p, text, size=12, bold=False, italic=False, color=RGBColor(15, 23, 42)):
        run = p.add_run(text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(size)
        run.bold = bold
        run.italic = italic
        run.font.color.rgb = color
        
        # Áp dụng font Times New Roman cho mọi loại ký tự (Latin, Complex Script, East Asia)
        rPr = run._r.get_or_add_rPr()
        rFonts = parse_xml(f'<w:rFonts {nsdecls("w")} w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman" w:eastAsia="Times New Roman"/>')
        rPr.append(rFonts)
        return run

    def add_h1(text):
        p = add_para(space_before=14, space_after=6, align=WD_ALIGN_PARAGRAPH.LEFT)
        add_run(p, text, size=14, bold=True, color=RGBColor(185, 28, 28)) # Viettel Red / Dark Red
        return p

    def add_h2(text):
        p = add_para(space_before=10, space_after=4, align=WD_ALIGN_PARAGRAPH.LEFT)
        add_run(p, text, size=12.5, bold=True, color=RGBColor(15, 23, 42)) # Deep Slate
        return p

    def add_h3(text):
        p = add_para(space_before=6, space_after=3, align=WD_ALIGN_PARAGRAPH.LEFT)
        add_run(p, text, size=12, bold=True, italic=True, color=RGBColor(30, 58, 138)) # Navy
        return p

    def style_table(table, col_widths, header_bg="1E3A8A"):
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for r_idx, row in enumerate(table.rows):
            # Tránh ngắt trang giữa hàng
            trPr = row._tr.get_or_add_trPr()
            trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            
            # Đặt lặp tiêu đề bảng nếu sang trang
            if r_idx == 0:
                trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

            for c_idx, cell in enumerate(row.cells):
                cell.width = Inches(col_widths[c_idx])
                tcPr = cell._tc.get_or_add_tcPr()
                # Padding ô bảng
                tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="120" w:type="dxa"/><w:bottom w:w="120" w:type="dxa"/><w:left w:w="150" w:type="dxa"/><w:right w:w="150" w:type="dxa"/></w:tcMar>')
                tcPr.append(tcMar)
                
                # Màu nền
                if r_idx == 0:
                    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{header_bg}"/>')
                elif r_idx % 2 == 1:
                    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>')
                else:
                    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="FFFFFF"/>')
                tcPr.append(shd)

                # Viền bảng mỏng thanh lịch
                borders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/><w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/><w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/><w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/></w:tcBorders>')
                tcPr.append(borders)

    def add_callout_box(text, bold_prefix="", border_color="3B82F6", bg_color="EFF6FF"):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.cell(0, 0)
        cell.width = Inches(6.27)
        tcPr = cell._tc.get_or_add_tcPr()
        tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="140" w:type="dxa"/><w:bottom w:w="140" w:type="dxa"/><w:left w:w="200" w:type="dxa"/><w:right w:w="180" w:type="dxa"/></w:tcMar>')
        tcPr.append(tcMar)
        borders = parse_xml(f'<w:tcBorders {nsdecls("w")}><w:top w:val="none"/><w:bottom w:val="none"/><w:right w:val="none"/><w:left w:val="single" w:sz="24" w:color="{border_color}"/></w:tcBorders>')
        tcPr.append(borders)
        shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg_color}"/>')
        tcPr.append(shd)
        
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            add_run(p, bold_prefix + " ", size=11, bold=True, color=RGBColor(30, 58, 138))
        add_run(p, text, size=11, italic=False, color=RGBColor(30, 41, 59))
        
        # Thêm paragraph trống sau box để giãn cách
        p_after = doc.add_paragraph()
        p_after.paragraph_format.space_before = Pt(0)
        p_after.paragraph_format.space_after = Pt(6)

    # ==============================================================================
    # NỘI DUNG TÀI LIỆU
    # ==============================================================================
    
    # BANNER TIÊU ĐỀ CƠ QUAN
    p_org = add_para(space_before=0, space_after=2, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(p_org, "TỔNG CÔNG TY MẠNG LƯỚI VIETTEL (VTNET)\n", size=11, bold=True, color=RGBColor(100, 116, 139))
    add_run(p_org, "TRUNG TÂM VẬN HÀNH KHAI THÁC TOÀN CẦU (TT VHKTTC) - PHÒNG IP", size=11, bold=True, color=RGBColor(185, 28, 28))

    # ĐƯỜNG KẺ NGĂNG
    p_div = add_para(space_before=4, space_after=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(p_div, "—" * 35, size=11, color=RGBColor(203, 213, 225))

    # TÊN TÀI LIỆU
    p_title = add_para(space_before=0, space_after=4, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(p_title, "ĐỀ CƯƠNG KỸ THUẬT & PHƯƠNG ÁN TỰ ĐỘNG HÓA CAB\n", size=16, bold=True, color=RGBColor(15, 23, 42))
    add_run(p_title, "HỆ THỐNG AUTOCAB: PHẠM VI, MỤC TIÊU VÀ QUY TRÌNH NẠP DỮ LIỆU HẠ TẦNG DCIM / NETBOX 3.1.7", size=13, bold=True, color=RGBColor(185, 28, 28))

    # THÔNG TIN PHIÊN BẢN & SỞ CỨ
    p_meta = add_para(space_before=4, space_after=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(p_meta, "Căn cứ pháp lý: Quyết định số 1703/QĐ-VTNet ngày 30/06/2026 của Tổng Giám đốc VTNet\nPhiên bản: 1.1.0-Production | Ngày ban hành: 17/09/2026", size=10, italic=True, color=RGBColor(100, 116, 139))

    # ==============================================================================
    # PHẦN 1: PHẠM VI VÀ MỤC TIÊU DỰ ÁN
    # ==============================================================================
    add_h1("I. PHẠM VI VÀ MỤC TIÊU DỰ ÁN AUTOCAB (MẢNG IP)")

    add_h2("1. Phạm Vi Kỹ Thuật (Scope)")
    p_scope = add_para(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_scope, "Dự án tập trung xây dựng công cụ tự động hóa toàn trình quy trình thẩm định, kiểm soát an toàn và ra quyết định CAB (Change Advisory Board), trước hết ưu tiên triển khai trọng tâm cho ", size=12)
    add_run(p_scope, "mảng Mạng IP (Back Office IP - TT VHKTTC)", size=12, bold=True)
    add_run(p_scope, " với các thông số kỹ thuật và phạm vi cụ thể như sau:", size=12)

    scope_points = [
        ("Phân mảng mạng lưới phụ trách: ", "IPBN (Mạng trục IP băng rộng quốc gia), MPBN (Mạng trục chuyển mạch gói di động), DCN (Mạng Trung tâm Dữ liệu Hòa Lạc, An Đồn, Bình Dương...), INTRANET (Mạng nội bộ phục vụ mBCCS, vOffice, ERP...), METRO (Mạng truyền dẫn quang đô thị), và hạ tầng Cloud / IT Interconnect kết nối dịch chuyển hệ thống CNTT cũ sang Viettel Cloud."),
        ("Loại hình CAB và phương thức thực thi: ", "Tập trung trước hết cho nhóm CR Manual (Kỹ sư SSH qua cổng bảo mật GatePro gõ lệnh CLI theo bộ hồ sơ gồm: MOP Excel 10 sheet, GUIDE Word, Checklist IPMS, Formtest, KPI); kế tiếp là nhóm CR VIPA (Script tự động đẩy cấu hình hàng loạt theo template .xlsx và package đóng gói .zip)."),
        ("Đối tượng thiết bị (Device Roles): ", "Thiết bị chuyển mạch Switch (Leaf, Spine, Chassis Core, Access), Router biên và Gateway (PE, PE_GW, PE2G/PEPSTN kết nối di động 2G/Cố định), Tường lửa bảo mật (Firewall HA), Bộ Cân bằng tải (Load Balancer F5 mBCCS), và các khối nguồn/card phần cứng (PEM, card FPC)."),
        ("Nhà sản xuất (Vendors): ", "Hệ điều hành và tập lệnh CLI của 5 vendor mạng lớn nhất mạng lưới: Cisco (IOS, NX-OS), Juniper (Junos), Huawei (VRP), F5 Networks (TMOS) và Fortinet (FortiOS)."),
        ("Căn cứ quy định: ", "Quyết định số 1703/QĐ-VTNet ngày 30/06/2026 của Tổng Giám đốc VTNet về Quy định hoạt động của Hội đồng tư vấn thay đổi (CAB) và Phiếu yêu cầu CM PYC_Giai phap ho tro CAB he thong CM.")
    ]
    for bold_prefix, text in scope_points:
        p = add_para(space_before=2, space_after=4, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        add_run(p, "• ", size=12, bold=True, color=RGBColor(185, 28, 28))
        add_run(p, bold_prefix, size=12, bold=True)
        add_run(p, text, size=12)

    add_h2("2. Mục Tiêu Cốt Lõi (Objectives)")
    objectives = [
        ("1. Tự động hóa toàn trình quy trình thẩm định CAB: ", 
         "Chuẩn hóa và bóc tách dữ liệu kịch bản thô từ MOP Excel và GUIDE Word sang mô hình dữ liệu có cấu trúc (BOIPNormalizedCR); tự động kiểm tra tiền kiểm (Pre-check), phương án thực thi (Execution), phương án khôi phục (Rollback) và tiêu chuẩn đánh giá chỉ số dịch vụ (KPI); đối soát quy tắc tiền định và tự động xuất Biên bản thẩm định CAB (Minutes of Meeting) chuẩn format VTNet."),
        ("2. Loại bỏ thao tác thủ công & Tối ưu hóa thời gian đánh giá: ", 
         "Xử lý triệt để các dị tật định dạng file thực tế (ô bị Merge, mã lỗi công thức #REF!, #N/A, ký tự Unicode ẩn En-dash, Smart Quotes, NBSP, header trôi sâu hoặc kịch bản dài >200 bước); rút ngắn thời gian thẩm định từ hàng giờ xuống dưới 10 giây/CR, giải phóng nguồn lực chuyên gia tại TT VHKTTC."),
        ("3. Ngăn ngừa tuyệt đối các lỗi chủ quan của con người: ", 
         "Bắt buộc cô lập tải trước reboot (chặn kịch bản có lệnh reload nhưng quên shutdown uplink); bắt buộc 100% bước cấu hình thay đổi phải có lệnh Rollback 1:1; nhận diện và chặn đứng các tham số template bị bỏ quên chưa thay thế biến (<IP_GATEWAY>, [vlan-id], x.x.x.x, TODO); kiểm soát mật độ rủi ro giới hạn số node AGG/CT tác động đồng thời không vượt quá 10% cùng khu vực (KV1, KV2, KV3)."),
        ("4. Kiểm soát tuân thủ khung giờ giới nghiêm và ngày nhạy cảm (Bổ sung): ", 
         "Ràng buộc khung giờ vàng ban đêm: Tác động Core/PE nguy cơ cao phải hoàn thành trước 01h30; CNTT Mức 1 hoàn thành trước 03h30; tuyệt đối cấm tác động ban ngày trên thiết bị chưa cô lập tải (RULE-GEN-03); nghiêm cấm tác động vào AAA, BRAS vào các đêm chặn cắt cước tập trung (ngày 10, 15, 20, 21, 25, 28 và ngày áp chót tháng)."),
        ("5. Đảm bảo phân cấp thẩm quyền phê duyệt chuẩn xác theo ma trận rủi ro (Bổ sung): ", 
         "Tự động phân luồng phê duyệt theo đúng thẩm quyền Phụ lục IV - QĐ 1703: Cấp 1 (Ban TGĐ TCT - Phó TGĐ Lê Quang Hiếu chủ trì & phê duyệt cho rủi ro R1, mạng Core P, IGW quốc tế hoặc MOP sót placeholder/thiếu tiền kiểm); Cấp 2 (Ban Giám đốc TT VHKTTC cho rủi ro R2, PE, AGG, CT, Firewall); Cấp 3 (Lãnh đạo Phòng IP cho rủi ro R3/R4, switch access nội bộ).")
    ]
    for bold_prefix, text in objectives:
        p = add_para(space_before=3, space_after=4, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        add_run(p, bold_prefix, size=12, bold=True, color=RGBColor(30, 41, 59))
        add_run(p, text, size=12)

    # ==============================================================================
    # PHẦN 2: QUY TRÌNH NẠP DỮ LIỆU HẠ TẦNG DCIM & NETBOX 3.1.7
    # ==============================================================================
    add_h1("II. QUY TRÌNH NẠP DỮ LIỆU HẠ TẦNG DCIM & NETBOX 3.1.7")

    p_dcim_intro = add_para(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_dcim_intro, "Hệ sinh thái mã nguồn mở NetBox phiên bản 3.1.7 được AutoCAB lựa chọn làm ", size=12)
    add_run(p_dcim_intro, "mô hình tham chiếu chuẩn (Reference Baseline)", size=12, bold=True)
    add_run(p_dcim_intro, " để thiết kế cấu trúc đồ thị không gian và phân tích vùng ảnh hưởng (Blast Radius) của CR. Nguồn chân lý sản xuất (Production Source of Truth) thực tế được kết nối trực tiếp từ hệ thống DCIM nội bộ đã được tùy biến của Viettel.", size=12)

    add_h2("1. Vai Trò Mô Hình Hạ Tầng Trong Phân Tích Rủi Ro CR")
    p_role = add_para(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_role, "NetBox 3.1.7 đã mô hình hóa đầy đủ các phân tầng hạ tầng mạng lưới mà AutoCAB cần để thực hiện phân tích mức độ lan truyền ảnh hưởng khi một thiết bị gặp sự cố hoặc tác động cấu hình:", size=12)

    # Bảng phân tầng NetBox
    tbl_netbox = doc.add_table(rows=6, cols=3)
    style_table(tbl_netbox, [1.5, 2.2, 2.57], header_bg="1E3A8A")
    
    headers_nb = ["Module NetBox", "Đối tượng quản lý", "Ý nghĩa nghiệp vụ trong AutoCAB"]
    for c_idx, h in enumerate(headers_nb):
        p = tbl_netbox.rows[0].cells[c_idx].paragraphs[0]
        add_run(p, h, size=10.5, bold=True, color=RGBColor(255, 255, 255))
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    data_nb = [
        ("dcim", "Site, Rack, Device, Interface, Cable, PowerFeed", "Vị trí địa lý vật lý, tủ rack, phân vùng lỗi nguồn điện (Power failure domain) và đích phần cứng chịu tác động."),
        ("virtualization", "Cluster, VirtualMachine", "Kiểm kê máy ảo (VM), Container và năng lực tính toán phục vụ ứng dụng."),
        ("ipam", "IPAddress, Prefix, VLAN, Service", "Phân giải IP đích của MOP/CR sang đúng thiết bị, nhận diện cổng dịch vụ mở và phân đoạn VLAN."),
        ("circuits", "Circuit, Provider, CircuitType", "Xác định chuỗi phụ thuộc kết nối truyền dẫn đối tác bên ngoài (Cogent, Tata, BICS...)."),
        ("extras", "CustomField, Tag, ConfigContext", "Lưu trữ thông tin chuyên biệt Viettel: đơn vị quản lý (Owner), chuỗi dịch vụ phụ thuộc, quy trình phê duyệt.")
    ]
    for r_idx, (m, o, a) in enumerate(data_nb, 1):
        row = tbl_netbox.rows[r_idx]
        p0 = row.cells[0].paragraphs[0]
        add_run(p0, m, size=10, bold=True, color=RGBColor(30, 58, 138))
        p1 = row.cells[1].paragraphs[0]
        add_run(p1, o, size=10)
        p2 = row.cells[2].paragraphs[0]
        add_run(p2, a, size=10)

    # ==============================================================================
    # PHẦN 3: RANH GIỚI ADAPTER VÀ KIẾN TRÚC ĐỘC LẬP
    # ==============================================================================
    add_h1("III. RANH GIỚI CHUYỂN ĐỔI (ADAPTER BOUNDARY) & KIẾN TRÚC")

    add_h2("1. Nguyên Tắc Thiết Kế Độc Lập Ranh Giới (Decoupled Adapter Principle)")
    p_bound = add_para(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_bound, "Hệ thống AutoCAB tuân thủ nguyên tắc kiến trúc nghiêm ngặt: ", size=12)
    add_run(p_bound, "Bộ máy quy tắc thẩm định tiền định (Deterministic Impact Rules) tuyệt đối không được phụ thuộc trực tiếp vào cấu trúc bảng hay tên trường dữ liệu của NetBox hoặc DCIM Viettel.", size=12, bold=True)
    add_run(p_bound, " Toàn bộ dữ liệu xuất khẩu phải đi qua tầng Adapter trung gian trước khi nạp vào đồ thị mạng Neo4j:", size=12)

    # CHÈN HÌNH 1: SƠ ĐỒ KIẾN TRÚC ADAPTER
    fig1_path = "docs/images/fig1_dcim_adapter_architecture.png"
    if os.path.exists(fig1_path):
        p_img1 = add_para(space_before=8, space_after=4, align=WD_ALIGN_PARAGRAPH.CENTER)
        doc.add_picture(fig1_path, width=Inches(6.27))
        p_cap1 = add_para(space_before=2, space_after=10, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_run(p_cap1, "Hình 1: Sơ đồ kiến trúc ranh giới chuyển đổi Adapter và Luồng nạp dữ liệu DCIM vào AutoCAB", size=10, italic=True, bold=True, color=RGBColor(71, 85, 105))

    add_callout_box(
        "Nhờ tầng Adapter độc lập (app/adapters/netbox317.py), Bộ máy thẩm định CAB luôn giữ vững tính ổn định tuyệt đối ngay cả khi hệ thống DCIM nội bộ Viettel thay đổi schema bảng, nâng cấp phiên bản, hay tùy biến thêm các trường phụ thuộc dịch vụ.",
        bold_prefix="Ý nghĩa kiến trúc:",
        border_color="3B82F6",
        bg_color="EFF6FF"
    )

    add_h2("2. Cấu Trúc Khung Chuyển Đổi Thực Tế (Adapter Scaffold)")
    p_scaffold = add_para(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_scaffold, "Module ", size=12)
    add_run(p_scaffold, "app/adapters/netbox317.py", size=12, bold=True)
    add_run(p_scaffold, " hiện tại đã hoàn thành khung chuyển đổi các thực thể NetBox sang mô hình Đồ thị chuẩn hóa của AutoCAB:", size=12)

    # Bảng ánh xạ Adapter
    tbl_scaffold = doc.add_table(rows=6, cols=2)
    style_table(tbl_scaffold, [2.5, 3.77], header_bg="1E3A8A")
    
    headers_sc = ["Dữ liệu đầu vào NetBox / Viettel DCIM", "Thực thể Đồ thị Chuẩn hóa AutoCAB (Neo4j)"]
    for c_idx, h in enumerate(headers_sc):
        p = tbl_scaffold.rows[0].cells[c_idx].paragraphs[0]
        add_run(p, h, size=10.5, bold=True, color=RGBColor(255, 255, 255))
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    data_sc = [
        ("sites[]", "Nút Site (Khu vực địa lý, trung tâm dữ liệu Hòa Lạc, An Đồn...)"),
        ("racks[]", "Nút Rack và quan hệ không gian: Rack -LOCATED_IN-> Site"),
        ("devices[]", "Nút Host/NetworkDevice và quan hệ vật lý: Host -LOCATED_IN-> Rack"),
        ("virtual_machines[]", "Nút VM và quan hệ ảo hóa: VM -RUNS_ON-> Host (khi có trường host)"),
        ("services[]", "Nút ServiceInstance và quan hệ chạy: ServiceInstance -RUNS_ON-> VM/Host")
    ]
    for r_idx, (in_f, out_f) in enumerate(data_sc, 1):
        row = tbl_scaffold.rows[r_idx]
        p0 = row.cells[0].paragraphs[0]
        add_run(p0, in_f, size=10, bold=True, color=RGBColor(30, 58, 138))
        p1 = row.cells[1].paragraphs[0]
        add_run(p1, out_f, size=10)

    # ==============================================================================
    # PHẦN 4: CHUỖI PHỤ THUỘC ĐA TẦNG VÀ LAN TRUYỀN VÙNG ẢNH HƯỞNG
    # ==============================================================================
    add_h1("IV. MÔ HÌNH CHUỖI PHỤ THUỘC ĐA TẦNG & VÙNG ẢNH HƯỞNG (BLAST RADIUS)")

    p_blast_desc = add_para(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_blast_desc, "Khi một thiết bị mạng IP (như Switch Leaf, Spine, hoặc Router PE) chịu tác động bảo dưỡng hoặc khởi động lại, sự cố tiềm ẩn không chỉ dừng lại ở cổng mạng vật lý mà có thể lan truyền dọc theo chuỗi phụ thuộc lên đến dịch vụ người dùng cuối. AutoCAB sử dụng đồ thị mạng để tính toán chính xác ", size=12)
    add_run(p_blast_desc, "Bán kính Vùng Ảnh Hưởng (Blast Radius)", size=12, bold=True)
    add_run(p_blast_desc, " và kiểm tra xem hệ thống có còn đường dẫn dự phòng (Active/Standby) an toàn hay không:", size=12)

    # CHÈN HÌNH 2: SƠ ĐỒ CHUỖI PHỤ THUỘC VÀ BLAST RADIUS
    fig2_path = "docs/images/fig2_topology_blast_radius.png"
    if os.path.exists(fig2_path):
        p_img2 = add_para(space_before=8, space_after=4, align=WD_ALIGN_PARAGRAPH.CENTER)
        doc.add_picture(fig2_path, width=Inches(6.27))
        p_cap2 = add_para(space_before=2, space_after=10, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_run(p_cap2, "Hình 2: Mô hình chuỗi phụ thuộc phân tầng từ Vị trí vật lý lên Dịch vụ nghiệp vụ và Lan truyền vùng ảnh hưởng", size=10, italic=True, bold=True, color=RGBColor(71, 85, 105))

    # ==============================================================================
    # PHẦN 5: YÊU CẦU MẪU DỮ LIỆU TỪ ĐƠN VỊ CHỦ QUẢN DCIM
    # ==============================================================================
    add_h1("V. YÊU CẦU MẪU DỮ LIỆU TỪ ĐƠN VỊ CHỦ QUẢN DCIM")

    p_sample_req = add_para(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_sample_req, "Để huấn luyện và tinh chỉnh bộ Adapter tương thích hoàn toàn với hệ thống DCIM đang vận hành tại Viettel, nhóm phát triển AutoCAB đề nghị đơn vị chủ quản DCIM cung cấp các mẫu phản hồi API hoặc file trích xuất (đã được ẩn thông tin nhạy cảm) cho 8 nhóm dữ liệu cốt lõi sau:", size=12)

    # Bảng yêu cầu dữ liệu
    tbl_req = doc.add_table(rows=9, cols=2)
    style_table(tbl_req, [2.2, 4.07], header_bg="1E3A8A")
    
    headers_req = ["Dữ liệu DCIM cần cung cấp", "Mục đích sử dụng của AutoCAB"]
    for c_idx, h in enumerate(headers_req):
        p = tbl_req.rows[0].cells[c_idx].paragraphs[0]
        add_run(p, h, size=10.5, bold=True, color=RGBColor(255, 255, 255))
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    data_req = [
        ("Device, Rack, Site", "Xác định vị trí vật lý, tủ rack, phân vùng lỗi (Failure domain) và giới hạn tỷ lệ node cùng khu vực (< 10%)."),
        ("Interface, Cable, PowerFeed", "Xây dựng đồ thị liên kết cáp quang/mạng, đường truyền SFP và đường nguồn dự phòng kép A+B."),
        ("VM / Instance (Cloud)", "Phân giải IP và hostname đích của MOP/CR sang đúng máy ảo hoặc container."),
        ("Service Mapping", "Ánh xạ dịch vụ kinh doanh nào (mBCCS, vOffice, OCS...) đang chạy trên instance/VM/host nào."),
        ("IP Address & Subnet", "Đối chiếu địa chỉ IP quản trị và IP dịch vụ trong các dòng lệnh CLI của MOP."),
        ("Owner / BO / Team", "Định tuyến phân luồng phê duyệt và quy trách nhiệm thẩm quyền CAB theo QĐ 1703."),
        ("Dependency & Custom Fields", "Phân tích mức độ ảnh hưởng giữa các dịch vụ (Service -> Database, Storage SAN/NAS, Cache, Message Queue)."),
        ("Workflow & Status Fields", "Kiểm tra trạng thái node mạng (Active, Stale, Planned hay Retired) để ngăn chặn tác động nhầm.")
    ]
    for r_idx, (d, w) in enumerate(data_req, 1):
        row = tbl_req.rows[r_idx]
        p0 = row.cells[0].paragraphs[0]
        add_run(p0, d, size=10, bold=True, color=RGBColor(30, 58, 138))
        p1 = row.cells[1].paragraphs[0]
        add_run(p1, w, size=10)

    add_h2("Mẫu Văn Bản Đề Nghị Gửi Đơn Vị Quản Lý DCIM")
    add_callout_box(
        "\"Em đã clone NetBox 3.1.7 để đọc mô hình tham chiếu baseline. Anh/chị cho em xin mẫu export hoặc API response (đã ẩn dữ liệu nhạy cảm) cho Device, VM/Instance, IP, Service, Rack/Site và Dependency được không ạ? Đồng thời, anh/chị cho em xin tài liệu mô tả các bảng/trường mà bên mình đã customize thêm để map từ Service -> Instance/VM -> Host/Device -> Rack/Site/Failure domain phục vụ bài toán tự động đánh giá vùng ảnh hưởng (Impact/Blast Radius) của Change Request theo Quyết định 1703/QĐ-VTNet.\"",
        bold_prefix="Nội dung đề nghị:",
        border_color="059669",
        bg_color="ECFDF5"
    )

    # ==============================================================================
    # PHẦN 6: QUY TẮC AN TOÀN VẬN HÀNH SẢN XUẤT (PRODUCTION RULES)
    # ==============================================================================
    add_h1("VI. QUY TẮC AN TOÀN VẬN HÀNH SẢN XUẤT (PRODUCTION SAFETY RULES)")

    add_callout_box(
        "Bất kỳ trường thông tin bắt buộc nào bị thiếu từ hệ thống DCIM (như không tìm thấy vị trí Rack, không rõ đường nguồn A/B, thiếu liên kết VM-Host) thì AutoCAB BẮT BUỘC phải sinh trạng thái 'PARTIAL', 'UNKNOWN' hoặc 'REQUIRES_REVIEW'. TUYỆT ĐỐI KHÔNG ĐƯỢC TỰ ĐỘNG CHUYỂN SANG TRẠNG THÁI XANH (GREEN/APPROVED) KHI THIẾU THÔNG TIN TOPOLOGY HẠ TẦNG.",
        bold_prefix="QUY TẮC BẮT BUỘC (CRITICAL):",
        border_color="DC2626",
        bg_color="FEF2F2"
    )

    p_conclusion = add_para(space_before=8, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p_conclusion, "Việc kết hợp chặt chẽ giữa ", size=12)
    add_run(p_conclusion, "bộ bóc tách MOP Hybrid (Openpyxl + DeepSeek-V4.1-Flash)", size=12, bold=True)
    add_run(p_conclusion, " với ", size=12)
    add_run(p_conclusion, "Đồ thị topology hạ tầng DCIM / NetBox", size=12, bold=True)
    add_run(p_conclusion, " và ", size=12)
    add_run(p_conclusion, "Bộ máy quy tắc tiền định DeterministicCABEngine (QĐ 1703)", size=12, bold=True)
    add_run(p_conclusion, " tạo thành một hệ thống chốt chặn an toàn đa lớp vững chắc, giúp mạng lưới Viettel loại bỏ hoàn toàn các sự cố chủ quan từ con người và hiện thực hóa mục tiêu chuyển đổi số công tác vận hành khai thác toàn cầu.", size=12)

    # LƯU FILE WORD
    out_path = "docs/dcim_netbox317_ingestion.docx"
    doc.save(out_path)
    print(f"Document successfully created at: {out_path}")

if __name__ == "__main__":
    create_styled_document()
