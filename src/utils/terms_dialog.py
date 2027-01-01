"""The game's 「同意《棕色尘埃2》使用条款」 dialog, read from OCR boxes.

The player's own agreement (全部同意 → 开始游戏): the tool never presses
anything on it, and never Esc either.  Esc there closes the game at once,
without the quit dialog (live 4K 桌面分身 2026-12-06 19:19:15: 领取邮件 started
after the clone job's 10-minute login wait ran out, its way home pressed Esc
on this dialog and the game window was gone 1 s later).

The auto-login (AutoLoginTask) and the way home (recovery.py) both ask here.
"""

from __future__ import annotations

from src.utils.ocr_utils import normalize_ocr_text

# 简中 「同意《棕色尘埃2》使用条款」 (live 4K 2026-10-10 and 2026-12-06), 繁中
# 「同意《棕色塵埃2》使用條款」, and the same in the other client languages.
TERMS_WORDS = ("使用条款", "使用條款", "服务条款", "服務條款", "利用規約", "이용약관", "termsof")
AGREE_WORDS = ("同意", "동의", "agree")
AGREE_ALL_WORDS = ("全部同意", "すべて同意", "모두동의", "agreeall", "agreetoall")
# What the dialog asks the player, also shown when a run stops on it.
TERMS_MESSAGE = (
    "游戏在问你是否同意《棕色尘埃2》使用条款。这要你本人同意，"
    "工具不会替你按「全部同意」或「开始游戏」；请自己看过后按下去，按完工具会接着登录。"
)


# The game's 「确认年龄」 dialog (出生年月日 + 确认), new with v2.40.16: live
# 2026-12-08 on win4090 it came up once before the title.  The birth date is
# the player's own: nothing is typed or pressed anywhere (auto-login and the
# way home), the player is told, like the terms dialog.
AGE_WORDS = (
    "确认年龄",
    "確認年齡",
    "出生日期",
    "生年月日",
    "생년월일",
    "dateofbirth",
    "birthdate",
)
AGE_MESSAGE = (
    "游戏在让你确认年龄（填出生年月日）。这要你本人填，"
    "工具不会替你填日期或按「确认」；请自己填好按确认，按完工具会接着登录。"
)


def age_shown(boxes) -> bool:
    """The 确认年龄 dialog: its title or the birth-date line."""
    text = normalize_ocr_text(" ".join(str(getattr(box, "name", "")) for box in boxes or ()))
    return any(word in text for word in AGE_WORDS)


def shown(boxes) -> bool:
    """「全部同意」, or a terms title together with 「同意」.

    The title screen's own 使用条款 / 隐私政策 links alone are not the dialog:
    there is nothing to agree to there.
    """
    text = normalize_ocr_text(" ".join(str(getattr(box, "name", "")) for box in boxes or ()))
    if any(word in text for word in AGREE_ALL_WORDS):
        return True
    return any(word in text for word in TERMS_WORDS) and any(word in text for word in AGREE_WORDS)
