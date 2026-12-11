from inkproof.wire import Reject
from support import ReviewCase, pair


class TestEvidence(ReviewCase):
    def test_diagnosis_reports_paired_imbalance_and_rates(self):
        self.sealed()
        row, = self.call('diagnose')['zones']
        spread = row['paired']
        self.assertEqual(spread['observed_delta'], 4)
        self.assertEqual(spread['pair_signs'], {'positive': 2, 'tied': 0, 'negative': 0})
        self.assertEqual(spread['control_rate'], {'numerator': 9, 'denominator': 32})
        self.assertEqual(spread['trial_rate'], {'numerator': 5, 'denominator': 32})

    def test_lineage_edit_leaves_paired_counts_invariant(self):
        self.sealed()
        self.correction()
        report = self.call('compare', zone='dock', **{'from': 0, 'to': 1})
        self.assertEqual(report['source_difference'], -1)
        self.assertTrue(report['observations_unchanged'])
        self.assertTrue(report['lineage_changed'])
        self.assertEqual(report['after']['paired']['observed_delta'], 4)

    def test_signed_differences_retain_opposite_sign_and_tie(self):
        self.open(dock_target=3)
        self.intake([pair('D1'), pair('D2', control=1, trial=4), pair('DT', control=2, trial=2)])
        self.call('seal')
        result = self.call('diagnose')['zones'][0]['paired']
        self.assertEqual(result['observed_delta'], 0)
        self.assertEqual(result['absolute_delta'], 6)
        self.assertEqual(result['pair_signs'], {'negative': 1, 'positive': 1, 'tied': 1})

    def test_manual_review_remembers_seal_and_owner(self):
        seal = self.sealed()
        first = self.approve()
        second = self.approve()
        self.assertEqual(first['receipt'], second['receipt'])
        self.assertEqual(first['seal'], seal['proof'])
        with self.assertRaisesRegex(Reject, 'immutable'):
            self.approve(result='held')

    def test_stratified_numbers_add_to_global_pair_difference(self):
        self.open()
        self.intake([pair('D1', control=7, trial=2)], batch='m1', scanner='z')
        self.intake([pair('D2', control=3, trial=5)], batch='m2', scanner='a')
        self.call('seal')
        report = self.call('stratify', zone='dock', axis='scanner')
        self.assertTrue(report['sums_balance'])
        self.assertEqual([(r['label'], r['observed_delta']) for r in report['partitions']], [('a', -2), ('z', 5)])

    def test_scope_review_does_not_activate_other_zone(self):
        self.sealed(aisle=True)
        self.approve()
        report = self.call('diagnose')
        states = {row['zone']: row['state'] for row in report['zones']}
        self.assertEqual(states, {'aisle': 'unreviewed', 'dock': 'approved'})
        self.assertEqual(report['states']['unreviewed'], 1)

    def test_invalid_edition_does_not_fall_back_to_recent_report(self):
        self.sealed()
        with self.assertRaisesRegex(Reject, 'unknown lineage revision'):
            self.call('diagnose', zone='dock', edition=2)
        known = self.call('diagnose', zone='dock', edition=0)
        self.assertEqual(known['latest'], 0)
        self.assertEqual(known['zones'][0]['source_count'], 2)
