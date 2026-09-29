"""Local-only CAB demonstration server, using the Python standard library."""
import argparse
import base64
import hashlib
import json
import mimetypes
import os
import re
import sqlite3
import tempfile
import threading
import uuid
import zipfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, quote
from xml.etree import ElementTree

from parser import MopError, parse_mop, safe_office
from providers import SCENARIOS, now, simulate
from bundles import load_bundle, bundle_findings, read_guide_docx
from canonical import build_snapshot, review_suggestions
from autocab_adapter import (
    AutoCABUnavailable, configured as autocab_configured, enqueue as enqueue_autocab,
    evaluate as evaluate_with_autocab, get_job as get_autocab_job,
)
from snapshot_store import save_snapshot
from review_store import initialize_review_store, read_review, append_review, ReviewConflict
from autocab_adapter import review_schema, validate_review

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(os.getenv("CAB_MOCK_DATA_DIR", str(HERE / "data")))
STATIC = HERE / "static"
LOCK = threading.Lock()
MAX_UPLOAD = 8_000_000


@contextmanager
def connect():
    db = sqlite3.connect(DATA / "cab.sqlite3", timeout=20)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    DATA.mkdir(exist_ok=True)
    (DATA / "uploads").mkdir(exist_ok=True)
    with connect() as db:
        initialize_review_store(db)
        db.executescript('''
        CREATE TABLE IF NOT EXISTS cr (id TEXT PRIMARY KEY, title TEXT NOT NULL,
          filename TEXT NOT NULL, path TEXT NOT NULL, origin TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS run (id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          payload TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS review (id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          file_hash TEXT NOT NULL, run_id TEXT, decision TEXT NOT NULL,
          note TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS review_advisory (review_id TEXT PRIMARY KEY,
          advisory_id TEXT, source_revision TEXT, snapshot_id TEXT);
        CREATE TABLE IF NOT EXISTS autocab_evaluation (id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          source_revision TEXT NOT NULL, parse_id TEXT NOT NULL, result_hash TEXT NOT NULL,
          payload TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cab_source_snapshot (snapshot_id TEXT PRIMARY KEY,
          cr_id TEXT NOT NULL, source_revision TEXT NOT NULL, parse_id TEXT NOT NULL,
          payload_hash TEXT NOT NULL, payload TEXT NOT NULL, captured_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_cab_snapshot_cr_revision
          ON cab_source_snapshot(cr_id, source_revision);
        CREATE TABLE IF NOT EXISTS autocab_job_ref (job_id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          snapshot_id TEXT NOT NULL, source_revision TEXT NOT NULL, status TEXT NOT NULL,
          payload TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cab_frozen_export (id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
          snapshot_id TEXT NOT NULL, review_revision INTEGER NOT NULL, payload TEXT NOT NULL,
          payload_hash TEXT NOT NULL, created_at TEXT NOT NULL);
        ''')
        existing = {r['name'] for r in db.execute('PRAGMA table_info(cr)')}
        for column, default in [('creator', ''), ('cab_user', ''), ('unit', ''), ('scope', 'IP'), ('cr_type', 'Normal'), ('status', 'Đang CAB'), ('bundle', '{}'), ('sync_error', ''), ('synced_at', '')]:
            if column not in existing:
                db.execute(f"ALTER TABLE cr ADD COLUMN {column} TEXT NOT NULL DEFAULT '{default}'")
        samples = [("CR-DEMO-001", "Bổ sung prefix MYTEL", "*MYTEL.xlsx"),
                   ("CR-DEMO-002", "Chuyển hệ thống IT lên Cloud", "Kich ban vipa.xlsx")]
        for cr_id, title, pattern in samples:
            path = next(ROOT.glob(pattern), None)
            if path:
                db.execute(
                    """INSERT INTO cr (id,title,filename,path,origin,created_at) VALUES (?,?,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET title=excluded.title,filename=excluded.filename,
                       path=excluded.path,origin=excluded.origin,sync_error=''""",
                    (cr_id, title, path.name, str(path.resolve()), "MOCK_GNOC", now()),
                )
        db.execute("UPDATE cr SET creator='Nguyễn Văn Nam (namnv80)', cab_user='Trần Minh An (cab.demo01)', unit='BOIP · TT VHKTTC' WHERE id='CR-DEMO-001' AND creator=''")
        db.execute("UPDATE cr SET creator='Nguyễn Văn Nam (namnv80)', cab_user='Lê Thu Hà (cab.demo02)', unit='BOIP · TT VHKTTC' WHERE id='CR-DEMO-002' AND creator=''")
    synchronize_folders()


