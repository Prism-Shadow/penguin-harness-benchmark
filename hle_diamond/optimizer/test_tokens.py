import unittest

from hle_diamond.optimizer.tokens import policy_tokens


class PolicyTokensTest(unittest.TestCase):
    def test_native_target_receipts(self):
        # From one actual invocation per Target. The Pi example is a Harbor image task.
        examples = {
            "penguin": ({"input_tokens": 17989, "output_tokens": 132, "total_tokens": 18121,
                         "requests": 3}, 18121),
            "pi": ({"input": 5271, "cacheRead": 1301, "cacheWrite": 0, "output": 1462,
                    "reasoning": 1411, "totalTokens": 8034}, 8034),
            "dsh": ({"inputTokens": 5919, "outputTokens": 67,
                     "cacheReadTokens": 5760, "totalTokens": 11746}, 11746),
            "codex": ({"input_tokens": 27251, "cached_input_tokens": 25984, "output_tokens": 415,
                       "reasoning_output_tokens": 148, "cache_write_input_tokens": 0}, 27666),
            "claude": ({"input_tokens": 11978, "cache_creation_input_tokens": 0,
                        "cache_read_input_tokens": 11776, "output_tokens": 76,
                        "output_tokens_details": {"thinking_tokens": 0}}, 23830),
        }
        for harness, (usage, expected) in examples.items():
            with self.subTest(harness=harness):
                self.assertEqual(policy_tokens(harness, usage), expected)

    def test_exclusive_buckets_and_native_exact_totals(self):
        self.assertEqual(policy_tokens("dsh", {"inputTokens": 2, "cacheReadTokens": 3,
                                              "cacheWriteTokens": 4, "outputTokens": 5}), 14)
        self.assertEqual(policy_tokens("pi", {"totalTokens": 14}), 14)
        self.assertEqual(policy_tokens("claude", {"input_tokens": 2, "cache_creation_input_tokens": 4,
                                                 "cache_read_input_tokens": 3, "output_tokens": 5,
                                                 "cache_creation": {"ephemeral_5m_input_tokens": 4}}), 14)
        self.assertEqual(policy_tokens("codex", {"n_input_tokens": 3, "n_cache_tokens": 1,
                                                "n_output_tokens": 2}), 5)

    def test_unknown_zero_and_inconsistent_usage(self):
        examples = [
            ("pi", {}), ("dsh", {"inputTokens": 16, "outputTokens": 3}),
            ("dsh", {"input_tokens": 16, "output_tokens": 3}),
            ("penguin", {"input_tokens": 2, "output_tokens": 3, "total_tokens": 6}),
            ("dsh", {"inputTokens": 10, "cacheReadTokens": 3, "totalTokens": 12}),
            ("pi", {"totalTokens": 0}), ("penguin", {"total_tokens": -1}),
            ("pi", {"totalTokens": True}), ("codex", {"input_tokens": 1.5, "output_tokens": 1}),
            ("codex", {"input_tokens": 3, "output_tokens": 2, "n_input_tokens": 6, "n_output_tokens": 1}),
            ("claude", {"input_tokens": 2, "output_tokens": 1}),
            ("unknown", {"n_input_tokens": 2, "n_output_tokens": 1}),
        ]
        for harness, usage in examples:
            with self.subTest(harness=harness, usage=usage):
                self.assertIsNone(policy_tokens(harness, usage))
