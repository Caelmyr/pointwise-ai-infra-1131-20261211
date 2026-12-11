from inkproof.book import Book
from inkproof.wire import Reject
from support import ReviewCase


class TestHandoffs(ReviewCase):
    def test_annex_requires_matching_received_cover(self):
        self.sealed()
        self.approve()
        self.prepare()
        with self.assertRaisesRegex(Reject, 'receive the cover'):
            self.call('take-annexes', order='box-1', reader='archive', receipt='guess')
        self.cover()
        with self.assertRaisesRegex(Reject, 'does not match'):
            self.call('take-annexes', order='box-1', reader='archive', receipt='guess')
        self.assertEqual(self.call('inspect-order', order='box-1')['archive_count'], 0)

    def test_reopen_keeps_cover_receipt_and_detects_reader(self):
        self.use_file()
        self.sealed()
        self.approve()
        self.prepare()
        first = self.cover()
        self.book = Book(self.file)
        with self.assertRaisesRegex(Reject, 'different reader'):
            self.call('take-cover', order='box-1', reader='third-party')
        again = self.cover()
        self.assertEqual(first['acknowledgement'], again['acknowledgement'])
        self.assertFalse(again['created'])
        self.assertEqual(self.take(again)['state'], 'received')

    def test_partial_receipt_retry_does_not_duplicate_archive(self):
        self.sealed(aisle=True)
        self.approve()
        self.prepare()
        cover = self.cover()
        first = self.take(cover)
        again = self.take(cover)
        self.assertEqual(first['state'], 'partially-received')
        self.assertEqual(first['received_zones'], ['dock'])
        self.assertEqual(first['waiting_evidence'], ['aisle'])
        self.assertEqual(again['annexes'], first['annexes'])
        self.assertEqual(again['new_receipts'], [])

    def test_partial_order_can_complete_when_paper_review_arrives(self):
        self.sealed(aisle=True)
        self.approve()
        self.prepare()
        cover = self.cover()
        first = self.take(cover)
        self.approve('aisle')
        second = self.take(cover)
        self.assertEqual(second['received_zones'], ['aisle', 'dock'])
        self.assertEqual(second['state'], 'received')
        self.assertEqual(len(second['new_receipts']), 1)
        self.assertEqual(second['annexes'][0]['proof'], first['annexes'][0]['proof'])

    def test_bound_receipt_cannot_be_converted_to_separate(self):
        self.sealed(aisle=True)
        first = self.prepare('bound')
        with self.assertRaisesRegex(Reject, 'different commitment'):
            self.prepare('separate')
        repeat = self.prepare('bound')
        self.assertEqual(first['cover'], repeat['cover'])
        self.assertFalse(repeat['created'])

    def test_resume_reports_pending_evidence_without_reissuing_cover(self):
        self.sealed(aisle=True)
        self.approve('aisle', result='held')
        self.prepare()
        cover = self.cover()
        resumed = self.call('resume-order', order='box-1', reader='archive')
        self.assertFalse(resumed['awaiting_cover'])
        self.assertEqual(resumed['cover_receipt'], cover['acknowledgement'])
        self.assertEqual([row['zone'] for row in resumed['evidence_holds']], ['aisle', 'dock'])
        self.assertEqual(resumed['annex_receipts'], [])

    def test_tampered_cover_receipt_is_caught_on_delivery(self):
        self.sealed()
        self.approve()
        self.prepare()
        true = self.cover()
        state = self.book.root['jobs']['case-5']['orders']['box-1']
        state['cover_receipt']['receipt'] = 'invalid'
        with self.assertRaisesRegex(Reject, 'stored cover receipt is invalid'):
            self.take(true)
        audit = self.call('inspect-order', order='box-1')
        self.assertEqual(audit['archive_count'], 0)
        self.assertIn('cover-receipt', audit['problems'])