def synchronize_folders():
    results = []
    with LOCK:
        folders = {p.name:p for p in ROOT.glob('CR_*') if p.is_dir() and not p.is_symlink() and re.fullmatch(r'CR_[A-Za-z0-9_]+',p.name)}
        for cr_id, folder in sorted(folders.items()):
            try:
                b = load_bundle(folder)
                m = b['metadata']
                mop_path = str(folder / b['mop']['filename'])
                stamp = now()
                with connect() as db:
                    old = db.execute('SELECT bundle FROM cr WHERE id=?',(cr_id,)).fetchone()
                    changed = not old or json.loads(old['bundle']).get('fingerprint') != b['fingerprint']
                    db.execute('''INSERT INTO cr (id,title,filename,path,origin,created_at,creator,cab_user,unit,scope,cr_type,status,bundle,synced_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                        title=excluded.title,filename=excluded.filename,path=excluded.path,origin=excluded.origin,
                        creator=excluded.creator,cab_user=excluded.cab_user,unit=excluded.unit,scope=excluded.scope,
                        cr_type=excluded.cr_type,status=excluded.status,bundle=excluded.bundle,sync_error='',synced_at=excluded.synced_at''',
                        (cr_id,m['title'],b['mop']['filename'],mop_path,'LOCAL_FOLDER',stamp,m.get('creator',''),m.get('cab_user',''),m.get('unit',''),m.get('scope','IP'),m.get('cr_type','Normal'),m.get('status','Chưa xác minh'),json.dumps(b,ensure_ascii=False),stamp))
                results.append({'id':cr_id,'status':'UPDATED' if changed else 'UNCHANGED'})
            except Exception as exc:
                message = str(exc)
                with connect() as db:
                    db.execute('UPDATE cr SET sync_error=? WHERE id=?',(message,cr_id))
                results.append({'id':cr_id,'status':'ERROR','error':message})
        with connect() as db:
            for r in db.execute("SELECT id FROM cr WHERE origin='LOCAL_FOLDER'").fetchall():
                if r['id'] not in folders:
                    db.execute('UPDATE cr SET sync_error=? WHERE id=?',('Thư mục nguồn không còn tồn tại.',r['id']))
                    results.append({'id':r['id'],'status':'ERROR','error':'Thư mục nguồn không còn tồn tại.'})
    return {'mode':'LOCAL_FOLDER','synced_at':now(),'results':results,'gnoc_connected':False}


def current_mop(cr):
    if cr['sync_error']:
        raise MopError('Lỗi đồng bộ nguồn: ' + cr['sync_error'])
    if cr['origin']=='LOCAL_FOLDER':
        # Re-read to reject old forms immediately, even before the next sync.
        b = load_bundle(ROOT / cr['id'])
        mop = b['mop']
        mop['mop_hash'] = mop['hash']
        mop['hash'] = b['fingerprint']
        mop['findings'] += bundle_findings(b)
        return mop, b
    return parse_mop(cr['path'], cr['filename'], occurrence_namespace=cr['id']), None


def get_cr(cr_id):
    with connect() as db:
        row = db.execute("SELECT * FROM cr WHERE id=?", (cr_id,)).fetchone()
    if row is None:
        raise KeyError("Không tìm thấy CR.")
    return dict(row)


