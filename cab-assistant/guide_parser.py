import docx
import json
import os

def parse_guide_to_json(file_path: str) -> dict:
    """
    Phân tích file GUIDE (.docx) của CR thành cấu trúc JSON theo từng Mục (Sections/Headings).
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File không tồn tại: {file_path}")

    doc = docx.Document(file_path)
    
    guide_data = {
        "file_name": os.path.basename(file_path),
        "title": "",
        "sections": []
    }
    
    current_section = {
        "heading": "Thông tin chung",
        "level": 0,
        "content": [],
        "tables": []
    }
    
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
            
        if para.style.name.startswith('Heading'):
            if current_section["content"] or current_section["tables"]:
                guide_data["sections"].append(current_section)
                
            level = 1
            try:
                level = int(para.style.name.replace('Heading', '').strip())
            except ValueError:
                level = 1
                
            current_section = {
                "heading": text,
                "level": level,
                "content": [],
                "tables": []
            }
            
            if not guide_data["title"]:
                guide_data["title"] = text
        else:
            current_section["content"].append(text)
            
    for table in doc.tables:
        table_data = []
        for row in table.rows:
            row_data = [cell.text.strip().replace('\n', ' ') for cell in row.cells]
            if any(row_data):
                table_data.append(row_data)
        if table_data:
            current_section["tables"].append(table_data)
            
    if current_section["content"] or current_section["tables"]:
        guide_data["sections"].append(current_section)
        
    return guide_data

if __name__ == "__main__":
    test_file = "VNM.BO.INTRANET.SW_FW.CIS_FTG.CONFIG TENANT IDC_VCM.GUIDE.docx"
    if os.path.exists(test_file):
        result = parse_guide_to_json(test_file)
        print(f"Tiêu đề GUIDE: {result.get('title')}")
        print(f"Số lượng Sections: {len(result.get('sections', []))}")
        with open("output_guide.json", "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=4)
        print("Lưu file output_guide.json thành công!")
