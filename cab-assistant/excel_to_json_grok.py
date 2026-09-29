import pandas as pd
import json
import math

def is_nan(val):
    """Kiểm tra giá trị rỗng hoặc NaN."""
    if isinstance(val, float) and math.isnan(val):
        return True
    if pd.isna(val) or val is None or str(val).strip() == "":
        return True
    return False

def clean_text(val):
    """Làm sạch chuỗi văn bản, loại bỏ khoảng trắng thừa."""
    return "" if is_nan(val) else str(val).strip()

def clean_text_or_none(val):
    """Trả về chuỗi sạch, nếu rỗng thì trả về None (JSON null)."""
    text = clean_text(val)
    return text if text else None

def split_nodes_to_list(val):
    """Tách các node mạng bị gộp chung trong 1 ô. Luôn trả về List."""
    text = clean_text(val)
    if not text:
        return []
    return [n.strip() for n in text.split('\n') if n.strip()]

def get_correct_dataframe(xls, target_sheet_name):
    """Tìm đúng sheet và dòng chứa tiêu đề."""
    actual_sheet = None
    for name in xls.sheet_names:
        if target_sheet_name.lower() in name.lower().strip():
            actual_sheet = name
            break
            
    if not actual_sheet:
        return None
        
    df_raw = pd.read_excel(xls, sheet_name=actual_sheet, header=None)
    header_row_idx = 0
    
    for idx, row in df_raw.iterrows():
        row_values = [str(val).strip().lower() for val in row.values if not is_nan(val)]
        if "node mạng" in row_values or "mô tả hành động" in row_values or "lệnh thực hiện" in row_values:
            header_row_idx = idx
            break
            
    df = pd.read_excel(xls, sheet_name=actual_sheet, header=header_row_idx)
    df.columns = [str(col).strip().replace('\n', ' ').replace('\r', '') for col in df.columns]
    return df

def find_all_cols(df, keywords):
    """Tìm tất cả các cột khớp với từ khóa."""
    matched = []
    for col in df.columns:
        col_lower = col.lower()
        if any(kw in col_lower for kw in keywords):
            matched.append(col)
    return matched

