from inkproof.wire import Reject, digest
from support import ReviewCase


class TestReconciler(ReviewCase):
    def received_case(self):
        self.sealed()
        self.approve()
        self.prepare()
        cover = self.cover()
        annex = self.take(cover)
        return cover, annex['new_receipts'][0]

    def test_acknowledgement_is_bound_to_exact_archive_receipt(self):
        cover, receipt = self.received_case()
        verified = self.call('verify', order='box-1', proof=receipt['annex'], receipt=receipt['receipt'])
        self.assertTrue(verified['valid'])
        self.assertEqual(verified['kind'], 'annex')
        wrong = self.call('verify', order='box-1', proof=receipt['annex'],
                          receipt=cover['acknowledgement']['receipt'])
        self.assertFalse(wrong['valid'])

    def test_reconcile_exposes_new_lineage_for_already_consumed_scope(self):
        _, receipt = self.received_case()
        self.correction()
        verified = self.call('verify', order='box-1', proof=receipt['annex'], receipt=receipt['receipt'])
        self.assertTrue(verified['valid'])
        diff, = verified['lineage']
        self.assertFalse(diff['lineage_matches'])
        self.assertEqual(diff['stored_edition'], 0)
        self.assertEqual(verified['zones'], ['dock'])

    def test_corrupted_annex_detected_even_if_ack_matches_old_copy(self):
        _, receipt = self.received_case()
        order = self.book.root['jobs']['case-5']['orders']['box-1']
        item = order['annexes'][0]
        item['body']['findings'][0]['paired']['pairs'] = 8
        response = self.call('verify', order='box-1', proof=receipt['annex'], receipt=receipt['receipt'])
        self.assertFalse(response['valid'])
        self.assertTrue(any(item.startswith('annex-digest:') for item in response['problems']))

    def test_verify_download_uses_document_and_size(self):
        _, receipt = self.received_case()
        loaded = self.call('copy-annex', order='box-1', reader='archive', proof=receipt['annex'])
        doc = loaded['annex']
        same = self.call('verify-download', order='box-1', proof=receipt['annex'], bytes=doc['bytes'], document=doc)
        small = self.call('verify-download', order='box-1', proof=receipt['annex'], bytes=doc['bytes'] - 1, document=doc)
        self.assertTrue(same['valid'])
        self.assertFalse(small['valid'])
        self.assertTrue(small['material']['checksum_ok'])

    def test_cover_proof_not_exportable_before_receipt(self):
        self.sealed()
        prepare = self.prepare()
        with self.assertRaisesRegex(Reject, 'pending receipt'):
            self.call('verify', order='box-1', proof=prepare['cover'], receipt=digest({}))
        cover = self.cover()
        matched = self.call('verify', order='box-1', proof=prepare['cover'],
                            receipt=cover['acknowledgement']['receipt'])
        self.assertEqual(matched['kind'], 'cover')
        self.assertTrue(matched['valid'])

    def test_archive_scope_counts_received_and_pending(self):
        self.sealed(aisle=True)
        self.approve()
        self.prepare()
        self.take(self.cover())
        index = self.call('audit', reader='archive')
        self.assertEqual(index['coverage'], [{'zone': 'aisle', 'received': 0, 'pending': 1},
                                             {'zone': 'dock', 'received': 1, 'pending': 0}])
        self.assertEqual(index['orders'][0]['problems'], [])

    def test_reconciler_checks_cover_scope_even_if_rehashed(self):
        from inkproof.manifests.models import package

        self.sealed()
        self.prepare()
        row = self.book.root['jobs']['case-5']['orders']['box-1']
        before = row['cover']
        row['cover'] = package('cover', ['aisle'], before['body'] | {'reader': 'other'})
        report = self.call('inspect-order', order='box-1')
        self.assertEqual(report['problems'], ['cover-origin', 'cover-scope'])
