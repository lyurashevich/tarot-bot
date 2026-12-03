import pytest

from bot.ai import AIUnavailableError, Completion, Prompt
from bot.db.models import Arcana, Card
from bot.services.spread import DrawnSpreadCard, interpret_spread, interpret_yes_no
from bot.telegram_text import CAPTION_LIMIT, MESSAGE_LIMIT, visible_length


class FakeAI:
    def __init__(self, answer: str | Exception) -> None:
        self._answer = answer
        self.prompts: list[Prompt] = []

    async def generate(self, prompt: Prompt) -> Completion:
        self.prompts.append(prompt)
        if isinstance(self._answer, Exception):
            raise self._answer
        return Completion(text=self._answer, provider="fake", model="fake-model")


def _drawn(name: str, is_reversed: bool) -> DrawnSpreadCard:
    card = Card(code="x", name_ru=name, arcana=Arcana.MAJOR, suit=None, number=0)
    return DrawnSpreadCard(card=card, is_reversed=is_reversed, file_id="file")


CARDS = [_drawn("Звезда", False), _drawn("Луна", True), _drawn("Солнце", False)]


async def test_question_and_cards_in_order_go_into_the_prompt() -> None:
    ai = FakeAI("Ответ")

    await interpret_spread(ai, "  Что меня ждёт?  ", CARDS)

    [prompt] = ai.prompts
    assert "«Что меня ждёт?»" in prompt.user
    assert prompt.user.index("1. Звезда — прямое") < prompt.user.index("2. Луна — перевёрнутое")
    assert "3. Солнце — прямое" in prompt.user


async def test_answer_becomes_telegram_html() -> None:
    ai = FakeAI("Карты **говорят** <да>.\n\nИ ещё абзац.")

    assert await interpret_spread(ai, "вопрос", CARDS) == [
        "Карты <b>говорят</b> &lt;да&gt;.\n\nИ ещё абзац."
    ]


async def test_very_long_answer_is_split_into_several_messages() -> None:
    ai = FakeAI("\n\n".join(["абзац " * 300] * 4))  # about 7200 characters

    messages = await interpret_spread(ai, "вопрос", CARDS)

    assert len(messages) > 1
    assert all(visible_length(message) <= MESSAGE_LIMIT for message in messages)


async def test_ai_failure_reaches_the_caller() -> None:
    ai = FakeAI(AIUnavailableError("no provider answered"))

    with pytest.raises(AIUnavailableError):
        await interpret_spread(ai, "вопрос", CARDS)


# --- yes/no -------------------------------------------------------------------


async def test_yes_no_prompt_has_question_and_card() -> None:
    ai = FakeAI("Ответ")

    await interpret_yes_no(ai, "  Он мне напишет?  ", _drawn("Луна", True))

    [prompt] = ai.prompts
    assert "«Он мне напишет?»" in prompt.user
    assert "Луна — перевёрнутое положение" in prompt.user


async def test_yes_no_answer_is_a_caption_under_the_card_name() -> None:
    ai = FakeAI("**Скорее да.** Карта <за> тебя.\n\nСовет.")

    answer = await interpret_yes_no(ai, "вопрос", _drawn("Сила & Мощь", True))

    assert answer.caption == (
        "✨ <b>Сила &amp; Мощь</b> (перевёрнутая)\n\n"
        "<b>Скорее да.</b> Карта &lt;за&gt; тебя.\n\nСовет."
    )
    assert answer.rest == []


async def test_yes_no_answer_too_long_for_a_caption_goes_on_in_a_message() -> None:
    ai = FakeAI("Первый абзац.\n\n" + "слово " * 300)  # second paragraph ~1800 characters

    answer = await interpret_yes_no(ai, "вопрос", _drawn("Звезда", False))

    assert answer.caption == "✨ <b>Звезда</b>\n\nПервый абзац."
    assert len(answer.rest) == 1
    assert visible_length(answer.caption) <= CAPTION_LIMIT


async def test_yes_no_ai_failure_reaches_the_caller() -> None:
    ai = FakeAI(AIUnavailableError("no provider answered"))

    with pytest.raises(AIUnavailableError):
        await interpret_yes_no(ai, "вопрос", _drawn("Звезда", False))