def guide_data():
    guides = []
    for p in ROOT.glob("*GUIDE.docx"):
        guides.append(read_guide_docx(p) | {"association": "UNCONFIRMED",
                       "notice": "Tài liệu tham khảo trong thư mục. Chưa xác nhận guide này thuộc CR đang mở."})
    return guides


def detail(cr_id):
    cr = get_cr(cr_id)
    mop, bundle = current_mop(cr)
    if bundle:
        for key in ['title','creator','cab_user','unit','scope','cr_type','status']:
            cr[key] = bundle['metadata'].get(key,'')
    with connect() as db:
        runs = db.execute("SELECT id,payload,created_at FROM run WHERE cr_id=? ORDER BY created_at DESC", (cr_id,)).fetchall()
        reviews = [dict(r) for r in db.execute(
            """SELECT review.*, review_advisory.advisory_id,
                      review_advisory.source_revision, review_advisory.snapshot_id
               FROM review LEFT JOIN review_advisory ON review_advisory.review_id=review.id
               WHERE review.cr_id=? ORDER BY review.created_at DESC""",
            (cr_id,),
        )]
    history = []
    latest = None
    for row in runs:
        value = json.loads(row["payload"])
        history.append({"id": row["id"], "created_at": row["created_at"], "scenario_label": value["scenario_label"],
                        "counts": value["counts"], "stale": value["file_hash"] != mop["hash"]})
        if latest is None:
            latest = {**value, "id": row["id"], "stale": value["file_hash"] != mop["hash"]}
    cr.pop("path")
    cr.pop('bundle', None)
    mops = bundle['mops'] if bundle else [mop]
    guides = bundle['guides'] if bundle else guide_data()
    tests = bundle['tests'] if bundle else []
    attachments = bundle['attachments'] if bundle else []
    gnoc = bundle['metadata'] if bundle else None
    snapshot = build_snapshot(cr, mops, guides, tests, attachments, gnoc,
                              source_revision=bundle['fingerprint'] if bundle else mop['hash'])
    with connect() as db:
        snapshot = save_snapshot(db, snapshot)
        review_state = read_review(db, snapshot['snapshot_id'])
        advisory_row = db.execute(
            "SELECT payload FROM autocab_evaluation WHERE cr_id=? ORDER BY created_at DESC LIMIT 1", (cr_id,)
        ).fetchone()
    advisory = json.loads(advisory_row["payload"]) if advisory_row else None
    if advisory:
        advisory["stale"] = (advisory.get("source_revision") != snapshot["source_revision"]
                             or advisory.get('parse_id') != snapshot['parse_id']
                             or advisory.get('review_revision', 0) != review_state['revision'])
    return {"cr": cr, "mop": mop, "mops": mops, "latest": latest, "history": history, "reviews": reviews,
            "guides": guides, "tests": tests, "gnoc": gnoc, "attachments": attachments, "snapshot": snapshot,
            "autocab": {"configured": autocab_configured(), "latest": advisory, "review": review_state,
                        "suggestions": review_suggestions(snapshot)},
            "gnoc_documents": bundle['gnoc_documents'] if bundle else []}


