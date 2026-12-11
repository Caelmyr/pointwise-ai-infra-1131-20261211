from random import Random

from inkproof.origins.models import remap
from inkproof.wire import Reject
from support import ReviewCase, pair


class TestOrigins(ReviewCase):
    def test_source_correction_is_local_to_one_zone(self):
        self.open(aisle_target=2)
        self.intake([pair('D1', trigger='t1'), pair('D2', trigger='t2'),
                     pair('A1', zone='aisle', trigger='t1'), pair('A2', zone='aisle', trigger='t2')])
        self.call('seal')
        before = self.call('origins', zone='aisle')
        response = self.correction(sources=('t1', 't2'))
        after = self.call('origins', zone='aisle')
        self.assertEqual(before['digest'], after['digest'])
        self.assertEqual(response['members'], ['D1', 'D2'])
        self.assertEqual(after['edition'], 1)
        self.assertEqual(after['group_count'], 2)

    def test_reopen_reads_historical_and_current_lineage(self):
        self.sealed()
        self.correction()
        base = self.call('origins', zone='dock', edition=0)
        latest = self.call('origins', zone='dock', edition=1)
        self.assertEqual((base['group_count'], latest['group_count']), (2, 1))
        self.assertEqual(base['seal'], latest['seal'])
        self.assertNotEqual(base['digest'], latest['digest'])
        self.assertEqual(latest['groups'][0]['members'], ['D1', 'D2'])

    def test_correction_retry_does_not_change_edition(self):
        self.sealed()
        first = self.correction()
        again = self.correction(sources=('D2', 'D1'))
        self.assertFalse(again['created'])
        self.assertEqual(first['edition'], again['edition'])
        self.assertEqual(self.call('notices')['notice_count'], 1)

    def test_inactive_source_cannot_be_linked_again(self):
        self.sealed(aisle=True)
        self.correction()
        with self.assertRaisesRegex(Reject, 'not active'):
            self.correction(sources=('D1', 'pass-b'), notice='next', merged='new-key')
        with self.assertRaisesRegex(Reject, 'already used'):
            self.correction(zone='aisle', sources=('A1', 'A2'), notice='fix-1')
        self.assertEqual(self.call('origins')['edition'], 1)

    def test_chain_correction_no_sample_loss(self):
        self.open(dock_target=3)
        self.intake([pair('D1'), pair('D2'), pair('D3')])
        self.call('seal')
        self.correction()
        self.correction(sources=('pass-b', 'D3'), merged='final', notice='fix-2')
        audit = self.call('source-change', zone='dock', **{'from': 0, 'to': 2})
        self.assertEqual(audit['samples_moved'], 3)
        self.assertEqual(audit['changes'][0]['predecessors'], ['D1', 'D2', 'D3'])
        self.assertEqual(audit['changes'][0]['active'], 'final')

    def test_source_mapping_is_row_permutation_invariant(self):
        rng = Random(81)
        rows = [pair(f'D{i}', trigger=f't{i}') for i in range(12)]
        notices = [{'zone': 'dock', 'sources': ['t2', 't7'], 'merged': 'trigger-x'},
                   {'zone': 'dock', 'sources': ['trigger-x', 't6'], 'merged': 'trigger-y'}]
        baseline = remap(rows, notices)
        for _ in range(15):
            rng.shuffle(rows)
            self.assertEqual(remap(rows, notices), baseline)
        self.assertEqual({k for k, v in baseline.items() if v == 'trigger-y'}, {'D2', 'D6', 'D7'})

    def test_replayed_notice_reports_new_head_without_creating_notice(self):
        self.open(dock_target=3)
        self.intake([pair('D1'), pair('D2'), pair('D3')])
        self.call('seal')
        self.correction()
        self.correction(sources=('pass-b', 'D3'), merged='final', notice='fix-2')
        replayed = self.correction()
        self.assertFalse(replayed['created'])
        self.assertEqual((replayed['edition'], replayed['current_edition']), (1, 2))
        self.assertEqual(replayed['affected_pairs'], 2)
        self.assertEqual(replayed['active_groups'], 1)
