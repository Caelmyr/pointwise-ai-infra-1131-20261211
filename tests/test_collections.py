from inkproof.dispatch import apply
from inkproof.wire import Reject
from support import ReviewCase, pair


class TestCollections(ReviewCase):
    def test_zone_permutation_keeps_registration(self):
        first = self.open(aisle_target=3)
        order = list(reversed(first['zones']))
        resent = self.open(zones=order)
        self.assertEqual(first['receipt'], resent['receipt'])
        self.assertFalse(resent['created'])
        self.assertEqual([zone['key'] for zone in resent['zones']], ['aisle', 'dock'])

    def test_configuration_change_preserves_original_targets(self):
        self.open(aisle_target=2)
        with self.assertRaisesRegex(Reject, 'immutable'):
            self.open(aisle_target=3)
        progress = self.call('progress')
        self.assertEqual(progress['samples_remaining'], 4)
        self.assertEqual(progress['state'], 'collecting')

    def test_empty_registration_and_duplicate_zone_fail(self):
        for zones in ([], [{'key': 'dock', 'target': 1, 'shelf': 'north'}] * 2):
            with self.subTest(zones=zones), self.assertRaises(Reject):
                self.open(zones=zones)
        self.assertEqual(apply(self.book, 'cases', {})['cases'], [])

    def test_progress_counts_distinct_paired_labels(self):
        self.open(aisle_target=2)
        self.intake([pair('D1'), pair('D2'), pair('A1', zone='aisle', expected=21)])
        progress = self.call('progress')
        self.assertEqual((progress['samples_remaining'], progress['samples_received']), (1, 3))
        self.assertEqual(progress['zones'][0]['characters'], 21)
        self.assertIsNone(progress['seal'])

    def test_list_cursor_and_station_filter(self):
        self.open(case='a', station='cold-1')
        self.open(case='b', station='cold-2')
        self.open(case='c', station='cold-1')
        first = apply(self.book, 'cases', {'station': 'cold-1', 'limit': 1})
        second = apply(self.book, 'cases', {'station': 'cold-1', 'after': first['next']})
        self.assertEqual([item['case'] for item in first['cases'] + second['cases']], ['a', 'c'])
        self.assertIsNone(second['next'])

    def test_station_coverage_separates_complete_from_collecting(self):
        self.sealed()
        self.open(case='secondary', dock_target=5)
        report = apply(self.book, 'station-coverage', {'station': 'cold-1'})
        station, = report['stations']
        self.assertEqual(station['sealed'], 1)
        self.assertEqual((station['received'], station['target']), (2, 7))
        self.assertEqual(station['pending_zones'], 1)

    def test_station_quota_does_not_offset_shortfalls_with_other_zone_surplus(self):
        self.open(aisle_target=2)
        self.intake([pair('D1'), pair('D2'), pair('D3'), pair('A1', zone='aisle')])
        report = apply(self.book, 'station-coverage', {})['stations'][0]
        self.assertEqual(report['target'], report['received'])
        self.assertEqual(report['pending_zones'], 1)
        self.assertEqual(report['remaining_labels'], 1)
