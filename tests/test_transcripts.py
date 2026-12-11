from inkproof.wire import Reject
from support import ReviewCase, pair


class TestTranscripts(ReviewCase):
    def test_upload_retry_accepts_permutation(self):
        self.open()
        rows = [pair('q'), pair('z'), pair('b')]
        first = self.intake(rows)
        retry = self.intake(rows[::-1])
        self.assertEqual(first['proof'], retry['proof'])
        self.assertFalse(retry['created'])
        self.assertEqual(first['pairs'], ['b', 'q', 'z'])

    def test_duplicate_pair_across_uploads_rolls_back(self):
        self.open()
        self.intake([pair('D1')])
        with self.assertRaisesRegex(Reject, 'already received'):
            self.intake([pair('D2'), pair('D1')], batch='duplicate')
        rows = self.call('samples')['rows']
        self.assertEqual([row['key'] for row in rows], ['D1'])
        with self.assertRaisesRegex(Reject, 'not recorded'):
            self.call('upload', batch='duplicate')

    def test_preseal_rejects_scope_shortfall(self):
        self.open(aisle_target=2)
        self.intake([pair('D1'), pair('D2'), pair('A1', zone='aisle')])
        with self.assertRaisesRegex(Reject, 'aisle'):
            self.call('seal')
        self.assertIsNone(self.call('progress')['seal'])
        self.intake([pair('A2', zone='aisle')], batch='second')
        self.assertEqual(self.call('seal')['pairs'], 4)

    def test_seal_preserves_old_receipts_but_blocks_new_rows(self):
        seal = self.sealed()
        retried = self.intake([pair('D2', control=4, trial=3), pair('D1')])
        self.assertFalse(retried['created'])
        with self.assertRaisesRegex(Reject, 'sealed case'):
            self.intake([pair('D3')], batch='late')
        self.assertEqual(self.call('seal')['proof'], seal['proof'])

    def test_pair_counts_must_fit_expected_text(self):
        self.open()
        with self.assertRaisesRegex(Reject, 'control_missing'):
            self.intake([pair('D1', expected=8, control=9)])
        with self.assertRaisesRegex(Reject, 'trial_missing'):
            self.intake([pair('D2', trial=True)])
        self.assertEqual(self.call('samples')['totals']['pairs'], 0)

    def test_paired_export_uses_whole_rows_in_inclusive_length_range(self):
        self.open(dock_target=3)
        self.intake([pair('D1', expected=6), pair('D2', expected=10), pair('D3', expected=8)])
        seal = self.call('seal')
        export = self.call('paired-export', zone='dock', min_expected=8, max_expected=10)
        self.assertEqual(export['seal'], seal['proof'])
        self.assertEqual([row['key'] for row in export['pairs']], ['D2', 'D3'])
        self.assertEqual(export['totals']['expected'], 18)

    def test_receipt_describes_whole_multizone_upload(self):
        self.open(aisle_target=3)
        item = self.intake([pair('D1', expected=10), pair('A2', zone='aisle', expected=27)])
        self.assertEqual(item['zones'], ['aisle', 'dock'])
        self.assertEqual(item['expected_characters'], 37)
        by_id = self.call('upload', batch='intake-1')
        self.assertEqual(by_id['proof'], item['proof'])
        self.assertEqual(by_id['expected_characters'], 37)
