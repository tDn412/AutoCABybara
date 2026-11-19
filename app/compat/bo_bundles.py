"""A filesystem GNOC adapter. Office data is read, never executed.

Screenshot-only metadata is a hash-bound, manually transcribed fixture, not OCR.
Unknown/changed screenshots remain UNKNOWN until a reviewed mapping is supplied.
"""
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from openpyxl import load_workbook
from app.compat import gnoc_source
from app.compat.bo_parser import MopError, mop_sheet_keys, parse_mop, safe_office, stable_uid, txt
from app.text import msg, term, terms

FIXTURES = Path(__file__).parent / 'fixtures' / 'gnoc_snapshots.json'
DOC_NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
TESSERACT = next((candidate for candidate in (shutil.which('tesseract'), r'C:\\Program Files\\Tesseract-OCR\\tesseract.exe') if candidate and Path(candidate).exists()), None)
OCR_CACHE = Path(__file__).parent / 'data' / 'ocr_cache'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


GUIDE_COLUMNS = dict(zip(
    ('cac buoc thuc hien', 'dich vu anh huong', 'kpi kiem tra', 'test case', 'nhan su cross-check tai don vi', 'ldp phe duyet'),
    terms('parsers.manual_contract.guide_field_labels'),
))


def normalized(value):
    value = unicodedata.normalize('NFD', value or '').replace(term('compat.bo_bundles.dd_char'), 'd').replace(term('compat.bo_bundles.DD_char'), 'D')
    return ''.join(char for char in value if not unicodedata.combining(char)).lower().strip()


def parse_guide_fields(tables):
    fields = {label: [] for label in GUIDE_COLUMNS.values()}
    for table_index, table in enumerate(tables, 1):
        for row_index, row in enumerate(table):
            for col, header in enumerate(row):
                label = GUIDE_COLUMNS.get(normalized(header))
                if not label:
                    continue
                for value_row, data in enumerate(table[row_index + 1:], row_index + 2):
                    if col < len(data) and data[col].strip():
                        fields[label].append({
                            'value': data[col].strip(),
                            'source': f'Table {table_index}!R{value_row}C{col + 1}',
                        })
    result = []
    for label, occurrences in fields.items():
        unique = list(dict.fromkeys(item['value'] for item in occurrences))
        result.append({
            'label': label, 'value': '\n\n'.join(unique),
            'state': 'UNKNOWN' if not unique else 'EXTRACTED' if len(unique) == 1 else 'CONFLICTING',
            'occurrences': occurrences,
            'source_refs': [item['source'] for item in occurrences],
        })
    return result


