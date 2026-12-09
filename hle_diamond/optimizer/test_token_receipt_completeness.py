import unittest

from hle_diamond.optimizer.receipt_usage import verified_total


class StepUsageTest(unittest.TestCase):
    def test_partial_pi_assistant_usage(self):
        message = {"type": "message_end", "message": {"role": "assistant", "usage": {
            "input": 8, "output": 2, "cacheRead": 5, "cacheWrite": 0, "totalTokens": 15,
        }}}
        result = {"type": "message_end", "message": {"role": "toolResult"}}
        self.assertEqual(15, verified_total("pi", 15, [message, result]))
        missing = {"type": "message_end", "message": {"role": "assistant"}}
        self.assertIsNone(verified_total("pi", 15, [message, missing]))
        self.assertIsNone(verified_total("pi", 15, [message, message]))
        self.assertIsNone(verified_total("pi", 15, []))

    def test_dsh_missing_or_inconsistent_per_step_counts(self):
        def step(**usage):
            return {"phase": "step_end", "usage": usage}

        first = step(inputTokens=5661, outputTokens=65, totalTokens=5854, cacheReadTokens=128)
        second = step(inputTokens=258, outputTokens=2, totalTokens=5892, cacheReadTokens=5632)
        self.assertEqual(11746, verified_total("dsh", 11746, [first, second]))
        for invalid in (step(), step(totalTokens=5892),
                        step(inputTokens=258, outputTokens=2, cacheReadTokens=5632),
                        step(inputTokens=258, outputTokens=2, reasoningTokens=3, totalTokens=5892)):
            with self.subTest(invalid=invalid):
                self.assertIsNone(verified_total("dsh", 5854, [first, invalid]))
