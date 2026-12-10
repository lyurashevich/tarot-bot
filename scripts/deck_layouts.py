"""How each deck's image files map to the 78 cards, and what the cards are called there.

Every deck has its files named in its own way. A deck with its own cards (Дриада,
Зеркало, Адепт Мечей) still ties each file to one of the 78 cards, so that the bot can
store and draw it; the meaning then comes from the deck's own name, not from that card.
"""

from dataclasses import dataclass

# The usual major arcana in Rider–Waite order (Strength 8, Justice 11), as in the database.
USUAL_MAJORS = [
    "Шут",
    "Маг",
    "Верховная Жрица",
    "Императрица",
    "Император",
    "Иерофант",
    "Влюблённые",
    "Колесница",
    "Сила",
    "Отшельник",
    "Колесо Фортуны",
    "Справедливость",
    "Повешенный",
    "Смерть",
    "Умеренность",
    "Дьявол",
    "Башня",
    "Звезда",
    "Луна",
    "Солнце",
    "Суд",
    "Мир",
]
NUMBER_RANKS = [
    "Туз",
    "Двойка",
    "Тройка",
    "Четвёрка",
    "Пятёрка",
    "Шестёрка",
    "Семёрка",
    "Восьмёрка",
    "Девятка",
    "Десятка",
]
SUITS = ("wands", "cups", "swords", "pentacles")


@dataclass(frozen=True)
class CardFile:
    code: str  # Card.code: major_00 .. major_21, cups_01 .. cups_14...
    # The card's name in this deck; None: the usual name from the database.
    name: str | None


@dataclass(frozen=True)
class DeckLayout:
    name: str  # shown to users
    # False for decks with their own cards: their names do not match the
    # card-of-the-day descriptions, so they are used in spreads only.
    for_daily_card: bool
    files: dict[str, CardFile]  # file name without extension -> card
    # Explicit pictures: users confirm being 18+ before choosing the deck.
    is_adult: bool = False


def _majors(stems: list[str], names: list[str] | None) -> dict[str, CardFile]:
    """`stems` (and `names`) in the usual order: the Fool, the Magician... the World."""
    assert len(stems) == 22 and (names is None or len(names) == 22)
    return {
        stem: CardFile(f"major_{number:02d}", names[number] if names else None)
        for number, stem in enumerate(stems)
    }


def _minors(
    template: str,
    suits: dict[str, tuple[str, str | None]],
    numbers: list[str],
    courts: list[tuple[str, str | None]],
) -> dict[str, CardFile]:
    """Minor arcana files named by `template` with {suit} and {rank}.

    suits: file suit -> (database suit, name in the genitive or None for usual names);
    numbers: file ranks of the ace .. ten; courts: (file rank, name) of page, knight,
    queen and king.
    """
    ranks = [(rank, NUMBER_RANKS[index]) for index, rank in enumerate(numbers)] + courts
    assert len(ranks) == 14 and sorted(suit for suit, _ in suits.values()) == sorted(SUITS)
    files = {}
    for file_suit, (suit, suit_name) in suits.items():
        for number, (file_rank, rank_name) in enumerate(ranks, start=1):
            name = f"{rank_name} {suit_name}" if suit_name else None
            files[template.format(suit=file_suit, rank=file_rank)] = CardFile(
                f"{suit}_{number:02d}", name
            )
    return files


def _english_majors(stems: str) -> list[str]:
    return [f"major_arcana_{stem}" for stem in stems.split()]


_PLAIN_NUMBERS = [str(number) for number in range(1, 11)]
_KNAVE_COURTS = [
    ("knave", "Валет"),
    ("knight", "Рыцарь"),
    ("queen", "Королева"),
    ("king", "Король"),
]