def read_docx(path, occurrence_namespace=None):
    safe_office(path)
    file_hash = sha(path)
    artifact_uid = 'artifact-' + stable_uid(occurrence_namespace or 'standalone', path.name, file_hash)
    cache_file = OCR_CACHE / (file_hash + '.txt')
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('word/document.xml'))
        paragraphs = [''.join(t.text or '' for t in p.findall('.//w:t', DOC_NS)) for p in root.findall('.//w:p', DOC_NS)]
        tables = []
        for table in root.findall('.//w:tbl', DOC_NS):
            tables.append([['\n'.join(''.join(t.text or '' for t in p.findall('.//w:t', DOC_NS)) for p in c.findall('.//w:p', DOC_NS)) for c in r.findall('w:tc', DOC_NS)] for r in table.findall('w:tr', DOC_NS)])
        images = [i for i in z.namelist() if i.startswith('word/media/') and i.lower().endswith(('.png', '.jpg', '.jpeg'))]
        ocr_text = cache_file.read_text(encoding='utf-8') if cache_file.exists() else ''
        if TESSERACT and images and not ocr_text:
            chunks = []
            with tempfile.TemporaryDirectory(prefix='cab-gnoc-ocr-') as directory:
                for index, image in enumerate(images, 1):
                    target = Path(directory) / f'image-{index}{Path(image).suffix}'
                    target.write_bytes(z.read(image))
                    result = subprocess.run([TESSERACT, str(target), 'stdout', '-l', 'eng', '--psm', '6'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
                    if result.returncode == 0 and result.stdout.strip():
                        chunks.append(msg('compat.bo_bundles.ocr_image_chunk', index=index, text=result.stdout.strip()))
            ocr_text = '\n\n'.join(chunks)
            if ocr_text:
                OCR_CACHE.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(ocr_text, encoding='utf-8')
    return {'filename': path.name, 'artifact_uid': artifact_uid,
            'text': '\n'.join(paragraph for paragraph in paragraphs if paragraph),
            'tables': tables, 'image_count': len(images), 'ocr_text': ocr_text,
            'ocr_engine': 'LOCAL_TESSERACT' if TESSERACT else 'UNAVAILABLE', 'origin': 'FILE'}


def read_guide_docx(path, occurrence_namespace=None):
    from app.parsers.manual_package import parse_document
    return parse_document(path, "GUIDE", occurrence_namespace)


def is_mop_workbook(path):
    """Recognize MOPs by the required sheet structure, never by filename."""
    safe_office(path)
    workbook = load_workbook(path, read_only=True, data_only=False)
    try:
        names = mop_sheet_keys(workbook.sheetnames)
    finally:
        workbook.close()
    required = {'check before change', 'execute', 'check after change'}
    return required.issubset(names)


def merge_mops(mops):
    """Keep each parsed scenario and expose a read-only combined view for CAB checks."""
    combined = dict(mops[0])
    combined['filename'] = msg('compat.bo_bundles.merged_mop_label', count=len(mops)) if len(mops) > 1 else mops[0]['filename']
    combined['mop_code'] = msg('compat.bo_bundles.merged_mop_label', count=len(mops)) if len(mops) > 1 else mops[0]['mop_code']
    combined['nodes'] = list({(node['name'], node.get('ip', '')): node for mop in mops for node in mop['nodes']}.values())
    combined['steps'] = [step for mop in mops for step in mop['steps']]
    combined['tasks'] = [task for mop in mops for task in mop.get('tasks', [])]
    combined['findings'] = [finding for mop in mops for finding in mop['findings']]
    combined['sheets'] = sorted({sheet for mop in mops for sheet in mop.get('sheets', [])})
    combined['scenario_count'] = len(mops)
    return combined


def parse_tests(path, occurrence_namespace=None):
    from app.parsers.manual_package import parse_document, test_view
    from app.intake.classifier import classify_artifact
    classification = classify_artifact(Path(path).name, Path(path).read_bytes())
    if classification.purpose not in {"CHECKLIST", "FORM_TEST"} or classification.support != "READY":
        return {"filename": Path(path).name, "artifact_uid": "artifact-" + stable_uid(occurrence_namespace or "standalone", Path(path).name, sha(path)),
                "cases": [], "warnings": classification.reasons, "origin": "FILE"}
    return test_view(parse_document(path, classification.purpose, occurrence_namespace))


def bundle_role(path):
    """Role of one Office file inside a CR folder. Shared by load_bundle and the import preview."""
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
        return 'mop' if is_mop_workbook(path) else 'test'
    return 'guide' if 'guide' in path.name.lower() else 'gnoc'


CR_META_FILE = 'cr_meta.json'
CR_META_FIELDS = ('title', 'creator', 'cab_user', 'unit', 'scope', 'cr_type')


def load_bundle(folder):
    folder = Path(folder)
    if not re.fullmatch(r'CR_[A-Za-z0-9_]+', folder.name):
        raise MopError(msg('compat.bo_bundles.invalid_folder_name'))
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in ('.xlsx','.docx') and not p.name.startswith('~$'))
    if not files:
        raise MopError(msg('compat.bo_bundles.folder_missing_office_docs'))
    for p in files:
        if p.is_symlink() or p.resolve().parent != folder.resolve() or p.stat().st_size > 8_000_000:
            raise MopError(msg('compat.bo_bundles.file_out_of_scope_or_too_large'))
    from app.parsers.manual_package import parse_document, reconcile
    attachments, mops, tests, guides, infos = [], [], [], [], []
    documents = []
    for p in files:
        role = bundle_role(p)
        attachment = {'id': hashlib.sha256(p.name.encode()).hexdigest()[:16], 'filename': p.name, 'role':role, 'sha256':sha(p), 'size':p.stat().st_size}
        attachment['url'] = f'/api/crs/{folder.name}/attachments/{attachment["id"]}'
        attachments.append(attachment)
        if role=='mop':
            document = parse_document(p, "MOP", folder.name)
            documents.append(document)
            mops.append(document["mop"] | {"document": document})
        elif role=='test':
            test = parse_tests(p, occurrence_namespace=folder.name)
            tests.append(test)
            if "purpose" in test:
                documents.append(test)
        elif role=='guide':
            guides.append(read_guide_docx(p, folder.name) | {'association':'SAME_CR_FOLDER', 'notice': msg('compat.bo_bundles.guide_same_folder_notice')})
        else:
            infos.append(read_docx(p, folder.name) | {'sha256':attachment['sha256'], 'url':attachment['url']})
    documents.extend(guides)
    if not mops:
        raise MopError(msg('compat.bo_bundles.mop_not_found'))
    record = gnoc_source.fetch_cr(folder.name)
    if record is not None:
        # GNOC is the system of record for CR metadata; local screenshots and BO-entered values do not override it.
        metadata = record | {'provenance': 'GNOC_API', 'notes': [], 'source_document': ''}
    else:
        fixtures = json.loads(FIXTURES.read_text(encoding='utf-8'))
        fixture = fixtures.get(folder.name)
        matched = fixture and any(d['sha256']==fixture['document_sha256'] for d in infos)
        metadata = dict(fixture) if matched else {'title':mops[0]['mop_code'], 'creator':'', 'cab_user':'', 'unit':'', 'scope':'IP', 'cr_type':'Normal', 'status': msg('compat.bo_bundles.status_unverified'), 'nodes':[], 'workorders':[], 'notes':[msg('compat.bo_bundles.note_no_matching_screenshot')]}
        metadata['provenance'] = 'SCREENSHOT_TRANSCRIPTION' if matched else 'UNVERIFIED'
        meta_file = folder / CR_META_FILE
        if meta_file.is_file():
            # BO-entered values (browser import) win over fixtures/derived defaults, but only when non-empty.
            entered = json.loads(meta_file.read_text(encoding='utf-8'))
            metadata.update({k: entered[k] for k in CR_META_FIELDS if str(entered.get(k, '')).strip()})
            metadata['provenance'] = 'BO_ENTERED'
        metadata['source_document'] = next((d['filename'] for d in infos if matched and d['sha256']==fixture['document_sha256']), '')
    fingerprint = hashlib.sha256(json.dumps({'files':attachments,'metadata':metadata},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return {'id':folder.name, 'fingerprint':fingerprint, 'metadata':metadata, 'attachments':attachments,
            'mop':merge_mops(mops), 'mops':mops, 'tests':tests, 'guides':guides, 'gnoc_documents':infos,
            'mode':'LOCAL_FOLDER', 'folder':folder.name, 'documents': documents, 'cross_checks': reconcile(documents)}


def bundle_findings(bundle):
    findings=[]
    def add(code,title,detail,source=msg('compat.bo_bundles.default_source_cr_record'),severity='MEDIUM'):
        findings.append({'id':f'{code}-{len(findings)}','code':code,'severity':severity,'title':title,'detail':detail,'source':source,'node': msg('compat.bo_parser.finding_whole_package'),'origin':'FILE'})
    for document in bundle.get('documents', []):
        if document.get('purpose') == 'GUIDE':
            for finding in document.get('findings', []):
                add(finding['code'], msg('compat.bo_bundles.finding_guide_content_review_title'), finding['detail'], document['filename'] + '::' + finding['source'], finding['severity'])
    for finding in bundle.get('cross_checks', []):
        add(finding['code'], msg('compat.bo_bundles.finding_crosscheck_review_title'), finding['detail'], finding['source'], finding['severity'])
    for note in bundle['metadata'].get('notes',[]):
        add('SOURCE_LIMITATION', msg('compat.bo_bundles.finding_source_limitation_title'),note,bundle['metadata'].get('source_document') or msg('compat.bo_bundles.default_source_gnoc_document'))
    if not bundle['guides']:add('MISSING_GUIDE', msg('compat.bo_bundles.finding_missing_guide_title'), msg('compat.bo_bundles.finding_missing_guide_detail'))
    if not bundle['tests']:add('MISSING_TEST', msg('compat.bo_bundles.finding_missing_test_title'), msg('compat.bo_bundles.finding_missing_test_detail'))
    for t in bundle['tests']:
        for warning in t['warnings']:add('TEST_SCHEMA_UNKNOWN', msg('compat.bo_bundles.finding_test_schema_unknown_title'),warning,t['filename'])
        missing=[c for c in t['cases'] if c['missing_fields']]
        for c in missing:add('TEST_INCOMPLETE', msg('compat.bo_bundles.finding_test_incomplete_title'),', '.join(c['missing_fields']),c['source'])
        not_run=sum(c['status']=='NOT_RUN' for c in t['cases'])
        if not_run:add('TEST_NOT_RUN', msg('compat.bo_bundles.finding_test_not_run_title'), msg('compat.bo_bundles.finding_test_not_run_detail', not_run=not_run, total=len(t['cases'])),t['filename'],'INFO')
    if bundle['metadata']['provenance'] in ('SCREENSHOT_TRANSCRIPTION', 'GNOC_API'):
        from_api = bundle['metadata']['provenance'] == 'GNOC_API'
        known_ips={n['ip'] for n in bundle['mop']['nodes'] if n.get('ip')}
        known_names={n['name'] for n in bundle['mop']['nodes']}
        for node in bundle['metadata'].get('nodes',[]):
            in_mop = node['ip'] in known_ips if node.get('ip') else False
            in_mop = in_mop or node['name'] in known_names
            if not in_mop:
                where = msg('compat.bo_bundles.where_gnoc_node_list') if from_api else msg('compat.bo_bundles.where_gnoc_screenshot')
                add('GNOC_NODE_NOT_IN_MOP', msg('compat.bo_bundles.finding_gnoc_node_not_in_mop_title'), msg('compat.bo_bundles.finding_gnoc_node_not_in_mop_detail', name=node["name"], ip=node["ip"], where=where), msg('compat.bo_bundles.source_gnoc_node_impact') if from_api else msg('compat.bo_bundles.source_gnoc_image3_node'))
    return findings
