"""The home 「每日结算」 page (the 2026-12-03 update's replacement for 经营管理).

The same home icon (165,262), now labelled 每日结算, opens a whole page
instead of the 经营管理 popup (live 1080p 2026-12-03).  Each row has its
button in one column on the right (x≈1725-1805):

* 狩猎场 / 哥布林遗迹 / 史莱姆王国 / 圣石洞穴: hunt counts and 「狩猎」;
* 「Lv.N 餐馆营业额现状」 + 结算: what 一键收菜 collected (pressing it also
  completes the daily task 结算格鲁菲餐厅营业额);
* 「格鲁菲餐厅 / 常客」 + 结算: the regulars' sacred stones (领取常客圣石);
* 「玩法奖励」 (天赋技能-派遣, 末日之书, 恶魔城, 广场-女神像祈祷 N) + 结算:
  pressing it with 女神像祈祷 1 completed 「向女神像许愿 1/1」 without going
  to the square;
* 「任务奖励」 + 领取, the free 抽抽乐 rows + 抽抽乐.

A press shows 「REWARD 获得N种 … 点击画面即可返回。」; a settled row's
button goes dark grey (mean gray ≈80 against ≈200) and the row moves to the
bottom of the list, so rows are found by their title, never by place.  The
「一键进行」 button at the bottom can cost a currency (it showed 「20」 once):
never pressed here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

import numpy as np

from src.tasks import business_entry
from src.utils.mouse_guard import clock as monotonic  # 等鼠标、等游戏出画面的时间不算
from src.utils.ocr_utils import keyword_match_count
from src.utils.press_next import Next, press_next

REFERENCE_WIDTH, REFERENCE_HEIGHT = 1920, 1080

ENTRY_POINT = business_entry.ENTRY_POINT
LABEL_POINT = business_entry.LABEL_POINT
PAGE_TITLE = ("每日结算",)
# Title 「每日结算」 at x 285-412, y 30-70 (the back arrow left of it).
TITLE_ROI = (220, 10, 320, 80)
# Row titles: left column, between the top bar and the bottom 一键进行 bar.
TITLE_COLUMN_ROI = (250, 95, 700, 885)
# Only rows whose button is wholly in view are pressed: the list ends at
# y≈980 and 「一键进行」 (x 1415-1815, y 1000-1050) lies right under the
# button column, so a half-hidden row is scrolled up first instead.
TITLE_Y_MIN, TITLE_Y_MAX = 114, 917
# A row: its title line is ~22 px above the button's centre; the whole row
# runs from 30 px above the title to 75 px below it.
BUTTON_BELOW_TITLE = 22
ROW_ABOVE_TITLE, ROW_BELOW_TITLE = 30, 75
BUTTON_LEFT, BUTTON_RIGHT = 1725, 1802
BUTTON_HALF_HEIGHT = 36
# Enabled 结算 is light grey (gray ≥170 on ~80 % of it), settled is dark.
BUTTON_BRIGHT_GRAY = 170
BUTTON_ENABLED_MIN_RATIO = 0.4
SETTLE_WORDS = ("结算",)
DONE_WORDS = ("完成",)
REWARD_ROI = (560, 280, 800, 130)  # REWARD (y≈334) / 获得N种 (y≈380)
REWARD_TAP_ROI = (660, 960, 600, 60)  # 点击画面即可返回。
REWARD_WORDS = ("REWARD", "获得")
REWARD_TAP_WORDS = ("点击画面即可返回",)
DISMISS_POINT = (960, 990)
BACK_POINT = (172, 50)
# Mouse wheel over the list (not over a button) when a row is below the fold.
SCROLL_POINT = (1000 / REFERENCE_WIDTH, 560 / REFERENCE_HEIGHT)
SCROLL_ROUNDS = 3
PAGE_LOOK_SECONDS = 4.0
REWARD_LOOK_SECONDS = 4.0

RESTAURANT_ROW = ("餐馆营业额",)
REGULARS_ROW = ("格鲁菲餐厅",)
PLAY_REWARD_ROW = ("玩法奖励",)
GODDESS_COUNT = re.compile(r"女神像\D{0,6}(\d+)")


@dataclass(frozen=True)
class Row:
    title_y: int  # reference y of the row title
    text: str  # everything read on the row
    button: str  # the button's word (结算 / 完成 / 领取 …), "" when unread
    enabled: bool

    @property
    def button_point(self) -> tuple[int, int]:
        return ((BUTTON_LEFT + BUTTON_RIGHT) // 2, self.title_y + BUTTON_BELOW_TITLE)


def _vision(task):
    quick = getattr(task, "_quick_vision", None)
    if quick is not None:
        return quick()
    vision = getattr(task, "_daily_settlement_vision", None)
    if vision is None:
        from src.tasks.map_trade.vision import Vision

        vision = Vision(task)
        task._daily_settlement_vision = vision
    return vision


def _rel(point: tuple[int, int]) -> tuple[float, float]:
    """A reference point as the relative position operate_click takes."""
    return point[0] / REFERENCE_WIDTH, point[1] / REFERENCE_HEIGHT


def _reference_boxes(task, frame, roi: tuple[int, int, int, int], name: str) -> list:
    """OCR a reference ROI; boxes in reference coordinates as (text, x, y, w, h)."""
    height, width = frame.shape[:2]
    sx, sy = REFERENCE_WIDTH / max(1, width), REFERENCE_HEIGHT / max(1, height)
    out = []
    x, y, w, h = roi
    # relative_roi, not roi=: Vision's roi= is in its own map-trade reference
    # size, and these ROIs are 1920x1080 (live 2026-12-03: roi= read a box
    # 1.5x too big and shifted, 「格鲁菲餐厅」 came back as 「餐厅」).
    relative = (
        x / REFERENCE_WIDTH,
        y / REFERENCE_HEIGHT,
        min(1.0, (x + w) / REFERENCE_WIDTH),
        min(1.0, (y + h) / REFERENCE_HEIGHT),
    )
    for box in _vision(task).ocr_boxes(frame, name, relative_roi=relative) or []:
        if getattr(box, "x", None) is None:
            continue
        out.append(
            (
                str(getattr(box, "name", "") or ""),
                float(box.x) * sx,
                float(box.y) * sy,
                float(box.width) * sx,
                float(box.height) * sy,
            )
        )
    return out


def _text(boxes: list) -> str:
    return " ".join(text for text, *_ in boxes if text)


def page_shown(task, frame) -> bool:
    """The 每日结算 page title is up (and no REWARD overlay over it)."""
    text = _text(_reference_boxes(task, frame, TITLE_ROI, "每日结算标题"))
    task.info_set("每日结算标题 OCR", text or "-")
    return keyword_match_count(text, PAGE_TITLE) >= 1 and not reward_shown(task, frame)


def reward_shown(task, frame) -> bool:
    text = _text(_reference_boxes(task, frame, REWARD_TAP_ROI, "每日结算奖励提示"))
    if keyword_match_count(text, REWARD_TAP_WORDS) >= 1:
        return True
    text = _text(_reference_boxes(task, frame, REWARD_ROI, "每日结算奖励"))
    return keyword_match_count(text, REWARD_WORDS) >= 1


def button_enabled(frame, title_y: int) -> bool:
    height, width = frame.shape[:2]
    sx, sy = width / REFERENCE_WIDTH, height / REFERENCE_HEIGHT
    centre = title_y + BUTTON_BELOW_TITLE
    top = max(0, round((centre - BUTTON_HALF_HEIGHT) * sy))
    bottom = min(height, round((centre + BUTTON_HALF_HEIGHT) * sy))
    left, right = round(BUTTON_LEFT * sx), min(width, round(BUTTON_RIGHT * sx))
    crop = frame[top:bottom, left:right]
    if crop.size == 0:
        return False
    gray = crop.mean(axis=2) if crop.ndim == 3 else crop
    return float(np.mean(gray >= BUTTON_BRIGHT_GRAY)) >= BUTTON_ENABLED_MIN_RATIO


def find_row(task, frame, title_words: tuple[str, ...]) -> Row | None:
    titles = _reference_boxes(task, frame, TITLE_COLUMN_ROI, "每日结算行标题")
    task.info_set(
        "每日结算行标题 OCR",
        " ".join(f"{t}@{round(y + h / 2)}" for t, _x, y, _w, h in titles) or "-",
    )
    for text, _x, y, _w, h in titles:
        if keyword_match_count(text, title_words) < 1:
            continue
        title_y = round(y + h / 2)
        if not TITLE_Y_MIN <= title_y <= TITLE_Y_MAX:
            continue
        row_roi = (250, max(95, title_y - ROW_ABOVE_TITLE), 1470, ROW_ABOVE_TITLE + ROW_BELOW_TITLE)
        row_text = _text(_reference_boxes(task, frame, row_roi, "每日结算行"))
        button_roi = (
            BUTTON_LEFT - 5,
            title_y + BUTTON_BELOW_TITLE - BUTTON_HALF_HEIGHT - 4,
            BUTTON_RIGHT - BUTTON_LEFT + 10,
            2 * BUTTON_HALF_HEIGHT + 8,
        )
        button = _text(_reference_boxes(task, frame, button_roi, "每日结算按钮"))
        return Row(title_y, row_text or text, button, button_enabled(frame, title_y))
    return None


def goddess_count(row_text: str) -> int | None:
    """The 「广场-女神像祈祷 N」 count on the 玩法奖励 row (None: not read)."""
    match = GODDESS_COUNT.search(str(row_text or "").replace(" ", ""))
    return int(match.group(1)) if match else None


def open_page(task, label: str, home_seen: Callable[[object], object]) -> bool:
    """From 主页, press 每日结算 until its page shows (shared remedies)."""
    outcome = press_next(
        f"{label}：每日结算",
        lambda: task.operate_click(*_rel(ENTRY_POINT), after_sleep=1.2),
        [
            Next("每日结算页", lambda frame: page_shown(task, frame), goal=True),
            Next("主页", home_seen, before=True),
        ],
        capture=task.capture_frame,
        sleep=task.sleep,
        log=task.log_info,
        fixed=lambda: task.operate_click(*_rel(LABEL_POINT), after_sleep=1.2),
        timeout=PAGE_LOOK_SECONDS,
        clock=lambda: monotonic(),
    )
    if outcome:
        return True
    task.log_info(f"{label}：点了每日结算，没认出每日结算页，画面是{outcome.screen}。")
    return False


def locate_row(task, title_words: tuple[str, ...], label: str) -> Row | None:
    """The row on screen, scrolling the list down while it is not."""
    row = find_row(task, task.capture_frame(), title_words)
    for _round in range(SCROLL_ROUNDS):
        if row is not None:
            break
        task.scroll_client(SCROLL_POINT, -1, count=3, interval=0.05, after_sleep=0.8)
        row = find_row(task, task.capture_frame(), title_words)
    if row is None:
        task.log_info(f"{label}：每日结算页上没找到「{'/'.join(title_words)}」这一行。")
    else:
        state = "可按" if row.enabled else "灰"
        task.info_set(f"{label}每日结算行", f"{row.text} | 按钮 {row.button or '-'} | {state}")
    return row


def settle(task, label: str, row: Row) -> bool:
    """Press the row's 结算 until REWARD shows, then tap the reward away."""
    point = row.button_point

    def still_settleable(frame) -> bool:
        return page_shown(task, frame) and button_enabled(frame, row.title_y)

    pressed = press_next(
        f"{label}：结算",
        lambda: task.operate_click(*_rel(point), after_sleep=1.0),
        [
            Next("奖励", lambda frame: reward_shown(task, frame), goal=True),
            Next("每日结算页", still_settleable, before=True),
        ],
        capture=task.capture_frame,
        sleep=task.sleep,
        log=task.log_info,
        timeout=REWARD_LOOK_SECONDS,
        clock=lambda: monotonic(),
    )
    if not pressed:
        task.log_info(f"{label}：按了结算没看到奖励，画面是{pressed.screen}。")
        return False
    dismissed = press_next(
        f"{label}：关闭奖励",
        lambda: task.operate_click(*_rel(DISMISS_POINT), after_sleep=1.0),
        [
            Next("每日结算页", lambda frame: page_shown(task, frame), goal=True),
            Next("奖励", lambda frame: reward_shown(task, frame), before=True),
        ],
        capture=task.capture_frame,
        sleep=task.sleep,
        log=task.log_info,
        timeout=REWARD_LOOK_SECONDS,
        clock=lambda: monotonic(),
    )
    if not dismissed:
        # The reward was taken; what is left is only the overlay, which the
        # way home closes too.
        task.log_info(f"{label}：奖励已领，关奖励画面没确认，交给返回主页。")
    return True


