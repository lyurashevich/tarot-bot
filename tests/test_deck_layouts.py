from pathlib import Path

import pytest

from scripts.deck_layouts import LAYOUTS
from scripts.import_deck import EXPECTED_CODES, DeckImportError, find_card_files


@pytest.mark.parametrize("deck", sorted(LAYOUTS))
def test_every_deck_covers_each_card_once(deck: str) -> None:
    codes = [card.code for card in LAYOUTS[deck].files.values()]

    assert len(codes) == 78
    assert set(codes) == EXPECTED_CODES


@pytest.mark.parametrize("deck", sorted(set(LAYOUTS) - {"rider_waite"}))
def test_decks_with_own_cards_name_every_card_and_skip_the_card_of_the_day(deck: str) -> None:
    layout = LAYOUTS[deck]

    assert all(card.name for card in layout.files.values())
    assert len({card.name for card in layout.files.values()}) == 78
    assert not layout.for_daily_card


def test_rider_waite_keeps_the_usual_names_and_the_card_of_the_day() -> None:
    layout = LAYOUTS["rider_waite"]

    assert all(card.name is None for card in layout.files.values())
    assert layout.for_daily_card


@pytest.mark.parametrize(
    ("deck", "stem", "code", "name"),
    [
        ("fairy_russian", "старший_аркан_08_дриада", "major_11", "Дриада"),
        ("fairy_russian", "старший_аркан_11_сила", "major_08", "Сила"),
        ("fairy_russian", "старший_аркан_00_эльф", "major_00", "Эльф"),
        ("fairy_russian", "младший_аркан_желуди_01", "wands_01", "Туз Желудей"),
        ("fairy_russian", "младший_аркан_сердца_королева", "cups_13", "Королева Сердец"),
        ("illuminati", "minor_arcana_coins_adept", "pentacles_13", "Адепт Монет"),
        ("illuminati", "major_arcana_wheel_of_fortune", "major_10", "Колесо Фортуны"),
        ("romantic", "major_arcana_the_hadged_man", "major_12", "Повешенный"),
        ("romantic", "minor_arcana_chalices_knave", "cups_11", "Валет Чаш"),
        ("manara", "major_arcana_the_mirror", "major_10", "Зеркало"),
        ("manara", "major_arcana_the_punishment", "major_12", "Наказание"),
        ("manara", "minor_arcana_fire_10", "wands_10", "Десятка Огня"),
        ("rider_waite", "minor_arcana_swords_ace", "swords_01", None),
    ],
)
def test_file_maps_to_card_and_name(deck: str, stem: str, code: str, name: str | None) -> None:
    card = LAYOUTS[deck].files[stem]

    assert (card.code, card.name) == (code, name)


def _make_deck(folder: Path, stems: list[str]) -> None:
    for stem in stems:
        (folder / f"{stem}.jpg").write_bytes(b"")


def test_finds_all_files_of_a_deck(tmp_path: Path) -> None:
    layout = LAYOUTS["fairy_russian"]
    _make_deck(tmp_path, list(layout.files))
    (tmp_path / "notes.txt").write_text("not an image")

    files = find_card_files(tmp_path, layout)

    assert files.keys() == EXPECTED_CODES
    assert files["major_11"].path.name == "старший_аркан_08_дриада.jpg"
    assert files["major_11"].name == "Дриада"


def test_missing_and_unknown_files_are_reported(tmp_path: Path) -> None:
    layout = LAYOUTS["manara"]
    _make_deck(tmp_path, [stem for stem in layout.files if stem != "major_arcana_the_mirror"])
    _make_deck(tmp_path, ["major_arcana_the_wheel"])

    with pytest.raises(DeckImportError) as error:
        find_card_files(tmp_path, layout)

    assert "major_arcana_the_wheel.jpg" in str(error.value)
    assert "major_10" in str(error.value)
