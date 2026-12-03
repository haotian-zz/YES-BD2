"""The home 每日结算 page that replaced the 经营管理 popup (2026-12-03 update).

Fixtures: live 1080p frames of 2026-12-03 with only the button column kept
(x 1700-1830).  ds3 is the page as opened: 餐馆营业额 (button centre y 635),
格鲁菲餐厅 (755) and 玩法奖励 (875) all lit.  ds6 is after settling the first
two: 餐馆营业额 (635) dark, 玩法奖励 (now 755) and 任务奖励 (875) lit.
"""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

from src.tasks import daily_settlement
from src.tasks.daily_settlement import Row
from src.tasks.DailyTask import DailyTask
from src.tasks.RestaurantTask import RestaurantStoneTask
from src.tasks.SquareGoddessTask import SquareGoddessTask

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "daily_settlement"


def _frame(name: str) -> np.ndarray:
    frame = cv2.imread(str(FIXTURES / f"{name}_button_column.png"))
    assert frame is not None, name
    return frame


def _box(text, x, y, width=200, height=30):
    return SimpleNamespace(name=text, x=x, y=y, width=width, height=height)


class ButtonStateTest(unittest.TestCase):
    def test_lit_and_settled_buttons(self):
        ds3, ds6 = _frame("ds3"), _frame("ds6")
        for title_y in (613, 733, 853):
            self.assertTrue(daily_settlement.button_enabled(ds3, title_y), title_y)
        self.assertFalse(daily_settlement.button_enabled(ds6, 613))
        self.assertTrue(daily_settlement.button_enabled(ds6, 733))
        self.assertTrue(daily_settlement.button_enabled(ds6, 853))

    def test_same_answer_at_other_sizes(self):
        ds6 = _frame("ds6")
        for size in ((2560, 1440), (3840, 2160)):
            frame = cv2.resize(ds6, size)
            self.assertFalse(daily_settlement.button_enabled(frame, 613), size)
            self.assertTrue(daily_settlement.button_enabled(frame, 733), size)

    def test_button_point_is_in_the_button_column(self):
        self.assertEqual((1763, 755), Row(733, "", "结算", True).button_point)


class GoddessCountTest(unittest.TestCase):
    def test_reads_the_count_after_the_label(self):
        text = "玩法奖励 天赋技能－派遣 0 末日之书 0 恶魔城 0 广场－女神像祈祷 1"
        self.assertEqual(1, daily_settlement.goddess_count(text))
        self.assertEqual(0, daily_settlement.goddess_count("广场-女神像祈祷 0"))

    def test_no_count_read(self):
        self.assertIsNone(daily_settlement.goddess_count("玩法奖励 天赋技能及各玩法每日奖励"))
        self.assertIsNone(daily_settlement.goddess_count(""))


class FakeVision:
    def __init__(self, by_name):
        self.by_name = by_name
        self.names = []

    def ocr_boxes(self, _frame, name, **_kwargs):
        self.names.append(name)
        return list(self.by_name.get(name, []))


def _page_task(vision):
    return SimpleNamespace(_quick_vision=lambda: vision, info_set=lambda *_a: None)


