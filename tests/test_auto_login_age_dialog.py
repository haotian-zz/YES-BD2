import unittest
from time import monotonic

from src.tasks.trigger.AutoLoginTask import AGE_MESSAGE, TERMS_MESSAGE, AutoLoginTask, MatchResult
from tests.test_auto_login_terms_dialog import TERMS_SCREEN, AutoLoginTermsDialogTest, _box

# Live 2026-12-08 (win4090, v2.40.16): the age check before the title.
AGE_SCREEN = [
    "v2.40.16(FHD-817:945)",
    "确认年龄",
    "2026",
    "年",
    "12",
    "月",
    "8",
    "日",
    "请输入您的出生日期。",
    "本游戏包含部分不适合未成年人使用的内容。",
    "确认",
    "游戏启动中",
]


class AutoLoginAgeDialogTest(unittest.TestCase):
    """The birth date is the player's own: nothing typed or pressed, the
    player is told once and the login goes on after they confirm."""

    _task = AutoLoginTermsDialogTest._task

    def test_never_presses_and_tells_why_on_the_second_frame(self):
        task = self._task(AGE_SCREEN)
        AutoLoginTask.run(task)
        self.assertEqual([], task.clicks)
        self.assertEqual([], task.warnings)

        AutoLoginTask.run(task)
        self.assertEqual([], task.clicks)
        self.assertEqual("age", task._state)
        self.assertEqual([(f"自动登录：{AGE_MESSAGE}", True)], task.warnings)
        self.assertEqual("等你确认年龄", task.info["状态"])
        self.assertIn("确认年龄", task.batch.info["状态"])

    def test_waits_without_warning_again(self):
        task = self._task(AGE_SCREEN)
        for _ in range(10):
            AutoLoginTask.run(task)
        self.assertEqual(1, len(task.warnings))
        self.assertEqual([], task.clicks)
        self.assertEqual("age", task._state)

    def test_goes_on_logging_in_once_the_player_confirmed(self):
        task = self._task(AGE_SCREEN)
        AutoLoginTask.run(task)
        AutoLoginTask.run(task)
        task.texts = ["TOUCH TO START"]
        AutoLoginTask.run(task)
        self.assertEqual(["login"], task.clicks)
        self.assertEqual(0, task._terms_hits)

    def test_after_touch_to_start_blocks_popup_clearing(self):
        task = self._task(AGE_SCREEN, state="clearing")
        task._login_clicked_at = monotonic() - 299
        for _ in range(3):
            AutoLoginTask.run(task)
        self.assertEqual([], task.clicks)
        self.assertEqual(1, len(task.warnings))
        self.assertLess(monotonic() - task._login_clicked_at, 5)

    def test_terms_after_age_warns_for_each(self):
        task = self._task(AGE_SCREEN)
        AutoLoginTask.run(task)
        AutoLoginTask.run(task)
        task.texts = TERMS_SCREEN
        AutoLoginTask.run(task)
        AutoLoginTask.run(task)
        self.assertEqual(
            [f"自动登录：{AGE_MESSAGE}", f"自动登录：{TERMS_MESSAGE}"],
            [message for message, _notify in task.warnings],
        )
        self.assertEqual("terms", task._state)

    def test_other_screens_are_not_the_age_dialog(self):
        for texts in (
            ["TOUCH TO START", "Ver 1.2.3"],
            ["BrownDustX", "CONFIRM"],
            ["同意《棕色尘埃2》使用条款", "全部同意"],
            ["游戏启动中"],
            [],
        ):
            with self.subTest(texts=texts):
                task = self._task(texts)
                self.assertFalse(task._is_age_dialog([_box(text) for text in texts]))

    def test_other_client_languages(self):
        for texts in (["確認年齡", "請輸入您的出生日期"], ["Date of Birth", "Confirm"], ["생년월일"]):
            with self.subTest(texts=texts):
                task = self._task(texts)
                self.assertTrue(task._is_age_dialog([_box(text) for text in texts]))


if __name__ == "__main__":
    unittest.main()
