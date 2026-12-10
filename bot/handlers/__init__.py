from aiogram import Router

from bot.handlers import daily_card, deck, menu, spread, start, subscription


def build_router() -> Router:
    """Collect all handler routers into one root router."""
    router = Router(name="root")
    # First: while a question is awaited, it sees every message before the others
    # (and lets menu buttons and commands through after cancelling the wait).
    router.include_router(spread.router)
    router.include_router(start.router)
    router.include_router(daily_card.router)
    router.include_router(subscription.router)
    router.include_router(deck.router)
    # Last: its catch-all handler answers any message the routers above did not handle.
    router.include_router(menu.router)
    return router