class FindRowTest(unittest.TestCase):
    def test_row_found_by_title_with_its_button(self):
        vision = FakeVision(
            {
                "每日结算行标题": [
                    _box("Lv.21餐馆营业额现状", 300, 598),
                    _box("玩法奖励", 300, 718),
                ],
                "每日结算行": [_box("玩法奖励 广场－女神像祈祷 1", 300, 718)],
                "每日结算按钮": [_box("结算", 1740, 760, 50, 25)],
            }
        )
        row = daily_settlement.find_row(_page_task(vision), _frame("ds6"), ("玩法奖励",))
        self.assertEqual(733, row.title_y)
        self.assertTrue(row.enabled)
        self.assertEqual("结算", row.button)
        self.assertEqual(1, daily_settlement.goddess_count(row.text))

    def test_grey_row(self):
        vision = FakeVision({"每日结算行标题": [_box("Lv.21 餐馆营业额现状", 300, 598)]})
        row = daily_settlement.find_row(_page_task(vision), _frame("ds6"), ("餐馆营业额",))
        self.assertEqual(613, row.title_y)
        self.assertFalse(row.enabled)

    def test_half_hidden_row_is_not_pressed(self):
        # The list ends at y≈980 and 「一键进行」 lies under the button column:
        # a row whose button is not wholly in view is scrolled up first.
        vision = FakeVision({"每日结算行标题": [_box("任务奖励", 300, 955)]})
        self.assertIsNone(
            daily_settlement.find_row(_page_task(vision), _frame("ds6"), ("任务奖励",))
        )

    def test_reward_overlay_is_not_the_page(self):
        vision = FakeVision(
            {
                "每日结算标题": [_box("每日结算", 285, 30)],
                "每日结算奖励提示": [_box("点击画面即可返回。", 860, 975)],
            }
        )
        task = _page_task(vision)
        self.assertTrue(daily_settlement.reward_shown(task, _frame("ds6")))
        self.assertFalse(daily_settlement.page_shown(task, _frame("ds6")))


class SettleRowFromHomeTest(unittest.TestCase):
    def _run(self, row, wanted=None, opened=True, settled=True):
        task = SimpleNamespace(log_info=lambda *_a: None)
        calls = []
        with (
            patch.object(daily_settlement, "open_page", lambda *_a: opened),
            patch.object(daily_settlement, "locate_row", lambda *_a: row),
            patch.object(
                daily_settlement,
                "settle",
                lambda *_a: calls.append("settle") or settled,
            ),
            patch.object(daily_settlement, "close_page", lambda *_a: calls.append("close") or True),
        ):
            result = daily_settlement.settle_row_from_home(
                task, "t", ("x",), lambda _f: True, wanted=wanted
            )
        return result, calls

    def test_lit_row_is_settled_then_page_closed(self):
        self.assertEqual(("settled", ["settle", "close"]), self._run(Row(733, "", "结算", True)))

    def test_grey_or_done_row_is_already(self):
        self.assertEqual(("already", ["close"]), self._run(Row(733, "", "结算", False)))
        self.assertEqual(("already", ["close"]), self._run(Row(733, "", "完成", True)))

    def test_row_without_this_tasks_part_is_already(self):
        row = Row(733, "广场－女神像祈祷 0", "结算", True)
        wanted = lambda r: (daily_settlement.goddess_count(r.text) or 0) >= 1  # noqa: E731
        self.assertEqual(("already", ["close"]), self._run(row, wanted=wanted))

    def test_page_not_opened(self):
        self.assertEqual(("no_page", []), self._run(None, opened=False))

    def test_row_missing_closes_the_page(self):
        self.assertEqual(("failed", ["close"]), self._run(None))


class SquareGoddessSettlementTest(unittest.TestCase):
    def _task(self):
        task = object.__new__(SquareGoddessTask)
        task.info_set = lambda *_a: None
        task.log_info = lambda *_a, **_k: None
        task._status_set = lambda *_a: None
        self.recorded = []
        task._record_wish = lambda: self.recorded.append(True)
        return task

    def test_settled_or_already_counts_as_the_wish(self):
        for result in ("settled", "already"):
            task = self._task()
            with patch.object(daily_settlement, "settle_row_from_home", lambda *_a, **_k: result):
                self.assertTrue(task._goddess_on_settlement_page(), result)
            self.assertEqual([True], self.recorded)

    def test_page_not_working_goes_to_the_square(self):
        for result in ("no_page", "failed"):
            task = self._task()
            with patch.object(daily_settlement, "settle_row_from_home", lambda *_a, **_k: result):
                self.assertIsNone(task._goddess_on_settlement_page(), result)
            self.assertEqual([], self.recorded)

    def test_run_stops_after_the_settlement(self):
        task = self._task()
        task.done_already_note = ""
        task._goddess_on_settlement_page = lambda: True
        task._enter_square_from_home = lambda: self.fail("went to the square")
        self.assertTrue(SquareGoddessTask.run(task))


