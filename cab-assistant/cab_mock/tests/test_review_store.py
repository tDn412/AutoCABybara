import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_store import append_review, initialize_review_store, read_review, ReviewConflict


class ReviewStoreTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        initialize_review_store(self.db)
        self.snapshot = {'snapshot_id': 'one', 'parsed': {'scripts': [{'steps': [{'uid': 'step-1'}]}]}}

    def tearDown(self):
        self.db.close()

    def append(self, revision=0, **changes):
        args = dict(expected_revision=revision, actor='BO reviewer', reason='Đối chiếu file nguồn',
                    kind='STEP_CORRECT', target='step-1', value={'phase': 'before'})
        args.update(changes)
        with self.db:
            return append_review(self.db, self.snapshot, **args)

    def test_conflicting_writer_and_append_only_history(self):
        self.assertEqual(self.append()['revision'], 1)
        with self.assertRaises(ReviewConflict):
            self.append()
        self.append(1, value={'node': 'PE-1'})
        state = read_review(self.db, 'one')
        self.assertEqual(state['steps']['step-1'], {'phase': 'before', 'node': 'PE-1'})
        self.assertEqual(state['events'][1]['previous_value'], {'phase': 'before'})
        self.assertEqual(state['events'][0]['actor_type'], 'LOCAL_SELF_DECLARED')
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('DELETE FROM cab_review_events')

    def test_accept_reject_preserves_suggestion_and_checks_snapshot(self):
        advisory = {'advisory_id': 'ad-1', 'snapshot_id': 'one', 'findings': [
            {'id': 'llm-1', 'origin': 'AUTOCAB_LLM', 'step_uid': 'step-1', 'title': 'Check'}]}
        first = self.append(kind='ANNOTATION_ACCEPT', target='llm-1', value=None, advisory=advisory)
        self.assertEqual(first['annotations']['llm-1']['decision'], 'ACCEPTED')
        second = self.append(1, kind='ANNOTATION_REJECT', target='llm-1', value=None, advisory=advisory)
        self.assertEqual(second['annotations']['llm-1']['decision'], 'REJECTED')
        advisory['snapshot_id'] = 'other'
        with self.assertRaises(ReviewConflict):
            self.append(2, kind='ANNOTATION_ACCEPT', target='llm-1', advisory=advisory)

    def test_source_command_cannot_be_overwritten(self):
        with self.assertRaises(ValueError):
            self.append(value={'command': 'reboot'})
