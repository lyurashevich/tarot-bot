from bot.telegram_text import html_paragraphs, split_into_messages, visible_length


def test_paragraphs_are_converted_separately() -> None:
    assert html_paragraphs("Первый **жирный** & <тег>\n\n\n  \n\nВторой\nс переносом") == [
        "Первый <b>жирный</b> &amp; &lt;тег&gt;",
        "Второй\nс переносом",
    ]


def test_short_text_stays_one_message() -> None:
    assert split_into_messages(["один", "два"], limit=100) == ["один\n\nдва"]


def test_long_text_is_split_between_paragraphs() -> None:
    paragraphs = ["а" * 40, "<b>" + "б" * 40 + "</b>", "в" * 40]

    messages = split_into_messages(paragraphs, limit=100)

    # Tags do not count: the first two paragraphs (40 + 2 + 40 = 82) fit together.
    assert messages == ["а" * 40 + "\n\n<b>" + "б" * 40 + "</b>", "в" * 40]


def test_message_exactly_at_the_limit_is_not_split() -> None:
    assert split_into_messages(["а" * 49, "б" * 49], limit=100) == ["а" * 49 + "\n\n" + "б" * 49]
    assert len(split_into_messages(["а" * 49, "б" * 50], limit=100)) == 2


def test_paragraph_longer_than_the_limit_is_cut_between_words() -> None:
    paragraph = "<b>" + " ".join(["слово"] * 50) + " &amp;</b>"

    messages = split_into_messages([paragraph], limit=100)

    assert all(visible_length(message) <= 100 for message in messages)
    assert " ".join(messages) == " ".join(["слово"] * 50) + " &amp;"  # markup dropped, text kept


def test_nothing_to_send_gives_no_messages() -> None:
    assert split_into_messages([]) == []