class DailyTaskSettlementTest(unittest.TestCase):
    def test_title_only_counts_in_the_top_left_corner(self):
        frame = np.zeros((2160, 3840, 3), dtype=np.uint8)
        # The page title (4K pixels) and the home left-column word under the icon.
        self.assertTrue(DailyTask._settlement_title_in_boxes([_box("每日结算", 570, 60)], frame))
        self.assertFalse(DailyTask._settlement_title_in_boxes([_box("每日结算", 280, 590)], frame))

    def _task(self, boxes):
        task = object.__new__(DailyTask)
        task.config = {"一键收菜菜单等待秒数": 8.0}
        task.info_set = lambda *_a, **_k: None
        task.log_info = lambda *_a, **_k: None
        task.capture_frame = lambda: np.zeros((2160, 3840, 3), dtype=np.uint8)
        task._daily_ocr_boxes = lambda *_a, **_k: boxes
        task._wait_for_home_confirmation = lambda *_a, **_k: True
        task.sleep = lambda *_a, **_k: None
        task._click_reference = lambda *_a, **_k: None
        return task

    def test_business_collect_takes_the_settlement_page(self):
        task = self._task([_box("每日结算", 570, 60), _box("Lv.21 餐馆营业额现状", 600, 1220)])
        task._run_business_settlement = lambda: "settlement"
        self.assertEqual("settlement", task.run_business_collect())

    def test_settlement_collect_presses_the_restaurant_row(self):
        task = self._task([])
        task._frame_confirms_home = lambda *_a: True
        statuses = {}
        task._status_set = lambda key, value: statuses.__setitem__(key, value)
        pressed = []
        with (
            patch.object(
                daily_settlement, "locate_row", lambda _t, words, _l: Row(613, "", "结算", True)
            ),
            patch.object(
                daily_settlement, "settle", lambda _t, _l, row: pressed.append(row) or True
            ),
            patch.object(daily_settlement, "close_page", lambda *_a: True),
        ):
            self.assertTrue(task._run_business_settlement())
        self.assertEqual(1, len(pressed))
        self.assertEqual("已领取", statuses["一键收菜结果"])

    def test_grey_restaurant_row_is_nothing_to_collect(self):
        task = self._task([])
        task._frame_confirms_home = lambda *_a: True
        task._status_set = lambda *_a: None
        with (
            patch.object(daily_settlement, "locate_row", lambda *_a: Row(613, "", "结算", False)),
            patch.object(daily_settlement, "settle", lambda *_a: self.fail("pressed grey")),
            patch.object(daily_settlement, "close_page", lambda *_a: True),
        ):
            self.assertTrue(task._run_business_settlement())


class RestaurantSettlementTest(unittest.TestCase):
    def _task(self):
        task = object.__new__(RestaurantStoneTask)
        task.name = "领取常客圣石"
        task.config = {}
        task.info_set = lambda *_a: None
        task.log_info = lambda *_a, **_k: None
        task._home_only_read = lambda _f: True
        task._claim_fail = lambda stage: self.fail(f"failed at {stage}")
        return task

    def test_run_claim_takes_the_settlement_page(self):
        task = self._task()
        task._wait_for_home_confirmation = lambda *_a, **_k: True

        def opened():
            task._settlement_page = True
            return True

        task._open_business_popup = opened
        task._go_to_restaurant = lambda: self.fail("went to the restaurant")
        task._claim_on_settlement_page = lambda: True
        self.assertTrue(task.run_claim())

    def test_regulars_row_settled(self):
        task = self._task()
        pressed = []
        with (
            patch.object(daily_settlement, "locate_row", lambda *_a: Row(733, "", "结算", True)),
            patch.object(daily_settlement, "settle", lambda *_a: pressed.append(True) or True),
            patch.object(daily_settlement, "close_page", lambda *_a: True),
        ):
            self.assertTrue(task._claim_on_settlement_page())
        self.assertEqual([True], pressed)


if __name__ == "__main__":
    unittest.main()
