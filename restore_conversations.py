#!/usr/bin/env python3
import sqlite3
import glob
import json
import os
import base64

def encode_varint(val):
    res = bytearray()
    while True:
        b = val & 0x7f
        val >>= 7
        if val:
            res.append(b | 0x80)
        else:
            res.append(b)
            break
    return bytes(res)

def encode_field(fn, wt, val):
    tag = (fn << 3) | wt
    hdr = encode_varint(tag)
    if wt == 0:
        return hdr + encode_varint(val)
    elif wt == 2:
        return hdr + encode_varint(len(val)) + val
    raise ValueError('unsupported')

def read_varint(stream, i):
    val = 0
    shift = 0
    while True:
        b = stream[i]
        i += 1
        val |= (b & 0x7f) << shift
        if not (b & 0x80):
            break
        shift += 7
    return val, i

def parse_msg(data):
    fields = []
    i = 0
    while i < len(data):
        tag, i = read_varint(data, i)
        fn = tag >> 3
        wt = tag & 0x7
        if wt == 0:
            val, i = read_varint(data, i)
        elif wt == 2:
            l, i = read_varint(data, i)
            val = data[i:i+l]
            i += l
        else:
            raise ValueError(f'unsupported wt {wt}')
        fields.append((fn, wt, val))
    return fields

def get_f17_from_blob(blob):
    i = 0
    f17_end = 0
    while i < len(blob):
        tag, i = read_varint(blob, i)
        fn = tag >> 3
        wt = tag & 0x7
        if wt == 0:
            val, i = read_varint(blob, i)
        elif wt == 2:
            l, i = read_varint(blob, i)
            val = blob[i:i+l]
            i += l
        else:
            break
        if fn != 15:
            f17_end = i
        else:
            break
    return blob[:f17_end]

def make_timestamp(dt_seconds, nanos=0):
    return encode_field(1, 0, dt_seconds) + encode_field(2, 0, nanos)

def restore():
    db_paths = [
        '/home/tu/.config/Antigravity IDE/User/globalStorage/state.vscdb',
        '/home/tu/.config/Antigravity IDE/User/globalStorage/state.vscdb.backup'
    ]

    TITLES = {
        '077ecd14-d98e-4409-a0d8-da514511e0b6': 'Phân tích và thống kê file backup_data.xml',
        '410c8299-1958-4b88-89d7-b6f055b56406': 'Xây dựng Checklist CAB triển khai hệ thống',
        '13712c5d-66e1-4b25-8d33-1d6d7b36a58d': 'Cài đặt MobilitySuiteAgent trên Ubuntu 22.04',
        '72e7677c-2386-4c92-b599-4ca835607ea1': 'Deterministic Impact Analysis Engine',
        'fedad649-62e8-4b51-b694-fbbadf749b15': 'Hướng Dẫn Email Tìm Giảng Viên',
        '79b255cc-a0fe-4d0f-9058-85288407763b': 'Khôi phục cuộc trò chuyện gần đây sau khi sập máy',
    }

    primary_db = db_paths[0]
    conn = sqlite3.connect(primary_db)
    row = conn.execute('SELECT value FROM ItemTable WHERE key = ?', ('antigravityUnifiedStateSync.trajectorySummaries',)).fetchone()
    conn.close()

    existing_entries = {}
    if row and row[0]:
        try:
            top = parse_msg(base64.b64decode(row[0]))
            for fn, wt, entry_bytes in top:
                entry = parse_msg(entry_bytes)
                cid = [v for f, w, v in entry if f == 1][0].decode('latin1')
                existing_entries[cid] = entry_bytes
        except Exception as e:
            print('Error parsing existing summaries:', e)

    conv_files = glob.glob('/home/tu/.gemini/antigravity-ide/conversations/*.db')
    conv_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)

    all_entries = []
    for db_file in conv_files:
        cid = os.path.basename(db_file).replace('.db', '')
        if cid in existing_entries:
            print(f'Preserving existing entry for {cid}')
            all_entries.append(existing_entries[cid])
            continue
        
        try:
            c_conn = sqlite3.connect(db_file)
            tid_row = c_conn.execute('SELECT trajectory_id FROM trajectory_meta').fetchone()
            if not tid_row:
                c_conn.close()
                continue
            tid = tid_row[0]
            step_count = c_conn.execute('SELECT count(*) FROM steps').fetchone()[0]
            blob_row = c_conn.execute('SELECT data FROM trajectory_metadata_blob WHERE id = "main"').fetchone()
            c_conn.close()
            
            if not blob_row:
                continue
            blob = blob_row[0]
            blob_fields = parse_msg(blob)
            workspace_info = [v for fn, wt, v in blob_fields if fn == 1][0]
            created_ts = [v for fn, wt, v in blob_fields if fn == 2][0]
            f17 = get_f17_from_blob(blob)
            
            mtime = int(os.path.getmtime(db_file))
            last_ts = make_timestamp(mtime)
            title = TITLES.get(cid, f'Cuộc trò chuyện {cid[:8]}')
            
            msg = bytearray()
            msg.extend(encode_field(1, 2, title.encode('utf-8')))
            msg.extend(encode_field(2, 0, step_count))
            msg.extend(encode_field(3, 2, last_ts))
            msg.extend(encode_field(4, 2, tid.encode('utf-8')))
            msg.extend(encode_field(5, 0, 1))
            msg.extend(encode_field(7, 2, created_ts))
            msg.extend(encode_field(9, 2, workspace_info))
            msg.extend(encode_field(10, 2, last_ts))
            msg.extend(encode_field(15, 2, b''))
            msg.extend(encode_field(16, 0, 0))
            msg.extend(encode_field(17, 2, f17))
            msg.extend(encode_field(22, 0, 4))
            
            raw_summary = bytes(msg)
            b64_summary = base64.b64encode(raw_summary).decode('ascii')
            row_proto = encode_field(1, 2, b64_summary.encode('ascii'))
            entry_proto = encode_field(1, 2, cid.encode('ascii')) + encode_field(2, 2, row_proto)
            all_entries.append(entry_proto)
            print(f'Successfully built entry for {cid}: "{title}"')
        except Exception as e:
            print(f'Failed to build entry for {cid}:', e)

    top_bytes = bytearray()
    for entry_proto in all_entries:
        top_bytes.extend(encode_field(1, 2, entry_proto))

    final_b64 = base64.b64encode(bytes(top_bytes)).decode('ascii')

    for target_db in db_paths:
        if not os.path.exists(target_db):
            continue
        try:
            conn = sqlite3.connect(target_db)
            conn.execute('''
                INSERT INTO ItemTable(key, value) VALUES(?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
            ''', ('antigravityUnifiedStateSync.trajectorySummaries', final_b64))
            conn.commit()
            conn.close()
            print(f'Updated {target_db} successfully!')
        except Exception as e:
            print(f'Error updating {target_db}:', e)

if __name__ == '__main__':
    restore()
