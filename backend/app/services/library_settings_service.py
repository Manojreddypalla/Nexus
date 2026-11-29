from sqlalchemy import select

from app.models.core import LibraryItem, User, UserPreference


def update_library_settings(db, user_id, scope, changes):
    # Serialize preference patches for one account, including first creation.
    db.scalar(select(User).where(User.id == user_id).with_for_update())
    preferences = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    if preferences is None:
        preferences = UserPreference(user_id=user_id, library_settings={})
        db.add(preferences)
    current = preferences.library_settings or {}
    settings = {**current.get(scope, {}), **changes}
    preferences.library_settings = {**current, scope: settings}
    db.commit()
    return settings


def game_order_key(item):
    return (item.custom_sort_position is None, item.custom_sort_position or 0, item.title.casefold(), item.id)


def move_game(db, user_id, item_id, placement, target_id=None):
    db.scalar(select(User).where(User.id == user_id).with_for_update())
    games = list(db.scalars(select(LibraryItem).where(LibraryItem.user_id == user_id, LibraryItem.media_type == "game")))
    games.sort(key=game_order_key)
    by_id = {game.id: game for game in games}
    if item_id not in by_id:
        raise ValueError("Game not found")
    if placement in ("before", "after") and (target_id not in by_id or target_id == item_id):
        raise ValueError("Choose a different game from your library as the destination")
    moving = by_id[item_id]
    previous_position = games.index(moving)
    games.remove(moving)
    if placement == "top":
        position = 0
    elif placement == "bottom":
        position = len(games)
    elif placement == "up":
        position = max(0, previous_position - 1)
    elif placement == "down":
        position = min(len(games), previous_position + 1)
    else:
        position = games.index(by_id[target_id]) + (placement == "after")
    games.insert(position, moving)
    for index, game in enumerate(games):
        game.custom_sort_position = index
    db.commit()
    return [game.id for game in games]
