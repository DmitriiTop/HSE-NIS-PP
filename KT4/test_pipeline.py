import json
import unittest
from unittest.mock import patch, MagicMock

from demo import CASES
from evaluate import evaluate
from local_model import generate
from pipeline import DIFF, OK, UNKNOWN, Fact, answer, check, load_docs, retrieve, verify


class Tests(unittest.TestCase):
    def setUp(self):
        self.docs = load_docs()

    def test_exact_source(self):
        context = retrieve(CASES[0][0], self.docs)
        self.assertEqual([f.source for f in context], ["library.txt:2"])

    def test_two_fields(self):
        self.assertEqual(len(retrieve(CASES[1][0], self.docs)), 2)

    def test_topic(self):
        match = retrieve("Общежитие: срок рассмотрения заявки?", self.docs)
        self.assertEqual(match[0].value, "7 дней")
        self.assertEqual(len(match), 1)

    def test_ambiguous(self):
        self.assertFalse(retrieve("Общежитие и стипендия: срок рассмотрения заявки?", self.docs))

    def test_partial(self):
        question, draft = CASES[1]
        rows = check(draft, retrieve(question, self.docs))
        self.assertEqual([r[1] for r in rows], [OK, DIFF])
        self.assertIn("grant.txt:2", answer(rows))
        self.assertNotIn("7 дней", answer(rows))

    def test_unit(self):
        self.assertEqual(verify(CASES[2][1], self.docs)[0], DIFF)

    def test_missing(self):
        self.assertEqual(verify(CASES[3][1], self.docs)[0], UNKNOWN)
        self.assertTrue(answer([]).startswith("Отказ"))

    def test_false_refusal(self):
        self.assertEqual(verify(CASES[4][1], self.docs)[0], DIFF)

    def test_conflict(self):
        context = self.docs + [Fact("Библиотека", "Лимит книг", "9 книг", "other:1")]
        self.assertEqual(verify("Библиотека | Лимит книг: 5 книг", context)[0], UNKNOWN)

    def test_malformed(self):
        self.assertEqual(verify("Мне кажется, 5", self.docs)[0], UNKNOWN)

    def test_fake_citation(self):
        claim = "Библиотека | Лимит книг: 8 книг [library.txt:3]"
        self.assertTrue(answer(check(claim, self.docs)).startswith("Отказ"))

    def test_scores(self):
        self.assertEqual(evaluate(False)[0], dict(TP=6, FP=0, FN=2, TN=8))
        self.assertEqual(evaluate(True)[0], dict(TP=7, FP=4, FN=1, TN=4))

    @patch("local_model.urlopen")
    def test_model_contract(self, open_url):
        response = MagicMock()
        response.read.return_value = json.dumps({"response": CASES[1][1]}).encode()
        open_url.return_value.__enter__.return_value = response
        context = retrieve(CASES[1][0], self.docs)
        draft = generate(CASES[1][0], context, "test-model")
        payload = json.loads(open_url.call_args.args[0].data)
        self.assertIn("6000 рублей", payload["prompt"])
        self.assertNotIn("3500 рублей", payload["prompt"])
        self.assertTrue(answer(check(draft, context)).startswith("Частичный"))


if __name__ == "__main__":
    unittest.main()