def close_page(task, label: str, home_seen: Callable[[object], object]) -> bool:
    """Back to 主页: the page's back arrow, then the shared way home."""
    outcome = press_next(
        f"{label}：每日结算返回",
        lambda: task.operate_click(*_rel(BACK_POINT), after_sleep=1.2),
        [
            Next("主页", home_seen, goal=True),
            Next("每日结算页", lambda frame: page_shown(task, frame), before=True),
        ],
        capture=task.capture_frame,
        sleep=task.sleep,
        log=task.log_info,
        timeout=PAGE_LOOK_SECONDS,
        clock=lambda: monotonic(),
    )
    if outcome:
        return True
    from src.tasks.recovery import recover_to_home

    return bool(recover_to_home(task))


def settle_row_from_home(
    task,
    label: str,
    title_words: tuple[str, ...],
    home_seen: Callable[[object], object],
    wanted: Callable[[Row], bool] | None = None,
) -> str:
    """Open 每日结算, settle one row, go home.

    Returns ``"settled"``, ``"already"`` (the button is grey or reads 完成, or
    ``wanted`` says there is nothing for this task on the row), ``"no_page"``
    (the page did not open: the caller may try its old way) or ``"failed"``.
    """
    # 有备案：press_next 里补按图标、再点下面的字；调用方还有旧的走法
    if not open_page(task, label, home_seen):  # 有备案：见上一行
        return "no_page"
    row = locate_row(task, title_words, label)
    if row is None:
        close_page(task, label, home_seen)
        return "failed"
    if (
        keyword_match_count(row.button, DONE_WORDS) >= 1
        or not row.enabled
        or (wanted is not None and not wanted(row))
    ):
        result = "already"
    else:
        result = "settled" if settle(task, label, row) else "failed"
    # 返回键没回主页时 close_page 里已走通用回主页
    if not close_page(task, label, home_seen):  # 有备案：通用回主页
        task.log_info(f"{label}：每日结算页没能回到主页。")
        return "failed"
    return result
