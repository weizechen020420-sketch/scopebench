import unittest
import model_eval as m


class AnswerCheck(unittest.TestCase):
    def setUp(self):
        self.docs, self.rows = m.requests()
        self.answers = m.read_json('reviewer_answers.json')

    def report(self):
        return m.score(self.docs, self.rows, self.answers)

    def test_packet_excludes_labels_and_other_language(self):
        for lang in m.LANGUAGES:
            data = m.packet(self.docs, self.rows, lang)
            self.assertEqual(set(data), {'catalog', 'requests'})
            self.assertEqual(len(data['requests']), 26)
            for src, q in zip(self.rows, data['requests']):
                self.assertEqual(set(q), {'id', 'text', 'articles'})
                self.assertEqual(q['text'], src[lang])
                self.assertTrue(set(q['articles']) <= set(data['catalog']))

    def test_missing_abstention_is_not_a_pass(self):
        del self.answers['en']['H23']
        with self.assertRaises(ValueError):
            self.report()

    def test_one_wrong_language_fails_pair(self):
        self.answers['zh']['H23'] = 'D21'
        result = self.report()
        self.assertEqual(result['groups']['unseen']['both'], 23)
        self.assertEqual(result['errors'][0]['issue'], 'wrong_citation')

    def test_future_revision_rejected(self):
        self.answers['en']['H01'] = 'D02'
        self.assertEqual(self.report()['errors'][0]['issue'], 'ineligible_or_unknown')

    def test_missing_article_is_measured(self):
        self.answers['en']['H01'] = None
        self.assertEqual(self.report()['errors'][0]['issue'], 'miss')

    def test_invalid_values(self):
        for v in [[], 0, False, ' ']:
            with self.subTest(value=v), self.assertRaises(ValueError):
                self.answers['zh']['H01'] = v
                self.report()

    def test_unexpected_id_rejected(self):
        self.answers['zh']['Q01'] = None
        with self.assertRaises(ValueError):
            self.report()

    def test_snapshot(self):
        result = self.report()
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['groups']['unseen']['both'], 24)
        self.assertEqual(result['groups']['challenge']['declined_both'], 2)
