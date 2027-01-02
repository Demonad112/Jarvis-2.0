import unittest
from unittest.mock import patch

from actions import computer_settings


class ComputerSettingsOutcomeTests(unittest.TestCase):
    def test_typing_is_unverified_without_readback(self):
        with patch.object(computer_settings, "type_text") as typing:
            result = computer_settings.computer_settings(
                {"action": "type_text", "value": "hello"}
            )
        typing.assert_called_once_with("hello", press_enter_after=False)
        self.assertIn("status=unverified", result)
        self.assertNotIn("status=done", result)

    def test_keypress_is_unverified_without_observing_effect(self):
        with patch.object(computer_settings, "press_key") as press:
            result = computer_settings.computer_settings(
                {"action": "press_key", "value": "enter"}
            )
        press.assert_called_once_with("enter")
        self.assertIn("status=unverified", result)
        self.assertNotIn("status=done", result)

    def test_empty_typing_is_failed(self):
        result = computer_settings.computer_settings(
            {"action": "type_text", "value": ""}
        )
        self.assertIn("status=failed", result)

    def _set_volume(self, asked, reads):
        readings = iter([50, reads])
        with (
            patch.object(computer_settings, "_PYAUTOGUI", True),
            patch.object(computer_settings, "volume_set"),
            patch.object(computer_settings, "volume_get", lambda: next(readings)),
            patch.object(computer_settings, "push_undo"),
        ):
            return computer_settings.computer_settings(
                {"action": "volume_set", "value": asked}
            )

    def test_a_volume_that_did_not_follow_is_not_done(self):
        """It said done and verified with any value that it read back."""
        result = self._set_volume(40, 15)
        self.assertTrue(result.startswith("status=unverified"), result)
        self.assertIn("volume=15 asked=40", result)

    def test_a_device_with_steps_has_followed(self):
        result = self._set_volume(40, 39)
        self.assertTrue(result.startswith("status=done"), result)
        self.assertIn("volume=39", result)


if __name__ == "__main__":
    unittest.main()