def parse_mop_to_json(file_path):
    mop_data = {
        "Check Before Change": [],
        "Execute": [],
        "Check After Change": []
    }

    try:
        print(f"Đang phân tích file Excel: {file_path}...")
        xls = pd.ExcelFile(file_path)

        sheets_to_process = {
            'Check Before Change': ["Thực hiện chung", "Gọi điện", "Thông báo", "Tạo thư mục"],
            'Check After Change': ["Thực hiện chung", "Gọi điện", "Thông báo", "Tạo thư mục"]
        }

        # =========================================================
        # XỬ LÝ: CHECK BEFORE / AFTER CHANGE
        # =========================================================
        for sheet_key, skip_nodes in sheets_to_process.items():
            df_check = get_correct_dataframe(xls, sheet_key)
            if df_check is not None:
                n_cols = find_all_cols(df_check, ["node mạng", "node"])
                a_cols = find_all_cols(df_check, ["mô tả hành động", "hành động", "mô tả"])
                c_cols = find_all_cols(df_check, ["lệnh thực hiện"])
                e_cols = find_all_cols(df_check, ["kết quả mong muốn"]) 
                
                n_col = n_cols[0] if n_cols else None
                a_col = a_cols[0] if a_cols else None
                c_col = c_cols[0] if c_cols else None
                e_col = e_cols[0] if e_cols else None

                current_node_names = []
                current_action_check = None # Biến nhớ Action cho Check sheets
                
                for index, row in df_check.iterrows():
                    raw_node = row.get(n_col, '') if n_col else ""
                    if clean_text(raw_node):
                        current_node_names = split_nodes_to_list(raw_node)
                    
                    raw_action = clean_text_or_none(row.get(a_col, '')) if a_col else None
                    command = clean_text_or_none(row.get(c_col, '')) if c_col else None
                    expected = clean_text_or_none(row.get(e_col, '')) if e_col else None
                    
                    # KẾ THỪA ACTION: Nếu có chuỗi action mới thì lưu lại, nếu không thì dùng cái cũ
                    if raw_action:
                        current_action_check = raw_action
                        
                    action_to_use = current_action_check
                    
                    if command or expected: # Chỉ in ra nếu có lệnh hoặc kết quả
                        for n in current_node_names:
                            if any(skip.lower() in n.lower() for skip in skip_nodes):
                                continue
                            mop_data[sheet_key].append({
                                "Node": n,
                                "Action": action_to_use,
                                "Command": command,
                                "Expected_Result": expected
                            })

        # =========================================================
        # XỬ LÝ: EXECUTE
        # =========================================================
        df_exec = get_correct_dataframe(xls, 'Execute')
        if df_exec is not None:
            skip_actions_exec = [
                "Đăng nhập vào GatePro", "Chọn node mạng", "Chọn CR",
                "Nhập Account", "Nhập Password", "Cấu hình lưu log file"
            ]
            
            n_cols = find_all_cols(df_exec, ["node mạng", "node"])
            a_cols = find_all_cols(df_exec, ["mô tả hành động", "hành động", "mô tả"])
            c_cols = find_all_cols(df_exec, ["lệnh thực hiện"])
            e_cols = find_all_cols(df_exec, ["kết quả mong muốn"]) 
            
            n_col = n_cols[0] if n_cols else None
            a_col = a_cols[0] if a_cols else None
            c_col = c_cols[0] if c_cols else None
            e_col = e_cols[0] if e_cols else None
            
            rb_a_col = a_cols[1] if len(a_cols) > 1 else None 
            rb_c_col = c_cols[1] if len(c_cols) > 1 else None
            rb_e_col = e_cols[1] if len(e_cols) > 1 else None
            
            current_task_obj = None
            current_node_names = []
            current_node_objs = []
            
            # Biến nhớ Action cho Execute sheet
            current_action_main = None
            current_action_rb = None
            
            for index, row in df_exec.iterrows():
                raw_node = row.get(n_col, '') if n_col else ""
                node_changed = False
                
                if clean_text(raw_node):
                    current_node_names = split_nodes_to_list(raw_node)
                    node_changed = True
                    
                # Lấy dữ liệu Action thô
                raw_action_main = clean_text_or_none(row.get(a_col, '')) if a_col else None
                raw_action_rb = clean_text_or_none(row.get(rb_a_col, '')) if rb_a_col else None
                
                command = clean_text_or_none(row.get(c_col, '')) if c_col else None
                expected = clean_text_or_none(row.get(e_col, '')) if e_col else None
                
                rb_cmd = clean_text_or_none(row.get(rb_c_col, '')) if rb_c_col else None
                rb_exp = clean_text_or_none(row.get(rb_e_col, '')) if rb_e_col else None
                
                # Check rác theo Action (Dùng raw_action để check, tránh filter nhầm lệnh)
                safe_action_check = clean_text(raw_action_main)
                if any(skip.lower() in safe_action_check.lower() for skip in skip_actions_exec):
                    continue

                # KẾ THỪA ACTION MẠNH MẼ
                if raw_action_main:
                    current_action_main = raw_action_main
                if raw_action_rb:
                    current_action_rb = raw_action_rb
                    
                action_main_to_use = current_action_main
                action_rb_to_use = current_action_rb

                # Nhận diện Đầu việc (Task Name)
                if not raw_action_main and not command and not expected and not raw_action_rb and not rb_cmd and not rb_exp:
                    row_values = [clean_text(val) for val in row.values if not is_nan(val)]
                    if row_values and not row_values[0].isdigit():
                        task_name = row_values[0]
                        current_task_obj = {
                            "Task_Name": task_name,
                            "Nodes": []
                        }
                        mop_data["Execute"].append(current_task_obj)
                        current_node_objs = [] 
                        # Reset action khi sang task mới
                        current_action_main = None
                        current_action_rb = None
                        continue 
                
                if not command and not rb_cmd and not clean_text(raw_node) and not raw_action_main:
                    continue
                
                if current_task_obj is None:
                    current_task_obj = {"Task_Name": "General Task", "Nodes": []}
                    mop_data["Execute"].append(current_task_obj)

                # NẾU Node mạng thay đổi, tạo Block Node
                if node_changed or (not current_node_objs and current_node_names):
                    current_node_objs = []
                    for n in current_node_names:
                        new_node = {
                            "Node": n,
                            "Commands": [],
                            "Rollback_Commands": []
                        }
                        current_task_obj["Nodes"].append(new_node)
                        current_node_objs.append(new_node)

                # Append Lệnh và Rollback với Action đã được kế thừa
                for n_obj in current_node_objs:
                    if command or expected: # Chỉ append nếu có lệnh hoặc kết quả (tránh tạo dòng trắng)
                        n_obj["Commands"].append({
                            "Action": action_main_to_use,
                            "Command": command,
                            "Expected_Result": expected
                        })
                    if rb_cmd or rb_exp:
                        n_obj["Rollback_Commands"].append({
                            "Action": action_rb_to_use,
                            "Command": rb_cmd,
                            "Expected_Result": rb_exp
                        })

        # Xuất file JSON
        output_file = 'output_mop_2.json'
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(mop_data, f, ensure_ascii=False, indent=4)
        
        print(f"Hoàn thành! JSON với kế thừa Action đã được lưu vào: {output_file}")

    except Exception as e:
        print(f"Có lỗi xảy ra: {e}")

if __name__ == "__main__":
    file_name = "VNM.BO.DCN.CORE_LAYER.CIS.CONFIG VRF VXLAN SWITCH LEAF.MOP.xlsx"
    parse_mop_to_json(file_name)