def report(cr_id):
    d = detail(cr_id)
    lines = ["# Báo cáo thử nghiệm CAB", "", "**DEMO — KHÔNG PHẢI PHÊ DUYỆT CAB / KHÔNG CÓ DỮ LIỆU REALTIME**", "",
             f"CR giả lập: {cr_id} — {d['cr']['title']}", f"File thật: {d['mop']['filename']}",
             f"SHA-256: {d['mop']['hash']}", f"Xuất lúc: {now()}", "", "## Phát hiện từ file"]
    for f in d["mop"]["findings"]:
        lines.append(f"- [{f['severity']}] {f['title']} — {f['source']}, {f['node']}: {f['detail']}")
    if not d["mop"]["findings"]:
        lines.append("Chưa phát hiện trong phạm vi quy tắc hiện có; không đồng nghĩa hồ sơ đạt CAB.")
    advisory = d.get("autocab", {}).get("latest")
    lines += ["", "## AutoCAB advisor"]
    if advisory:
        lines.append(f"Advisory: {advisory['advisory_id']} | trạng thái={advisory['status']} | source revision={advisory['source_revision']} | stale={advisory.get('stale', False)}")
        lines.append("Đây là kết quả hỗ trợ thẩm định, không phải quyết định phê duyệt CAB.")
        for stage in advisory.get("stages", []):
            reasons = "; ".join(stage.get("reasons", []))
            lines.append(f"- Stage {stage['stage']}: {stage['status']}" + (f" — {reasons}" if reasons else ""))
        for finding in advisory.get("findings", []):
            if finding.get("origin") != "BO_RULE":
                refs = ", ".join(finding.get("evidence_refs", [])) or finding.get("step_uid") or "snapshot"
                lines.append(f"- [{finding['severity']}] {finding['origin']} / {finding['title']} — {refs}: {finding['detail']}")
    else:
        lines.append("Chưa có kết quả AutoCAB cho hồ sơ này.")
    lines += ["", "## Kết quả mô phỏng"]
    if d["latest"]:
        r = d["latest"]
        lines += [f"Lần chạy: {r['id']} | {r['created_at']} | {r['scenario_label']}", f"Khác phiên bản file hiện tại: {r['stale']}", r["message"]]
        for s in r["results"]:
            lines.append(f"- [{s['status']}] {s['node']} / {s['source']}: {s['command']} — {s['reason']}")
        lines += ["", "## IPMS và backup giả lập"]
        for m in r["metrics"]:
            lines.append(f"- {m['name']}: {m['status']}; CPU={m['cpu']}; MEM={m['memory']}; backup={m['backup']}; alarm={', '.join(m['alarms']) or 'Không có trong tình huống mẫu'}")
    else:
        lines.append("Chưa chạy giả lập.")
    lines += ["", "## Ghi nhận đánh giá tại máy"]
    for r in d["reviews"]:
        lines.append(f"- {r['created_at']} | {r['decision']} | file={r['file_hash']} | run={r['run_id']}: {r['note']}")
    if d['gnoc']:
        lines += ['', '## Thông tin GNOC từ tài liệu', f"Trạng thái nguồn: {d['cr']['status']}",
                  f"Nguồn: {d['gnoc'].get('source_document','Chưa xác minh')}",
                  f"Cách lấy: {d['gnoc'].get('extraction','Chưa trích xuất ảnh')}"]
        lines.extend('- '+n for n in d['gnoc'].get('notes',[]))
    lines += ['', '## Kế hoạch test dịch vụ từ file']
    for t in d['tests']:
        for c in t['cases']:
            lines += [f"- [{c['status']}] {c['service']}: {c['case']} ({c['source']})",
                      f"  Cách test: {c['method']}",f"  Mong muốn: {c['expected']}",f"  Thực tế: {c['actual'] or 'Chưa ghi nhận'}"]
    lines += ["", "Giới hạn: chưa kết nối GNOC/VIPA/IPMS/KMS; chưa đối chiếu LLD; không chạy lệnh mạng hoặc test dịch vụ. Các ghi nhận tại máy không thay thế phê duyệt GNOC."]
    return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    def send_bytes(self, data, content_type="application/json; charset=utf-8", status=200, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, value, status=200):
        self.send_bytes(json.dumps(value, ensure_ascii=False).encode("utf-8"), status=status)

    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

    def do_GET(self):
        if not self.valid_host():
            return self.send_json({"error": "Local host only"}, 403)
        try:
            path = urlparse(self.path).path
            if path == "/api/health":
                return self.send_json({"mode": "MOCK", "network_execution": False, "workspace": str(ROOT)})
            if path == '/api/autocab/review-schema':
                return self.send_json(review_schema())
            if path == "/api/crs":
                with connect() as db:
                    rows = db.execute("SELECT id,title,filename,origin,created_at,creator,cab_user,unit,scope,cr_type,status,sync_error,synced_at,bundle FROM cr ORDER BY CASE WHEN origin='LOCAL_FOLDER' THEN 0 ELSE 1 END,id").fetchall()
                values=[]
                for r in rows:
                    value=dict(r)
                    metadata=json.loads(value.pop('bundle')).get('metadata',{})
                    value.update({key:metadata.get(key,'') for key in ('start_at','end_at')})
                    values.append(value)
                return self.send_json(values)
            attachment_match = re.fullmatch(r'/api/crs/(CR_[A-Za-z0-9_]+)/attachments/([a-f0-9]+)',path)
            if attachment_match:
                cr = get_cr(attachment_match[1])
                _, b = current_mop(cr)
                a = next((a for a in b['attachments'] if a['id']==attachment_match[2]),None) if b else None
                if not a:
                    raise KeyError('Không tìm thấy file trong hồ sơ này.')
                data = (ROOT/cr['id']/a['filename']).read_bytes()
                if hashlib.sha256(data).hexdigest()!=a['sha256']:
                    return self.send_json({'error':'File đang thay đổi, hãy thử lại.'},409)
                return self.send_bytes(data,'application/octet-stream',extra={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(a['filename'])})
            review_export_match = re.fullmatch(r'/api/crs/([A-Za-z0-9_-]+)/autocab/review-export(?:/([a-f0-9]{32}))?', path)
            if review_export_match:
                cr_id, export_id = review_export_match.groups()
                if export_id:
                    with connect() as db:
                        row = db.execute('SELECT payload FROM cab_frozen_export WHERE id=? AND cr_id=?', (export_id, cr_id)).fetchone()
                    if row is None:
                        raise KeyError('Không tìm thấy bản export của CR này.')
                    payload = row['payload']
                else:
                    current = detail(cr_id)
                    export_id = uuid.uuid4().hex
                    advisory = current['autocab']['latest']
                    bundle = {'export_id': export_id, 'created_at': now(), 'snapshot': current['snapshot'],
                              'review': current['autocab']['review'],
                              'advisory': advisory if advisory and not advisory['stale'] else None,
                              'notice': 'Kết quả advisor cũ không được ghép vào bản review mới.'}
                    payload = json.dumps(bundle, ensure_ascii=False, sort_keys=True, indent=2)
                    with connect() as db:
                        db.execute('INSERT INTO cab_frozen_export VALUES (?,?,?,?,?,?,?)', (
                            export_id, cr_id, current['snapshot']['snapshot_id'], current['autocab']['review']['revision'],
                            payload, hashlib.sha256(payload.encode()).hexdigest(), bundle['created_at']))
                return self.send_bytes(payload.encode(), 'application/json; charset=utf-8',
                    extra={'Content-Disposition': f'attachment; filename="{cr_id}-review-{export_id}.json"'})
            advisory_export_match = re.fullmatch(r"/api/crs/([A-Za-z0-9_-]+)/autocab/export", path)
            if advisory_export_match:
                cr_id = advisory_export_match[1]
                current = detail(cr_id)
                advisory = current.get("autocab", {}).get("latest")
                if not advisory:
                    raise KeyError("CR chưa có kết quả AutoCAB để xuất.")
                return self.send_bytes(
                    json.dumps(advisory, ensure_ascii=False, indent=2).encode("utf-8"),
                    "application/json; charset=utf-8",
                    extra={"Content-Disposition": f'attachment; filename="{cr_id}-autocab.json"'},
                )
            advisory_job_match = re.fullmatch(
                r"/api/crs/([A-Za-z0-9_-]+)/autocab/jobs/(job-[A-Za-z0-9-]+)", path,
            )
            if advisory_job_match:
                cr_id, job_id = advisory_job_match.groups()
                with connect() as db:
                    ref = db.execute(
                        "SELECT * FROM autocab_job_ref WHERE job_id=? AND cr_id=?", (job_id, cr_id),
                    ).fetchone()
                if not ref:
                    raise KeyError("Không tìm thấy tác vụ AutoCAB của CR này.")
                job = get_autocab_job(job_id)
                current = detail(cr_id)
                result = job.get('advisory')
                if job.get('snapshot_id') != ref['snapshot_id']:
                    raise ValueError('Advisor trả job khác snapshot.')
                if result and (result.get('source_cr_id') != cr_id or result.get('snapshot_id') != ref['snapshot_id']):
                    raise ValueError('Kết quả advisor khác hồ sơ.')
                job["stale"] = (ref["source_revision"] != current["snapshot"]["source_revision"]
                                or ref['snapshot_id'] != current['snapshot']['snapshot_id']
                                or bool(result and result.get('review_revision', 0) != current['autocab']['review']['revision']))
                with connect() as db:
                    db.execute(
                        "UPDATE autocab_job_ref SET status=?,payload=?,updated_at=? WHERE job_id=?",
                        (job["status"], json.dumps(job, ensure_ascii=False), now(), job_id),
                    )
                    result = job.get("advisory")
                    if result:
                        db.execute(
                            "INSERT OR IGNORE INTO autocab_evaluation VALUES (?,?,?,?,?,?,?)",
                            (result["advisory_id"], cr_id, result["source_revision"], result["parse_id"],
                             result["result_hash"], json.dumps(result, ensure_ascii=False), result["created_at"]),
                        )
                return self.send_json(job)
            match = re.fullmatch(r"/api/crs/([A-Za-z0-9_-]+)(/report)?", path)
            if match:
                if match[2]:
                    return self.send_bytes(report(match[1]).encode("utf-8"), "text/markdown; charset=utf-8",
                                           extra={"Content-Disposition": f'attachment; filename="CAB-{match[1]}.md"'})
                return self.send_json(detail(match[1]))
            allowed = {"/": "index.html", "/app.js": "app.js", "/management.js": "management.js", "/bundle-ui.js": "bundle-ui.js", "/styles.css": "styles.css", "/review-ui.js": "review-ui.js", "/review.css": "review.css"}
            if path in allowed:
                file = STATIC / allowed[path]
                mime = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}[file.suffix]
                return self.send_bytes(file.read_bytes(), mime + "; charset=utf-8")
            self.send_json({"error": "Không tìm thấy."}, 404)
        except KeyError as exc:
            self.send_json({"error": str(exc)}, 404)
        except (MopError, ValueError) as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception:
            self.send_json({"error": "Không đọc được hồ sơ. Kiểm tra file nguồn và log server."}, 500)
            import traceback
            traceback.print_exc()

    def do_POST(self):
        if not self.valid_host() or self.headers.get("X-CAB-Demo") != "1":
            return self.send_json({"error": "Yêu cầu phải từ portal cục bộ."}, 403)
        if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"):
            return self.send_json({"error": "Origin không hợp lệ."}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 2 or length > 11_000_000:
                return self.send_json({"error": "Nội dung gửi lên quá lớn hoặc rỗng."}, 413)
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Yêu cầu JSON phải là một object.")
            path = urlparse(self.path).path
            if path == '/api/sync':
                return self.send_json(synchronize_folders())
            if path == "/api/import":
                name = str(body.get("filename", ""))
                if not name.lower().endswith(".xlsx") or len(name) > 220 or any(c in name for c in "/\\\r\n"):
                    raise ValueError("Chỉ hỗ trợ tên file .xlsx hợp lệ.")
                title = str(body.get("title", "")).strip()
                if not title or len(title) > 180:
                    raise ValueError("Tên CR cần có 1–180 ký tự.")
                content = base64.b64decode(body.get("content", ""), validate=True)
                if len(content) > MAX_UPLOAD:
                    raise ValueError("File tối đa 8 MB.")
                with tempfile.TemporaryDirectory() as td:
                    temp = Path(td) / "upload.xlsx"
                    temp.write_bytes(content)
                    try:
                        parse_mop(temp, name)
                    except Exception as exc:
                        raise ValueError("Không nhập được MOP: " + str(exc)) from exc
                cr_id = "CR-LOCAL-" + uuid.uuid4().hex[:10].upper()
                target = DATA / "uploads" / (cr_id + ".xlsx")
                target.write_bytes(content)
                with connect() as db:
                    fields = [str(body.get(k, '')).strip()[:180] for k in ('creator', 'cab_user', 'unit')]
                    db.execute("INSERT INTO cr (id,title,filename,path,origin,created_at,creator,cab_user,unit) VALUES (?,?,?,?,?,?,?,?,?)", (cr_id, title, name, str(target), "LOCAL_UPLOAD", now(), *fields))
                return self.send_json({"id": cr_id}, 201)
            autocab_match = re.fullmatch(r"/api/crs/([A-Za-z0-9_-]+)/autocab", path)
            if autocab_match:
                current = detail(autocab_match[1])
                snapshot = current["snapshot"]
                if body.get("source_revision") != snapshot["source_revision"]:
                    return self.send_json({"error": "Hồ sơ nguồn đã thay đổi. Tải lại CR trước khi phân tích."}, 409)
                result = evaluate_with_autocab(snapshot)
                with connect() as db:
                    db.execute(
                        "INSERT OR IGNORE INTO autocab_evaluation VALUES (?,?,?,?,?,?,?)",
                        (result["advisory_id"], autocab_match[1], result["source_revision"], result["parse_id"],
                         result["result_hash"], json.dumps(result, ensure_ascii=False), result["created_at"]),
                    )
                return self.send_json(result, 201)
            correction_match = re.fullmatch(r'/api/crs/([A-Za-z0-9_-]+)/autocab/corrections', path)
            if correction_match:
                current = detail(correction_match[1])
                if body.get('snapshot_id') != current['snapshot']['snapshot_id']:
                    return self.send_json({'error': 'Phiên bản hồ sơ đã thay đổi.'}, 409)
                if body.get('kind') in ('FIELD_CONFIRM', 'TOPOLOGY_IMPORT'):
                    body['value'] = validate_review(body)
                    # Validation can wait on another service. Re-read the source
                    # before attaching the confirmed value to its snapshot.
                    current = detail(correction_match[1])
                    if body.get('snapshot_id') != current['snapshot']['snapshot_id']:
                        return self.send_json({'error': 'Hồ sơ thay đổi trong lúc kiểm tra dữ liệu. Tải lại CR.'}, 409)
                with connect() as db:
                    result = append_review(db, current['snapshot'],
                        expected_revision=body.get('expected_revision'), actor=body.get('actor'),
                        reason=body.get('reason'), kind=body.get('kind'), target=body.get('target'),
                        value=body.get('value'), advisory=current['autocab']['latest'])
                return self.send_json(result, 201)
            autocab_job_match = re.fullmatch(r"/api/crs/([A-Za-z0-9_-]+)/autocab/jobs", path)
            if autocab_job_match:
                current = detail(autocab_job_match[1])
                snapshot = current["snapshot"]
                if body.get("source_revision") != snapshot["source_revision"]:
                    return self.send_json({"error": "Hồ sơ nguồn đã thay đổi. Tải lại CR trước khi phân tích."}, 409)
                job = enqueue_autocab(snapshot, current['autocab']['review'])
                stamp = now()
                with connect() as db:
                    db.execute(
                        """INSERT INTO autocab_job_ref
                           (job_id,cr_id,snapshot_id,source_revision,status,payload,created_at,updated_at)
                           VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET
                           status=excluded.status,payload=excluded.payload,updated_at=excluded.updated_at""",
                        (job["job_id"], autocab_job_match[1], snapshot["snapshot_id"], snapshot["source_revision"],
                         job["status"], json.dumps(job, ensure_ascii=False), stamp, stamp),
                    )
                return self.send_json(job, 202 if job["status"] in {"QUEUED", "RUNNING"} else 200)
            match = re.fullmatch(r"/api/crs/([A-Za-z0-9_-]+)/(simulate|review)", path)
            if not match:
                return self.send_json({"error": "Không tìm thấy."}, 404)
            cr = get_cr(match[1])
            mop, _ = current_mop(cr)
            if body.get("file_hash") != mop["hash"]:
                return self.send_json({"error": "File nguồn đã thay đổi. Tải lại hồ sơ trước khi tiếp tục."}, 409)
            with LOCK:
                if match[2] == "simulate":
                    scenario = body.get("scenario", "normal")
                    if scenario not in SCENARIOS:
                        raise ValueError("Tình huống không hợp lệ.")
                    result = simulate(mop, scenario)
                    run_id = uuid.uuid4().hex
                    with connect() as db:
                        db.execute("INSERT INTO run VALUES (?,?,?,?)", (run_id, cr["id"], json.dumps(result, ensure_ascii=False), result["created_at"]))
                    return self.send_json({"id": run_id})
                decision = body.get("decision")
                note = str(body.get("note", "")).strip()
                if decision not in ["NEEDS_UPDATE", "REVIEWED_DEMO"] or not 3 <= len(note) <= 4000:
                    raise ValueError("Chọn kết quả và nhập nhận xét từ 3 đến 4.000 ký tự.")
                with connect() as db:
                    latest = db.execute("SELECT id FROM run WHERE cr_id=? ORDER BY created_at DESC LIMIT 1", (cr["id"],)).fetchone()
                    run_id = latest["id"] if latest else None
                    if body.get("run_id") != run_id:
                        return self.send_json({"error": "Có lần chạy mới. Tải lại hồ sơ trước khi ghi nhận."}, 409)
                    advisory_id = body.get("advisory_id") or None
                    source_revision = body.get("source_revision") or None
                    if source_revision:
                        current = detail(cr["id"])
                        if source_revision != current["snapshot"]["source_revision"]:
                            return self.send_json({"error": "Hồ sơ nguồn đã thay đổi. Tải lại trước khi ghi nhận."}, 409)
                        latest_advisory = current.get("autocab", {}).get("latest")
                        if advisory_id and (not latest_advisory or latest_advisory.get("advisory_id") != advisory_id or latest_advisory.get('stale')):
                            return self.send_json({"error": "Kết quả AutoCAB đã thay đổi. Tải lại trước khi ghi nhận."}, 409)
                    review_id = uuid.uuid4().hex
                    db.execute(
                        "INSERT INTO review (id,cr_id,file_hash,run_id,decision,note,created_at) VALUES (?,?,?,?,?,?,?)",
                        (review_id, cr["id"], mop["hash"], run_id, decision, note, now()),
                    )
                    if advisory_id or source_revision:
                        db.execute(
                            "INSERT INTO review_advisory (review_id,advisory_id,source_revision,snapshot_id) VALUES (?,?,?,?)",
                            (review_id, advisory_id, source_revision,
                             current["snapshot"]["snapshot_id"] if source_revision else None),
                        )
                self.send_json({"saved": True, "gnoc_updated": False})
        except KeyError as exc:
            self.send_json({"error": str(exc)}, 404)
        except AutoCABUnavailable as exc:
            self.send_json({"error": str(exc)}, 503)
        except ReviewConflict as exc:
            self.send_json({'error': str(exc)}, 409)
        except (ValueError, TypeError) as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception:
            self.send_json({"error": "Không xử lý được yêu cầu. Kiểm tra log server."}, 500)
            import traceback
            traceback.print_exc()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    initialize()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"CAB Mock Portal: http://127.0.0.1:{args.port} — local only", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
