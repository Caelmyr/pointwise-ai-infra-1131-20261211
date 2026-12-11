"""Tests for the capture-source exclusion robustness diagnostic and its gate."""

import json
from fractions import Fraction
from threading import Thread
from urllib.request import Request, urlopen

from inkproof.book import Book
from inkproof.http import create_server
from inkproof.wire import Reject
from support import ReviewCase

DOCK = [(12, 4, 1), (12, 5, 2), (12, 3, 1), (12, 3, 4),
        (12, 6, 3), (12, 6, 3), (12, 4, 1)]
AISLE = [(12, 2, 1), (16, 8, 1), (20, 10, 2), (12, 8, 2),
         (16, 9, 2), (10, 3, 2), (14, 2, 1)]


def replay_rows(prefix, triples, zone):
    return [{
        'key': f'{prefix}{i}', 'zone': zone, 'trigger': f'{prefix}{i}',
        'expected': expected, 'control_missing': control, 'trial_missing': trial,
    } for i, (expected, control, trial) in enumerate(triples)]


def wire_fraction(wire):
    return Fraction(wire['numerator'], wire['denominator'])


class TestRobustnessMath(ReviewCase):
    def setup_replay(self):
        self.open(dock_target=7, aisle_target=7)
        self.intake(replay_rows('D', DOCK, 'dock'), batch='dock-batch')
        self.intake(replay_rows('A', AISLE, 'aisle'), batch='aisle-batch')
        self.call('seal')

    def test_dock_interval_bounds_and_recheckable_witnesses(self):
        self.setup_replay()
        response = self.call('robustness', zone='dock', edition=0)
        self.assertEqual(response['edition'], 0)
        self.assertEqual(response['latest'], 0)
        zone = response['zones'][0]
        self.assertEqual(zone['source_count'], 7)
        self.assertEqual(zone['sources'], [f'D{i}' for i in range(7)])
        self.assertEqual(zone['original']['pairs'], 7)
        self.assertEqual(zone['original']['expected'], 84)
        self.assertEqual(zone['original']['control_missing'], 31)
        self.assertEqual(zone['original']['trial_missing'], 15)
        self.assertEqual(zone['original']['observed_delta'], 16)
        self.assertEqual(zone['original']['rate_diff'], {'numerator': 4, 'denominator': 21})
        self.assertEqual(zone['interval'], {
            'lower': {'numerator': 13, 'denominator': 72},
            'upper': {'numerator': 17, 'denominator': 72}})
        self.assertEqual(zone['bounds']['lower']['rate_diff'],
                         {'numerator': 13, 'denominator': 72})
        self.assertEqual(zone['bounds']['lower']['source'], 'D0')
        self.assertEqual(zone['bounds']['lower']['sources'],
                         ['D0', 'D1', 'D4', 'D5', 'D6'])
        self.assertEqual(zone['bounds']['lower']['witness']['members'], ['D0'])
        self.assertEqual(zone['bounds']['lower']['witness']['remaining_expected'], 72)
        self.assertEqual(zone['bounds']['upper']['rate_diff'],
                         {'numerator': 17, 'denominator': 72})
        self.assertEqual(zone['bounds']['upper']['source'], 'D3')
        self.assertEqual(zone['bounds']['upper']['sources'], ['D3'])
        self.assertTrue(zone['verdict']['certified'])
        self.assertEqual(zone['verdict']['direction'], 'trial')
        self.assertEqual(zone['verdict']['reasons'], [])
        for exclusion in zone['exclusions']:
            self.assertGreaterEqual(wire_fraction(exclusion['rate_diff']), Fraction(1, 8))
            self.assertEqual(exclusion['remaining_expected'],
                             exclusion['witness']['remaining_expected'])
            self.assertIn('formula', exclusion['witness'])

    def test_aisle_baseline_interval_witnesses(self):
        self.setup_replay()
        zone = self.call('robustness', zone='aisle', edition=0)['zones'][0]
        self.assertEqual(zone['original']['observed_delta'], 31)
        self.assertEqual(zone['original']['rate_diff'], {'numerator': 31, 'denominator': 100})
        self.assertEqual(zone['interval'], {
            'lower': {'numerator': 25, 'denominator': 88},
            'upper': {'numerator': 15, 'denominator': 43}})
        self.assertEqual(zone['bounds']['lower']['source'], 'A3')
        self.assertEqual(zone['bounds']['lower']['rate_diff'],
                         {'numerator': 25, 'denominator': 88})
        self.assertEqual(zone['bounds']['upper']['source'], 'A6')
        self.assertEqual(zone['bounds']['upper']['rate_diff'],
                         {'numerator': 15, 'denominator': 43})
        self.assertTrue(zone['verdict']['certified'])
        self.assertEqual(zone['verdict']['direction'], 'trial')

    def test_correction_merging_a1_a4_crosses_the_gate(self):
        self.setup_replay()
        self.call('correct', zone='aisle', notice='log-1',
                  sources=['A1', 'A2', 'A3', 'A4'], merged='A-PULSE', note='shared pulse')
        edition0 = self.call('robustness', zone='aisle', edition=0)['zones'][0]
        latest = self.call('robustness', zone='aisle')['zones'][0]
        self.assertEqual(edition0['verdict']['certified'], True)
        self.assertEqual(latest['edition'], 1)
        self.assertEqual(latest['source_count'], 4)
        self.assertEqual(latest['sources'], ['A-PULSE', 'A0', 'A5', 'A6'])
        self.assertEqual(latest['interval'], {
            'lower': {'numerator': 1, 'denominator': 12},
            'upper': {'numerator': 15, 'denominator': 43}})
        self.assertEqual(latest['bounds']['lower']['source'], 'A-PULSE')
        self.assertEqual(latest['bounds']['lower']['rate_diff'],
                         {'numerator': 1, 'denominator': 12})
        self.assertEqual(latest['bounds']['lower']['witness']['members'],
                         ['A1', 'A2', 'A3', 'A4'])
        self.assertEqual(latest['bounds']['lower']['witness']['remaining_expected'], 36)
        self.assertFalse(latest['verdict']['certified'])
        self.assertEqual(latest['verdict']['reasons'], ['threshold-crossed'])

    def test_zone_local_correction_leaves_dock_lineage_and_interval_unchanged(self):
        self.setup_replay()
        self.call('correct', zone='aisle', notice='log-1',
                  sources=['A1', 'A2', 'A3', 'A4'], merged='A-PULSE', note='x')
        before = self.call('robustness', zone='dock', edition=0)['zones'][0]
        after = self.call('robustness', zone='dock')['zones'][0]
        self.assertEqual(before['lineage'], after['lineage'])
        self.assertEqual(before['interval'], after['interval'])
        self.assertEqual(before['bounds'], after['bounds'])
        self.assertTrue(after['verdict']['certified'])
        overview = self.call('robustness')
        self.assertEqual(overview['certified_zones'], ['dock'])
        self.assertEqual(overview['blocked_zones'], ['aisle'])

    def test_single_source_has_insufficient_sources(self):
        self.open(dock_target=1)
        self.intake([{'key': 'D0', 'zone': 'dock', 'trigger': 'D0',
                      'expected': 12, 'control_missing': 4, 'trial_missing': 1}])
        self.call('seal')
        zone = self.call('robustness', zone='dock')['zones'][0]
        self.assertFalse(zone['verdict']['certified'])
        self.assertEqual(zone['verdict']['reasons'], ['insufficient-sources'])
        self.assertIsNone(zone['interval'])
        self.assertIsNone(zone['bounds'])
        self.assertEqual(zone['exclusions'][0]['remaining_pairs'], 0)
        self.assertEqual(zone['exclusions'][0]['remaining_expected'], 0)
        self.assertIsNone(zone['exclusions'][0]['rate_diff'])

    def test_exact_one_eighth_equality_passes_for_trial_direction(self):
        self.open(dock_target=2)
        self.intake([
            {'key': 'p1', 'zone': 'dock', 'trigger': 'p1', 'expected': 8,
             'control_missing': 1, 'trial_missing': 0},
            {'key': 'p2', 'zone': 'dock', 'trigger': 'p2', 'expected': 8,
             'control_missing': 1, 'trial_missing': 0},
        ])
        self.call('seal')
        zone = self.call('robustness', zone='dock')['zones'][0]
        self.assertEqual(zone['interval'], {
            'lower': {'numerator': 1, 'denominator': 8},
            'upper': {'numerator': 1, 'denominator': 8}})
        self.assertTrue(zone['verdict']['certified'])
        self.assertEqual(zone['verdict']['direction'], 'trial')

    def test_control_direction_also_certifies(self):
        self.open(dock_target=2)
        self.intake([
            {'key': 'p1', 'zone': 'dock', 'trigger': 'p1', 'expected': 8,
             'control_missing': 0, 'trial_missing': 1},
            {'key': 'p2', 'zone': 'dock', 'trigger': 'p2', 'expected': 8,
             'control_missing': 0, 'trial_missing': 1},
        ])
        self.call('seal')
        zone = self.call('robustness', zone='dock')['zones'][0]
        self.assertEqual(zone['verdict']['direction'], 'control')
        self.assertTrue(zone['verdict']['certified'])

    def test_opposite_sign_exclusions_are_direction_unstable(self):
        self.open(dock_target=2)
        self.intake([
            {'key': 'p1', 'zone': 'dock', 'trigger': 'p1', 'expected': 8,
             'control_missing': 8, 'trial_missing': 0},
            {'key': 'p2', 'zone': 'dock', 'trigger': 'p2', 'expected': 8,
             'control_missing': 0, 'trial_missing': 8},
        ])
        self.call('seal')
        zone = self.call('robustness', zone='dock')['zones'][0]
        self.assertFalse(zone['verdict']['certified'])
        self.assertIn('direction-unstable', zone['verdict']['reasons'])
        self.assertIn('threshold-crossed', zone['verdict']['reasons'])

    def test_small_margin_below_threshold_is_not_certified(self):
        self.open(dock_target=2)
        self.intake([
            {'key': 'p1', 'zone': 'dock', 'trigger': 'p1', 'expected': 16,
             'control_missing': 1, 'trial_missing': 0},
            {'key': 'p2', 'zone': 'dock', 'trigger': 'p2', 'expected': 16,
             'control_missing': 1, 'trial_missing': 0},
        ])
        self.call('seal')
        zone = self.call('robustness', zone='dock')['zones'][0]
        self.assertFalse(zone['verdict']['certified'])
        self.assertEqual(zone['verdict']['reasons'], ['margin-below-threshold'])

    def test_http_chain_serves_robustness_route(self):
        self.setup_replay()
        server = create_server(self.book, '127.0.0.1', 0)
        flow = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        flow.start()
        try:
            with urlopen(f'http://127.0.0.1:{server.server_port}/routes', timeout=3) as response:
                routes = json.load(response)['operations']
            self.assertEqual(routes['/v1/robustness'], 'query')
            self.assertEqual(routes['/v1/exclusion'], 'query')
            body = json.dumps({'case': 'case-5', 'zone': 'dock'}).encode('utf-8')
            request = Request(f'http://127.0.0.1:{server.server_port}/v1/robustness',
                              data=body, headers={'Content-Type': 'application/json'}, method='POST')
            with urlopen(request, timeout=3) as response:
                result = json.load(response)
            self.assertEqual(result['zones'][0]['interval']['lower'],
                             {'numerator': 13, 'denominator': 72})
            alias_body = json.dumps({'case': 'case-5', 'zone': 'dock', 'edition': 0}).encode()
            alias_request = Request(
                f'http://127.0.0.1:{server.server_port}/v1/exclusion',
                data=alias_body, headers={'Content-Type': 'application/json'}, method='POST')
            with urlopen(alias_request, timeout=3) as response:
                alias = json.load(response)
            self.assertEqual(alias['zones'][0]['interval'], result['zones'][0]['interval'])
        finally:
            server.shutdown()
            flow.join(2)
            server.server_close()


