from inkproof.manifests.models import valid_package
from inkproof.wire import Reject
from support import ReviewCase


class TestManifests(ReviewCase):
    def test_partition_emits_usable_part_while_bound_waits(self):
        self.sealed(aisle=True)
        self.approve()
        common = {'reader': 'reader', 'order': 'sample-1'}
        separated = self.call('draft', policy='separate', **common)
        bound = self.call('draft', policy='bound', **common)
        self.assertEqual(separated['ready_zones'], ['dock'])
        self.assertEqual(bound['ready_zones'], [])
        self.assertEqual(separated['waiting'], bound['waiting'])
        self.assertEqual(bound['signature_checks'], 0)

    def test_certified_complete_draft_measures_one_or_two_signatures(self):
        self.sealed(aisle=True)
        self.approve()
        self.approve('aisle')
        response = self.call('sizes', order='compare', reader='archive')
        plans = {row['policy']: row for row in response['options']}
        self.assertEqual(plans['bound']['signature_checks'], 1)
        self.assertEqual(plans['separate']['signature_checks'], 2)
        self.assertLess(plans['bound']['annex_bytes'], plans['separate']['annex_bytes'])

    def test_draft_limits_requested_scope(self):
        self.sealed(aisle=True)
        self.approve()
        draft = self.call('draft', order='box', reader='archive', policy='bound', zones=['dock'])
        self.assertEqual(draft['cover']['zones'], ['dock'])
        self.assertEqual(draft['annexes'][0]['zones'], ['dock'])
        self.assertTrue(valid_package(draft['cover']))

    def test_unknown_zone_rejects_draft_without_mutation(self):
        self.sealed()
        with self.assertRaisesRegex(Reject, 'unknown zone'):
            self.call('draft', order='box', reader='archive', policy='bound', zones=['outside'])
        self.assertEqual(self.call('audit')['orders'], [])

    def test_reader_budget_uses_real_annex_bytes(self):
        self.sealed(aisle=True)
        self.approve()
        self.approve('aisle')
        first = self.call('fit-reader', order='box', reader='archive', max_piece=10_000, max_checks=2)
        allowance = first['options'][1]['annexes']['max_piece']
        second = self.call('fit-reader', order='box', reader='archive', max_piece=allowance, max_checks=2)
        self.assertFalse(second['options'][0]['document_limit_ok'])
        self.assertTrue(second['options'][1]['supports_complete_delivery'])

    def test_cover_binds_order_reader_and_policy(self):
        self.sealed()
        a = self.call('draft', order='box', reader='archive', policy='bound')['cover']
        b = self.call('draft', order='box', reader='swapped', policy='bound')['cover']
        c = self.call('draft', order='box', reader='archive', policy='separate')['cover']
        self.assertEqual(len({doc['proof'] for doc in (a, b, c)}), 3)
        self.assertEqual(a['body']['index'][0]['pairs_at_prepare'], 2)

    def test_manifest_digest_checks_complete_typed_envelope(self):
        self.sealed()
        cover = self.call('draft', order='ticket', reader='archive', policy='bound')['cover']
        self.assertTrue(valid_package(cover))
        for modified in (
            cover | {'kind': 'other'},
            cover | {'bytes': True},
            cover | {'zones': ['dock', 'dock']},
            cover | {'body': []},
            cover | {'unexpected': 1},
        ):
            with self.subTest(modified=modified):
                self.assertFalse(valid_package(modified))
