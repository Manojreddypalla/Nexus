"""Load related library-card data in batches instead of querying per card."""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select

from app.models.core import Artwork, ExternalIdentifier, ProviderLibrary, Rating
from app.models.gaming import Game, GamingSession
from app.models.provider_gaming import GameProviderOwnership
from app.models.reading import ReadingSeries
from app.models.watching import Movie, TelevisionSeries, WatchProgress
from app.services.reading_service import reading_states


@dataclass
class SummaryData:
    artworks: dict = field(default_factory=lambda: defaultdict(list))
    ratings: dict = field(default_factory=dict)
    sources: dict = field(default_factory=lambda: defaultdict(set))
    games: dict = field(default_factory=dict)
    active_games: set = field(default_factory=set)
    ownerships: dict = field(default_factory=lambda: defaultdict(list))
    movies: dict = field(default_factory=dict)
    television: dict = field(default_factory=dict)
    watch_progress: dict = field(default_factory=dict)
    reading_series: dict = field(default_factory=dict)
    reading: dict[str, Any] = field(default_factory=dict)
    provider_libraries: dict = field(default_factory=dict)


def load_summary_data(db, items):
    data = SummaryData()
    if not items:
        return data
    ids = [item.id for item in items]
    for art in db.scalars(select(Artwork).where(Artwork.library_item_id.in_(ids))):
        data.artworks[art.library_item_id].append(art)
    for rating in db.scalars(select(Rating).where(Rating.library_item_id.in_(ids))):
        data.ratings[(rating.user_id, rating.library_item_id)] = rating
    for item_id, provider in db.execute(select(ExternalIdentifier.library_item_id, ExternalIdentifier.provider_type).where(ExternalIdentifier.library_item_id.in_(ids))):
        data.sources[item_id].add(provider)

    game_ids = [item.id for item in items if item.media_type == "game"]
    if game_ids:
        data.games = {game.library_item_id: game for game in db.scalars(select(Game).where(Game.library_item_id.in_(game_ids)))}
        data.active_games = set(db.scalars(select(GamingSession.game_id).where(GamingSession.game_id.in_(game_ids), GamingSession.is_active.is_(True))))
        for ownership in db.scalars(select(GameProviderOwnership).where(GameProviderOwnership.game_id.in_(game_ids))):
            data.ownerships[ownership.game_id].append(ownership)

    movie_ids = [item.id for item in items if item.media_type == "movie"]
    tv_ids = [item.id for item in items if item.media_type in ("tv_show", "anime")]
    if movie_ids:
        data.movies = {movie.library_item_id: movie for movie in db.scalars(select(Movie).where(Movie.library_item_id.in_(movie_ids)))}
    if tv_ids:
        data.television = {series.library_item_id: series for series in db.scalars(select(TelevisionSeries).where(TelevisionSeries.library_item_id.in_(tv_ids)))}
    if movie_ids or tv_ids:
        for progress in db.scalars(select(WatchProgress).where(WatchProgress.library_item_id.in_(movie_ids + tv_ids), WatchProgress.episode_id.is_(None))):
            data.watch_progress.setdefault((progress.user_id, progress.library_item_id), progress)
        library_ids = {item.provider_library_id for item in items if item.provider_library_id}
        if library_ids:
            data.provider_libraries = {library.id: library for library in db.scalars(select(ProviderLibrary).where(ProviderLibrary.id.in_(library_ids)))}

    reading_items = [item for item in items if item.media_type in ("manga", "comic")]
    if reading_items:
        reading_ids = [item.id for item in reading_items]
        data.reading_series = {series.library_item_id: series for series in db.scalars(select(ReadingSeries).where(ReadingSeries.library_item_id.in_(reading_ids)))}
        for user_id in {item.user_id for item in reading_items}:
            data.reading.update(reading_states(db, user_id, [item for item in reading_items if item.user_id == user_id]))
    return data
