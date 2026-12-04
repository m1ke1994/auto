import unittest
from pathlib import Path


class MotionRuntimeTests(unittest.TestCase):
    def test_failsafe_is_bounded_and_scoped(self):
        source = Path(__file__).with_name("motion_failsafe.js").read_text(encoding="utf-8")
        self.assertIn("window.setTimeout(() => scan(), 1200)", source)
        self.assertIn(".motion,[data-tn-motion] .motion,[data-tn-motion] > *,[data-tn-motion] *", source)
        self.assertIn("tnMotionFallback", source)
        self.assertIn("window.setInterval", source)
        self.assertIn("addEventListener('scroll'", source)
        self.assertIn("setProperty('opacity', '1', 'important')", source)
        self.assertIn("new MutationObserver", source)
        self.assertIn("observer.disconnect()", source)
        self.assertIn("data-tn-carousel],[data-tn-story-chapter],[data-tn-model", source)
        self.assertIn("box.left < -1 || box.right > window.innerWidth + 1", source)
        self.assertNotIn("overflow", source)


if __name__ == "__main__":
    unittest.main()
