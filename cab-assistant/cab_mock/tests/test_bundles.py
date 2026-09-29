import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bundles
import server

ROOT=Path(__file__).resolve().parents[2]
A='CR_NORMAL_IP_20025594869'
B='CR_NORMAL_IP_20025640213'
C='CR_NORMAL_IP_20025582034'


class BundleTests(unittest.TestCase):
    def test_files_are_bound_to_the_correct_cr(self):
        a,b=[bundles.load_bundle(ROOT/x) for x in (A,B)]
        self.assertEqual(len(a['mop']['nodes']),10)
        self.assertEqual(len(b['mop']['nodes']),4)
        self.assertEqual(len(a['tests'][0]['cases']),2)
        self.assertEqual(len(b['tests'][0]['cases']),3)
        self.assertIn('MYTEL','\n'.join(f['value'] for f in a['guides'][0]['guide_fields']))
        self.assertIn('SMPPGW','\n'.join(f['value'] for f in b['guides'][0]['guide_fields']))
        self.assertTrue(all(c['status']=='NOT_RUN' for x in (a,b) for t in x['tests'] for c in t['cases']))
        self.assertEqual(b['tests'][0]['cases'][0]['expected'],'OK')
        self.assertEqual(b['tests'][0]['cases'][0]['actual'],'')
        self.assertTrue(a['tests'][0]['cases'][0]['uid'].startswith('test-'))
        self.assertEqual(a['tests'][0]['cases'][0]['actual_state'],'UNKNOWN')
        self.assertTrue(a['guides'][0]['artifact_uid'].startswith('artifact-'))

    def test_guide_fields_preserve_conflicting_occurrences(self):
        fields = bundles.parse_guide_fields([
            [['Các bước thực hiện'], ['Bước A']],
            [['Các bước thực hiện'], ['Bước B']],
        ])
        field = next(item for item in fields if item['label'] == 'Các bước thực hiện')
        self.assertEqual(field['state'], 'CONFLICTING')
        self.assertEqual([item['value'] for item in field['occurrences']], ['Bước A', 'Bước B'])
        self.assertEqual(field['source_refs'], ['Table 1!R2C1', 'Table 2!R2C1'])

    def test_screenshot_metadata_does_not_invent_cab_or_wrong_workorder(self):
        a,b=[bundles.load_bundle(ROOT/x) for x in (A,B)]
        for x in (a,b):
            self.assertEqual(x['metadata']['status'],'Đóng')
            self.assertEqual(x['metadata']['cab_user'],'')
            self.assertEqual(x['metadata']['provenance'],'SCREENSHOT_TRANSCRIPTION')
        self.assertEqual(len(a['metadata']['workorders']),1)
        self.assertEqual(b['metadata']['workorders'],[])
        self.assertEqual(a['metadata']['source_node_count'],11)
        self.assertEqual(len(a['metadata']['nodes']),10)

    def test_changed_screenshot_mapping_is_not_reused(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'fixtures.json'
            fixtures=json.loads(bundles.FIXTURES.read_text(encoding='utf-8'))
            fixtures[B]['document_sha256']='changed'
            path.write_text(json.dumps(fixtures),encoding='utf-8')
            with patch.object(bundles,'FIXTURES',path):
                b=bundles.load_bundle(ROOT/B)
            self.assertEqual(b['metadata']['provenance'],'UNVERIFIED')
            self.assertEqual(b['metadata']['status'],'Chưa xác minh')
            self.assertEqual(b['metadata']['creator'],'')

    def test_bundle_fingerprint_covers_metadata_and_all_files(self):
        original=bundles.load_bundle(ROOT/B)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'fixtures.json'
            fixtures=json.loads(bundles.FIXTURES.read_text(encoding='utf-8'))
            fixtures[B]['notes'].append('Thông tin đã được rà soát thêm.')
            path.write_text(json.dumps(fixtures),encoding='utf-8')
            with patch.object(bundles,'FIXTURES',path):updated=bundles.load_bundle(ROOT/B)
            self.assertNotEqual(original['fingerprint'],updated['fingerprint'])
            self.assertEqual(len(original['attachments']),4)

    def test_vietnamese_sheet_names_and_formatted_empty_columns_are_supported(self):
        bundle = bundles.load_bundle(ROOT / C)
        self.assertEqual(bundle['mop']['filename'], '122048229_VNM.BO.DC_INTRANET.SW.CIS.Configuring network DBSale.MOP.xlsx')
        self.assertGreater(len(bundle['mop']['nodes']), 0)
        self.assertGreater(len(bundle['mop']['steps']), 0)
        self.assertEqual(len(bundle['tests']), 1)

    def test_sync_idempotent_and_history_preserved(self):
        with tempfile.TemporaryDirectory() as td,patch.object(server,'DATA',Path(td)):
            server.initialize()
            first=server.detail(B)
            self.assertEqual(first['cr']['status'],'Đóng')
            self.assertEqual(len(first['tests'][0]['cases']),3)
            with server.connect() as db:
                db.execute('INSERT INTO review VALUES (?,?,?,?,?,?,?)',('test',B,first['mop']['hash'],None,'NEEDS_UPDATE','Giữ nguyên nhận xét','2026-09-19'))
            second=server.synchronize_folders()
            self.assertTrue(all(r['status']=='UNCHANGED' for r in second['results'] if r['id'] in (A,B)))
            self.assertEqual(len(server.detail(B)['reviews']),1)
            with server.connect() as db:
                # Source folders without a complete MOP are intentionally not
                # imported; synchronize_folders is the authoritative list.
                expected_local_crs = sum(result['status'] != 'ERROR' for result in second['results'])
                self.assertEqual(db.execute("SELECT count(*) FROM cr WHERE origin='LOCAL_FOLDER'").fetchone()[0], expected_local_crs)
            self.assertIn('NOT_RUN',server.report(B))


if __name__=='__main__':unittest.main()
