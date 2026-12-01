from unittest.mock import patch
from django.test import TestCase, override_settings
from .site_planner import plan_site

class SitePlannerTests(TestCase):
    @override_settings(STUDIO_AI_PROVIDER="demo")
    def test_landing_has_no_extra_pages(self):
        self.assertEqual(plan_site("Cafe", "Кофейня", "landing"), [])

    @override_settings(STUDIO_AI_PROVIDER="demo")
    def test_business_fallback_is_valid_and_bounded(self):
        pages=plan_site("Hotel", "Загородный отель с SPA и рестораном", "multipage")
        self.assertEqual([p["slug"] for p in pages],["rooms","restaurant","spa","contacts"])

    @override_settings(STUDIO_AI_PROVIDER="deepseek", STUDIO_AI_KEY="key", STUDIO_AI_MODEL="model")
    def test_invalid_ai_plan_uses_safe_fallback(self):
        response=type("Response",(),{"status_code":200,"raise_for_status":lambda self:None,"json":lambda self:{"choices":[{"message":{"content":"{bad"}}]}})()
        with patch("ai_builder.site_planner.requests.post",return_value=response):
            pages=plan_site("Law", "Юридическая компания", "multipage")
        self.assertTrue(pages)
        self.assertLessEqual(len(pages),5)
        self.assertEqual(len({p["slug"] for p in pages}),len(pages))