class TestRobustnessArchiveGate(ReviewCase):
    def _replay_case(self):
        self.open(dock_target=7, aisle_target=7)
        self.intake(replay_rows('D', DOCK, 'dock'), batch='dock-batch')
        self.intake(replay_rows('A', AISLE, 'aisle'), batch='aisle-batch')
        self.call('seal')
        self.approve('dock')
        self.approve('aisle')

    def _merge_aisle(self):
        return self.call('correct', zone='aisle', notice='log-1',
                         sources=['A1', 'A2', 'A3', 'A4'], merged='A-PULSE', note='shared pulse')

    def test_gated_separate_order_resumes_with_original_receipt_and_holds_aisle(self):
        self.use_file()
        self._replay_case()
        self.call('prepare', order='gated', reader='archive', policy='separate', gate='exclusion')
        cover = self.call('take-cover', order='gated', reader='archive')
        receipt = cover['acknowledgement']['receipt']
        cover_proof = cover['cover']['proof']
        self._merge_aisle()

        # A brand-new process reopening the same ledger file.
        self.book = Book(self.file)
        resumed = self.call('resume-order', order='gated', reader='archive')
        self.assertEqual(resumed['gate'], 'exclusion')
        self.assertEqual(resumed['cover_receipt']['receipt'], receipt)
        self.assertFalse(resumed['awaiting_cover'])
        self.assertEqual([hold['zone'] for hold in resumed['gate_holds']], ['aisle'])
        self.assertEqual(resumed['gate_holds'][0]['reasons'], ['threshold-crossed'])
        self.assertEqual(resumed['gate_holds'][0]['interval'],
                         {'lower': {'numerator': 1, 'denominator': 12},
                          'upper': {'numerator': 15, 'denominator': 43}})
        self.assertEqual(resumed['pending_zones'], ['aisle', 'dock'])

        taken = self.call('take-annexes', order='gated', reader='archive', receipt=receipt)
        self.assertEqual(taken['gate'], 'exclusion')
        self.assertEqual(taken['state'], 'partially-received')
        self.assertEqual(taken['received_zones'], ['dock'])
        self.assertEqual(taken['pending_zones'], ['aisle'])
        self.assertEqual(taken['waiting_evidence'], ['aisle'])
        self.assertEqual([hold['zone'] for hold in taken['gate_holds']], ['aisle'])
        self.assertEqual(len(taken['annexes']), 1)
        self.assertEqual(taken['annexes'][0]['zones'], ['dock'])
        self.assertEqual(len(taken['new_receipts']), 1)

        dock_receipt = taken['new_receipts'][0]
        checked = self.call('verify', order='gated', proof=dock_receipt['annex'],
                            receipt=dock_receipt['receipt'])
        self.assertTrue(checked['valid'])
        self.assertEqual(checked['zones'], ['dock'])
        self.assertTrue(checked['lineage'][0]['lineage_matches'])

        old_cover = self.call('verify', order='gated', proof=cover_proof, receipt=receipt)
        self.assertEqual(old_cover['kind'], 'cover')
        self.assertTrue(old_cover['valid'])
        self.assertEqual(old_cover['problems'], [])
        self.assertEqual(self.call('inspect-order', order='gated')['problems'], [])

        # Retrying with the same original receipt is idempotent.
        again = self.call('take-annexes', order='gated', reader='archive', receipt=receipt)
        self.assertEqual(again['new_receipts'], [])
        self.assertEqual([doc['proof'] for doc in again['annexes']],
                         [doc['proof'] for doc in taken['annexes']])

        # The ungated manual archive path still issues both zone annexes.
        self.call('prepare', order='manual', reader='archive', policy='separate')
        manual_cover = self.call('take-cover', order='manual', reader='archive')
        manual_taken = self.call('take-annexes', order='manual', reader='archive',
                                 receipt=manual_cover['acknowledgement']['receipt'])
        self.assertIsNone(manual_taken['gate'])
        self.assertEqual(manual_taken['state'], 'received')
        self.assertEqual(manual_taken['received_zones'], ['aisle', 'dock'])
        self.assertEqual(len(manual_taken['annexes']), 2)

    def test_gated_bound_order_withholds_single_complete_body(self):
        self.use_file()
        self._replay_case()
        self.call('prepare', order='bound-gated', reader='archive', policy='bound',
                  gate='exclusion')
        cover = self.call('take-cover', order='bound-gated', reader='archive')
        receipt = cover['acknowledgement']['receipt']
        self._merge_aisle()
        self.book = Book(self.file)

        taken = self.call('take-annexes', order='bound-gated', reader='archive', receipt=receipt)
        self.assertEqual(taken['annexes'], [])
        self.assertEqual(taken['state'], 'cover-received')
        self.assertEqual(taken['pending_zones'], ['aisle', 'dock'])
        self.assertEqual(taken['waiting_evidence'], ['aisle'])
        self.assertEqual([hold['zone'] for hold in taken['gate_holds']], ['aisle'])
        cover_check = self.call('verify', order='bound-gated',
                                proof=cover['cover']['proof'], receipt=receipt)
        self.assertTrue(cover_check['valid'])

    def test_gate_can_be_requested_on_take_for_an_ungated_order(self):
        self.open(dock_target=2)
        self.intake([
            {'key': 'p1', 'zone': 'dock', 'trigger': 'p1', 'expected': 8,
             'control_missing': 1, 'trial_missing': 0},
            {'key': 'p2', 'zone': 'dock', 'trigger': 'p2', 'expected': 8,
             'control_missing': 1, 'trial_missing': 0},
        ])
        self.call('seal')
        self.approve()
        self.call('prepare', order='adhoc', reader='archive', policy='separate')
        cover = self.call('take-cover', order='adhoc', reader='archive')
        taken = self.call('take-annexes', order='adhoc', reader='archive',
                          receipt=cover['acknowledgement']['receipt'], gate='exclusion')
        self.assertEqual(taken['gate'], 'exclusion')
        self.assertEqual(taken['state'], 'received')
        self.assertEqual(len(taken['annexes']), 1)

    def test_unknown_gate_is_rejected_without_creating_order(self):
        self.sealed()
        with self.assertRaisesRegex(Reject, 'unknown evidence gate'):
            self.call('prepare', order='bad-gate', reader='archive',
                      policy='separate', gate='nope')
        self.assertEqual(self.call('audit')['orders'], [])
