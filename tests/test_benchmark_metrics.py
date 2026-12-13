import unittest

from second_brain.evaluation import evaluate_answers, summarize_unanswerable


class BenchmarkMetricsTest(unittest.TestCase):
    def test_unanswerable_retrieval_counts_candidates_without_answer_scores(self):
        summary = summarize_unanswerable([
            {"strategy": "lexical", "returned": 0, "recall_at_10": None},
            {"strategy": "lexical", "returned": 3, "recall_at_10": None},
        ])
        self.assertEqual(summary, [{"strategy": "lexical", "n": 2, "with_candidates": 1,
                                    "retrieval_only_not_answer_quality": True}])

    def test_answer_trial_uses_external_support_and_separates_answerability(self):
        cases = [
            {"query": "q1", "strategy": "hybrid", "classification": "answerable", "recall_at_10": 0},
            {"query": "q2", "strategy": "hybrid", "classification": "answerable", "recall_at_10": 1},
            {"query": "q3", "strategy": "hybrid", "classification": "unanswerable", "recall_at_10": None},
            {"query": "q4", "strategy": "hybrid", "classification": "unanswerable", "recall_at_10": None},
        ]
        answers = [
            {"query": "q1", "strategy": "hybrid", "abstained": True, "supported": None,
             "input_tokens": None, "output_tokens": None},
            {"query": "q2", "strategy": "hybrid", "abstained": False, "supported": True,
             "input_tokens": 30, "output_tokens": 12},
            {"query": "q3", "strategy": "hybrid", "abstained": True, "supported": None,
             "input_tokens": 4, "output_tokens": 0},
            {"query": "q4", "strategy": "hybrid", "abstained": False, "supported": False,
             "input_tokens": 11, "output_tokens": 7},
        ]
        result = evaluate_answers(cases, answers)
        answerable, unanswerable = result["summary"]
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(answerable["evaluation_coverage"], 1.0)
        self.assertEqual(answerable["answer_coverage"], 0.5)
        self.assertEqual(answerable["erroneous_abstentions"], 1)
        self.assertEqual(unanswerable["abstention_rate"], 0.5)
        self.assertEqual(unanswerable["unsupported_answers"], 1)
        self.assertEqual(unanswerable["support_reviewed_answers"], 1)
        self.assertIn("never inferred", result["support_source"])

    def test_partial_trial_and_missing_supported_are_normalized(self):
        cases = [
            {"query": "a1", "strategy": "hybrid", "classification": "answerable"},
            {"query": "a2", "strategy": "hybrid", "classification": "answerable"},
            {"query": "u1", "strategy": "hybrid", "classification": "unanswerable"},
            {"query": "u2", "strategy": "hybrid", "classification": "unanswerable"},
            {"query": "z", "strategy": "lexical", "classification": "unanswerable"},
        ]
        answers = [{"query": "a1", "strategy": "hybrid", "abstained": False,
                    "input_tokens": None, "output_tokens": None},
                   {"query": "u1", "strategy": "hybrid", "abstained": True,
                    "supported": None, "input_tokens": 1, "output_tokens": 0}]
        result = evaluate_answers(cases, answers)
        answerable, unanswerable, not_evaluated = result["summary"]
        self.assertEqual(answerable["evaluation_coverage"], 0.5)
        self.assertEqual(answerable["answer_coverage"], 1.0)
        self.assertEqual(answerable["erroneous_abstentions"], 0)
        self.assertEqual(unanswerable["evaluation_coverage"], 0.5)
        self.assertEqual(unanswerable["abstention_rate"], 1.0)
        self.assertEqual(not_evaluated["evaluation_coverage"], 0.0)
        self.assertIsNone(not_evaluated["abstention_rate"])
        self.assertIsNone(result["answers"][0]["supported"])

    def test_answer_evaluation_is_not_run_without_answers_and_rejects_bad_trial(self):
        cases = [{"query": "q", "strategy": "lexical", "classification": "unanswerable"}]
        self.assertEqual(evaluate_answers(cases, None), {"status": "not_run"})
        with self.assertRaises(ValueError):
            evaluate_answers(cases, [{"query": "q", "strategy": "lexical", "abstained": False,
                                      "supported": "guess", "input_tokens": None, "output_tokens": None}])


if __name__ == "__main__":
    unittest.main()
