"""Regression tests for bounded OpenHands LLM retry/timeout configuration."""
import unittest
from unittest.mock import patch

import runner


class RunnerConfigurationTests(unittest.TestCase):
    @patch("runner.Agent")
    @patch("runner.LLM")
    def test_deepseek_retries_fit_inside_worker_deadline(self, llm, agent):
        runner.make_agent("test-key", "deepseek-v4-pro")
        kwargs=llm.call_args.kwargs
        self.assertEqual(kwargs["num_retries"], 2)
        self.assertEqual(kwargs["timeout"], 120)
        self.assertEqual(kwargs["retry_min_wait"], 2)
        self.assertEqual(kwargs["retry_max_wait"], 8)
        self.assertEqual(kwargs["retry_multiplier"], 2)
        self.assertEqual(kwargs["base_url"], "https://api.deepseek.com/v1")
        agent.assert_called_once()