LAYOUTS: dict[str, DeckLayout] = {
    "rider_waite": DeckLayout(
        name="Райдер–Уэйт",
        for_daily_card=True,
        files=_majors(
            _english_majors(
                "fool magician priestess empress emperor hierophant lovers chariot strength"
                " hermit fortune justice hanged death temperance devil tower star moon sun"
                " judgement world"
            ),
            names=None,
        )
        | _minors(
            "minor_arcana_{suit}_{rank}",
            {suit: (suit, None) for suit in SUITS},
            ["ace", *_PLAIN_NUMBERS[1:]],
            [("page", None), ("knight", None), ("queen", None), ("king", None)],
        ),
    ),
    "fairy_russian": DeckLayout(
        name="Таро русских сказок",
        for_daily_card=False,
        # The deck numbers its trumps Marseille-style (Strength 11), and has its own
        # creatures in place of some of them: Дриада is where Justice is, and so on.
        files=_majors(
            [
                "старший_аркан_00_эльф",
                "старший_аркан_01_маг",
                "старший_аркан_02_верховная_жрица",
                "старший_аркан_03_императрица",
                "старший_аркан_04_император",
                "старший_аркан_05_верховный_жрец",
                "старший_аркан_06_влюбленные",
                "старший_аркан_07_колесница",
                "старший_аркан_11_сила",
                "старший_аркан_09_отшельник",
                "старший_аркан_10_ореада",
                "старший_аркан_08_дриада",
                "старший_аркан_12_повешенный",
                "старший_аркан_13_смерть",
                "старший_аркан_14_сильф",
                "старший_аркан_15_тролль",
                "старший_аркан_16_башня",
                "старший_аркан_17_наяда",
                "старший_аркан_18_луна",
                "старший_аркан_19_солнце",
                "старший_аркан_20_страшный_суд",
                "старший_аркан_21_шар",
            ],
            names=[
                "Эльф",
                "Маг",
                "Верховная Жрица",
                "Императрица",
                "Император",
                "Верховный Жрец",
                "Влюблённые",
                "Колесница",
                "Сила",
                "Отшельник",
                "Ореада",
                "Дриада",
                "Повешенный",
                "Смерть",
                "Сильф",
                "Тролль",
                "Башня",
                "Наяда",
                "Луна",
                "Солнце",
                "Страшный Суд",
                "Шар",
            ],
        )
        | _minors(
            "младший_аркан_{suit}_{rank}",
            # As in playing cards: acorns are clubs (wands), bells are diamonds
            # (pentacles), leaves are spades (swords), hearts are hearts (cups).
            {
                "желуди": ("wands", "Желудей"),
                "колокольчики": ("pentacles", "Колокольчиков"),
                "листья": ("swords", "Листьев"),
                "сердца": ("cups", "Сердец"),
            },
            [f"{number:02d}" for number in range(1, 11)],
            [
                ("паж", "Паж"),
                ("рыцарь", "Рыцарь"),
                ("королева", "Королева"),
                ("король", "Король"),
            ],
        ),
    ),
    "illuminati": DeckLayout(
        name="Таро Иллюминатов",
        for_daily_card=False,
        files=_majors(
            _english_majors(
                "the_fool the_magician high_priestess empress emperor hierophant the_lovers"
                " the_chariot strength the_hermit wheel_of_fortune justice the_hanged_man death"
                " temperance the_devil the_tower the_star the_moon the_sun judgement the_world"
            ),
            names=USUAL_MAJORS,
        )
        | _minors(
            "minor_arcana_{suit}_{rank}",
            {
                "wands": ("wands", "Жезлов"),
                "cups": ("cups", "Кубков"),
                "swords": ("swords", "Мечей"),
                "coins": ("pentacles", "Монет"),
            },
            _PLAIN_NUMBERS,
            [
                ("novice", "Новичок"),
                ("initiate", "Посвящённый"),
                ("adept", "Адепт"),
                ("mage", "Маг"),
            ],
        ),
    ),
    "romantic": DeckLayout(
        name="Романтическое таро",
        for_daily_card=False,
        # The file names are spelled as they came: the_hadged_man, themperance.
        files=_majors(
            _english_majors(
                "the_fool the_magician the_high_priestess the_empress the_emperor"
                " the_hierophant the_lovers the_chariot strength the_hermit the_wheel justice"
                " the_hadged_man death themperance the_devil the_tower the_star the_moon"
                " the_sun judgement the_world"
            ),
            names=USUAL_MAJORS,
        )
        | _minors(
            "minor_arcana_{suit}_{rank}",
            {
                "wands": ("wands", "Жезлов"),
                "chalices": ("cups", "Чаш"),
                "swords": ("swords", "Мечей"),
                "pentacles": ("pentacles", "Пентаклей"),
            },
            _PLAIN_NUMBERS,
            _KNAVE_COURTS,
        ),
    ),
    "manara": DeckLayout(
        name="Эротическое таро Манара",
        for_daily_card=False,
        files=_majors(
            _english_majors(
                "the_fool the_magician the_priestess the_empress the_emperor the_priest"
                " the_lovers the_chariot strength the_hermit the_mirror justice the_punishment"
                " death temperance the_devil the_tower the_stars the_moon the_sun judgement"
                " the_world"
            ),
            names=[
                *USUAL_MAJORS[:2],
                "Жрица",
                *USUAL_MAJORS[3:5],
                "Жрец",
                *USUAL_MAJORS[6:10],
                "Зеркало",
                USUAL_MAJORS[11],
                "Наказание",
                *USUAL_MAJORS[13:17],
                "Звёзды",
                *USUAL_MAJORS[18:],
            ],
        )
        | _minors(
            "minor_arcana_{suit}_{rank}",
            {
                "fire": ("wands", "Огня"),
                "water": ("cups", "Воды"),
                "air": ("swords", "Воздуха"),
                "earth": ("pentacles", "Земли"),
            },
            _PLAIN_NUMBERS,
            _KNAVE_COURTS,
        ),
        is_adult=True,
    ),
}
