"""All user-facing texts. Messages use Telegram HTML markup."""

from datetime import time

# Main menu buttons. Handlers match incoming messages against these exact strings.
BUTTON_DAILY_CARD = "🃏 Карта дня"
BUTTON_SPREAD = "🔮 Расклад"
BUTTON_YES_NO = "✨ Да / Нет"
BUTTON_SUBSCRIPTION = "🔔 Подписка"
MENU_BUTTONS = (BUTTON_DAILY_CARD, BUTTON_SPREAD, BUTTON_YES_NO, BUTTON_SUBSCRIPTION)

WELCOME = (
    "Добро пожаловать в «Шёпот Арканов» 🌙\n"
    "\n"
    "Карты не решают за тебя — они помогают услышать то, что ты уже чувствуешь.\n"
    "\n"
    "🃏 <b>Карта дня</b> — одна карта-подсказка на сегодня.\n"
    "🔮 <b>Расклад</b> — задай вопрос, и три карты ответят на него вместе.\n"
    "✨ <b>Да / Нет</b> — короткий ответ одной картой.\n"
    "🔔 <b>Подписка</b> — карта дня будет приходить к тебе сама каждый день.\n"
    "\n"
    "<i>Трактовки карт — повод задуматься, а не руководство к действию.</i>\n"
    "\n"
    "С чего начнём? 👇"
)

USE_MENU = "Выбери, что тебе нужно, в меню ниже 👇"

DAILY_CARD_ALREADY_DRAWN = "Карта дня на сегодня у тебя уже есть, приходи завтра 🌟"
SOMETHING_WENT_WRONG = "Что-то пошло не так 😔 Попробуй чуть позже."


def daily_card_header(card_name_html: str, is_reversed: bool) -> str:
    position = " (перевёрнутая)" if is_reversed else ""
    return f"🃏 <b>Карта дня: {card_name_html}</b>{position}"


def yes_no_header(card_name_html: str, is_reversed: bool) -> str:
    position = " (перевёрнутая)" if is_reversed else ""
    return f"✨ <b>{card_name_html}</b>{position}"


BUTTON_SUBSCRIBE = "🔔 Подписаться"
BUTTON_UNSUBSCRIBE = "🔕 Отписаться"


def subscription_status(is_subscribed: bool, broadcast_time: time) -> str:
    at = f"{broadcast_time.hour}:{broadcast_time.minute:02d}"
    if is_subscribed:
        return f"Подписка включена ✅ Карта дня будет приходить каждый день в {at}."
    return f"Подписка выключена. Включи и карта дня будет приходить сама каждый день в {at}."


SPREAD_ASK_QUESTION = (
    "Задай вопрос, который тебя волнует, — одним сообщением, текстом или голосовым.\n"
    "Например: «Что мне ждать от новой работы?»"
)
SPREAD_QUESTION_TOO_SHORT = "Вопрос получился совсем коротким — расскажи чуть подробнее."
SPREAD_QUESTION_TOO_LONG = "Вопрос получился длинным — постарайся уложиться в {limit} символов."
SPREAD_TEXT_ONLY = "Задай вопрос текстом или голосовым, пожалуйста 🙏"
VOICE_TOO_SHORT = "Голосовое получилось совсем коротким — расскажи чуть подробнее."
VOICE_TOO_LONG = "Голосовое получилось длинным — постарайся уложиться в {limit} секунд."
VOICE_NOT_RECOGNIZED = (
    "Не получилось разобрать голосовое 😔 Попробуй ещё раз или напиши вопрос текстом."
)
# {question} is escaped HTML.
VOICE_HEARD = "Твой вопрос: «{question}»"
SPREAD_IN_PROGRESS = "Вопрос принят ✨ Раскладываю карты — скоро будет ответ."
YES_NO_ASK_QUESTION = (
    "Задай вопрос, на который можно ответить «да» или «нет», — текстом или голосовым.\n"
    "Например: «Стоит ли мне менять работу этой осенью?»"
)
YES_NO_IN_PROGRESS = "Вопрос принят ✨ Тяну карту — скоро будет ответ."
SPREAD_BUSY = (
    "Я ещё раскладываю карты для твоего прошлого вопроса 🔮 "
    "Дождись ответа — и сможешь задать новый."
)
SPREAD_AI_UNAVAILABLE = "Карты сейчас молчат 😔 Попробуй задать вопрос чуть позже."

# Shown in Telegram before the user presses "Start" (up to 512 characters).
BOT_DESCRIPTION = (
    "Шёпот Арканов — бот для гаданий на таро 🌙\n"
    "\n"
    "🃏 Карта дня — одна подсказка на сегодня\n"
    "🔮 Расклад из трёх карт — ответ на твой вопрос\n"
    "✨ Да / Нет — короткий ответ одной картой\n"
    "🔔 Ежедневная карта по подписке\n"
    "\n"
    "Нажми «Запустить», чтобы начать."
)
# Shown in the bot's profile and in shared links (up to 120 characters).
BOT_SHORT_DESCRIPTION = "Карта дня и расклады на таро с трактовкой 🌙"

COMMAND_START = "Главное меню"
