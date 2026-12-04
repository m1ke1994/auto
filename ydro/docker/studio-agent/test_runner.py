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


class BusinessSectionDefaultsTests(unittest.TestCase):
    def test_new_prompts_include_catalog_and_compatibility_contract(self):
        from art_direction import build_prompt, SECTION_DEFAULTS
        self.assertGreaterEqual(len(SECTION_DEFAULTS), 15)
        for profile in ("standard", "premium", "cinema"):
            with self.subTest(profile=profile):
                prompt = build_prompt("Создай сайт автосалона", profile)
                self.assertIn("BUSINESS SECTION DEFAULTS", prompt)
                self.assertIn("automotive: collection:", prompt)
                self.assertIn("hotel: rooms:", prompt)
                self.assertIn("unique literal id and matching data-tn-section", prompt)
                self.assertIn("explicit page plan take precedence", prompt)
                self.assertIn("never an acceptance condition", prompt)
                self.assertTrue(prompt.endswith("Создай сайт автосалона"))

    def test_repair_prompt_does_not_request_new_sections(self):
        from art_direction import build_prompt
        self.assertNotIn("BUSINESS SECTION DEFAULTS", build_prompt("Repair existing site", "cinema", section_defaults=False))


class NativeSkillIntegrationTests(unittest.TestCase):
    @patch("runner.Agent")
    @patch("runner.LLM")
    def test_selected_skills_are_native_and_do_not_expand_tools(self, llm, agent):
        skills, manifest = runner.select_skills(mode="generate", profile="cinema", asset_style="realistic", brief="architecture")
        runner.make_agent("test-key", "deepseek-v4-pro", skills)
        kwargs = agent.call_args.kwargs
        context = kwargs["agent_context"]
        self.assertEqual([s.name for s in context.skills], manifest["skills"])
        self.assertEqual([s.content for s in context.skills], [content for _, content in skills])
        self.assertTrue(all(s.trigger is None for s in context.skills))
        self.assertFalse(context.load_public_skills)
        self.assertFalse(context.load_user_skills)
        self.assertFalse(context.load_project_skills)
        self.assertFalse(context.load_memory)
        self.assertEqual(len(kwargs["tools"]), 1)
