from aiogram import Router
from aiogram.types import Message

from bot import keyboards, texts

router = Router(name="menu")


@router.message()
async def handle_anything_else(message: Message) -> None:
    """Any other message: point the user back to the menu (and restore it if it was hidden)."""
    await message.answer(texts.USE_MENU, reply_markup=keyboards.main_menu())
