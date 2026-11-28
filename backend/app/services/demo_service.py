from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.core import (
    Artwork,
    Collection,
    CollectionItem,
    LibraryItem,
    Rating,
    Review,
    UserPreference,
)
from app.models.gaming import Game, GamingSession, PlaytimeAdjustment
from app.models.infrastructure import ActivityEvent
from app.models.reading import Book, ReadingProgress, ReadingSeries, ReadingSession
from app.models.watching import Episode, Movie, Season, TelevisionSeries, WatchProgress, WatchSession
from app.services.playtime_service import recalculate_game_playtime


def _svg_cover_data_url(title: str, subtitle: str, accent: str, bg2: str = "#111827") -> str:
    # Lightweight deterministic placeholder URL handled cleanly by frontend fallback or inline SVG
    return f"demo://{accent.lstrip('#')}/{bg2.lstrip('#')}"


def seed_demo_data(db: Session, user_id: str) -> dict:
    existing = db.scalar(select(LibraryItem.id).where(LibraryItem.user_id == user_id, LibraryItem.is_demo.is_(True)).limit(1))
    if existing:
        return {"seeded": False, "message": "Demo data already present"}

    now = datetime.now(timezone.utc)
    items_by_title = {}

    # 1. Games (11 requested titles)
    demo_games = [
        {
            "title": "Red Dead Redemption 2",
            "developer": "Rockstar Games",
            "publisher": "Rockstar Games",
            "release_date": "2019-11-05",
            "genres": ["Action", "Adventure", "Open World"],
            "status": "completed",
            "source": "steam",
            "steam_appid": 1174180,
            "steam_hours": 215,
            "extra_hours": 50,
            "extra_reason": "Played 50h on Rockstar Launcher before buying on Steam",
            "rating": 9.8,
            "favorite": True,
            "description": "Arthur Morgan and the Van der Linde gang flee across America in 1899 in a sweeping tale of loyalty and survival.",
        },
        {
            "title": "GTA V",
            "developer": "Rockstar North",
            "publisher": "Rockstar Games",
            "release_date": "2015-04-14",
            "genres": ["Action", "Open World"],
            "status": "completed",
            "source": "steam",
            "steam_appid": 271590,
            "steam_hours": 142,
            "extra_hours": 0,
            "rating": 9.0,
            "favorite": False,
            "description": "Three very different criminals plot their own chances of survival and success in Los Santos.",
        },
        {
            "title": "GTA IV",
            "developer": "Rockstar North",
            "publisher": "Rockstar Games",
            "release_date": "2008-12-02",
            "genres": ["Action", "Open World"],
            "status": "completed",
            "source": "steam",
            "steam_appid": 12210,
            "steam_hours": 64,
            "extra_hours": 0,
            "rating": 9.2,
            "favorite": True,
            "description": "Niko Bellic arrives in Liberty City seeking the American Dream, only to find a darker reality.",
        },
        {
            "title": "GTA Vice City",
            "developer": "Rockstar North",
            "publisher": "Rockstar Games",
            "release_date": "2003-05-12",
            "genres": ["Action", "Open World"],
            "status": "completed",
            "source": "standalone",
            "steam_appid": None,
            "steam_hours": 0,
            "extra_hours": 38,
            "extra_reason": "Original PC retail & standalone playthrough",
            "rating": 8.9,
            "favorite": False,
            "description": "Welcome to the 1980s. Tommy Vercetti rises through the criminal underworld of Vice City.",
        },
        {
            "title": "The Witcher 3",
            "developer": "CD PROJEKT RED",
            "publisher": "CD PROJEKT RED",
            "release_date": "2015-05-18",
            "genres": ["RPG", "Open World", "Fantasy"],
            "status": "100_completed",
            "source": "steam",
            "steam_appid": 292030,
            "steam_hours": 186,
            "extra_hours": 0,
            "rating": 9.7,
            "favorite": True,
            "description": "Geralt of Rivia searches for Ciri across a war-torn continent filled with monsters and moral ambiguity.",
        },
        {
            "title": "Cyberpunk 2077",
            "developer": "CD PROJEKT RED",
            "publisher": "CD PROJEKT RED",
            "release_date": "2020-12-10",
            "genres": ["RPG", "Sci-Fi", "Open World"],
            "status": "playing",
            "source": "steam",
            "steam_appid": 1091500,
            "steam_hours": 78,
            "extra_hours": 0,
            "rating": 9.1,
            "favorite": True,
            "description": "An open-world, action-adventure RPG set in the megalopolis of Night City.",
        },
        {
            "title": "Elden Ring",
            "developer": "FromSoftware",
            "publisher": "Bandai Namco",
            "release_date": "2022-02-25",
            "genres": ["Action RPG", "Soulslike", "Fantasy"],
            "status": "completed",
            "source": "steam",
            "steam_appid": 1245620,
            "steam_hours": 154,
            "extra_hours": 0,
            "rating": 9.8,
            "favorite": True,
            "description": "Rise, Tarnished, and be guided by grace to brandish the power of the Elden Ring.",
        },
        {
            "title": "Sekiro",
            "developer": "FromSoftware",
            "publisher": "Activision",
            "release_date": "2019-03-22",
            "genres": ["Action", "Soulslike", "Stealth"],
            "status": "replaying",
            "source": "steam",
            "steam_appid": 814380,
            "steam_hours": 67,
            "extra_hours": 0,
            "rating": 9.6,
            "favorite": True,
            "description": "Carve your own clever path to vengeance in late 1500s Sengoku Japan.",
        },
        {
            "title": "Assassin's Creed IV: Black Flag",
            "developer": "Ubisoft Montreal",
            "publisher": "Ubisoft",
            "release_date": "2013-11-19",
            "genres": ["Action", "Adventure", "Pirates"],
            "status": "backlog",
            "source": "standalone",
            "steam_appid": None,
            "steam_hours": 0,
            "extra_hours": 14,
            "extra_reason": "Played offline on local drive",
            "rating": 8.6,
            "favorite": False,
            "description": "Edward Kenway sails the Caribbean during the Golden Age of Piracy.",
        },
        {
            "title": "Resident Evil 4",
            "developer": "CAPCOM",
            "publisher": "CAPCOM",
            "release_date": "2023-03-24",
            "genres": ["Survival Horror", "Action"],
            "status": "playing",
            "source": "steam",
            "steam_appid": 2050650,
            "steam_hours": 19,
            "extra_hours": 0,
            "rating": 9.3,
            "favorite": False,
            "description": "Survival is just the beginning. Leon S. Kennedy is sent to rescue the president's daughter.",
        },
        {
            "title": "Death Stranding",
            "developer": "KOJIMA PRODUCTIONS",
            "publisher": "505 Games",
            "release_date": "2020-07-14",
            "genres": ["Action", "Sci-Fi", "Adventure"],
            "status": "not_played",
            "source": "steam",
            "steam_appid": 1190460,
            "steam_hours": 0,
            "extra_hours": 0,
            "rating": None,
            "favorite": False,
            "description": "Sam Bridges must brave a world utterly transformed by the Death Stranding.",
        },
    ]

    for idx, g in enumerate(demo_games):
        item = LibraryItem(
            user_id=user_id,
            media_type="game",
            title=g["title"],
            description=g["description"],
            release_date=g["release_date"],
            genres=g["genres"],
            developer=g["developer"],
            publisher=g["publisher"],
            source=g["source"],
            status=g["status"],
            is_favorite=g["favorite"],
            is_demo=True,
        )
        db.add(item)
        db.flush()
        items_by_title[g["title"]] = item

        game = Game(
            library_item_id=item.id,
            steam_appid=g["steam_appid"],
            steam_playtime_seconds=g["steam_hours"] * 3600,
            steam_recent_2w_seconds=7200 if g["status"] in ("playing", "replaying") else 0,
            first_played_at=now - timedelta(days=90 - idx * 5) if (g["steam_hours"] + g["extra_hours"]) > 0 else None,
            last_played_at=now - timedelta(days=idx) if (g["steam_hours"] + g["extra_hours"]) > 0 else None,
            is_installed=g["status"] in ("playing", "replaying", "completed"),
            purchase_price=59.99 if g["steam_appid"] else 29.99,
        )
        db.add(game)
        db.flush()

        if g["extra_hours"] > 0:
            db.add(
                PlaytimeAdjustment(
                    game_id=item.id,
                    user_id=user_id,
                    delta_seconds=g["extra_hours"] * 3600,
                    reason=g.get("extra_reason", "Historical playtime"),
                )
            )
        if g["status"] in ("playing", "replaying"):
            db.add(
                GamingSession(
                    game_id=item.id,
                    user_id=user_id,
                    started_at=now - timedelta(days=idx + 1, hours=2),
                    ended_at=now - timedelta(days=idx + 1),
                    duration_seconds=7200,
                    source="manual",
                    notes="Evening session",
                )
            )
            db.add(
                ActivityEvent(
                    user_id=user_id,
                    library_item_id=item.id,
                    event_type="game_session_completed",
                    title=f"Played {g['title']} for 2 hours",
                    source_provider="manual",
                    provenance="measured",
                    occurred_at=now - timedelta(days=idx + 1),
                    duration_seconds=7200,
                    is_demo=True,
                )
            )
        recalculate_game_playtime(db, game)
        if g["rating"] is not None:
            db.add(Rating(user_id=user_id, library_item_id=item.id, score=g["rating"]))

    # 2. Movies, TV Shows & Anime (9 requested titles)
    demo_movies = [
        ("Interstellar", "2014-11-07", ["Sci-Fi", "Drama"], 169 * 60, "Christopher Nolan", True, 9.8, True,
         "A team of explorers travel through a wormhole in space in an attempt to ensure humanity's survival."),
        ("The Dark Knight", "2008-07-18", ["Action", "Crime", "Drama"], 152 * 60, "Christopher Nolan", True, 9.7, True,
         "When the menace known as the Joker wreaks havoc and chaos on Gotham, Batman must accept one of the greatest psychological tests."),
        ("Dune", "2021-10-22", ["Sci-Fi", "Adventure"], 155 * 60, "Denis Villeneuve", True, 9.1, False,
         "Paul Atreides, a brilliant and gifted young man born into a great destiny beyond his understanding, must travel to Arrakis."),
        ("Blade Runner 2049", "2017-10-06", ["Sci-Fi", "Neo-Noir"], 164 * 60, "Denis Villeneuve", False, 9.4, True,
         "Young Blade Runner K's discovery of a long-buried secret leads him to track down former Blade Runner Rick Deckard."),
    ]
    for idx, (title, rdate, genres, runtime, director, watched, rating, fav, desc) in enumerate(demo_movies):
        item = LibraryItem(
            user_id=user_id,
            media_type="movie",
            title=title,
            description=desc,
            release_date=rdate,
            genres=genres,
            source="jellyfin",
            status="completed" if watched else "watching",
            is_favorite=fav,
            is_demo=True,
        )
        db.add(item)
        db.flush()
        items_by_title[title] = item
        db.add(Movie(library_item_id=item.id, runtime_seconds=runtime, director=director, jellyfin_library_name="Movies"))
        db.add(
            WatchProgress(
                library_item_id=item.id,
                user_id=user_id,
                provider_watched=watched,
                provider_position_seconds=runtime if watched else int(runtime * 0.45),
                provider_play_count=1 if watched else 0,
                provider_last_played_at=now - timedelta(days=idx + 2),
                completion_percent=100.0 if watched else 45.0,
                is_completed=watched,
            )
        )
        db.add(WatchSession(library_item_id=item.id, user_id=user_id, started_at=now - timedelta(days=idx + 2), duration_seconds=runtime if watched else int(runtime * 0.45), is_estimated=True, source="jellyfin"))
        db.add(Rating(user_id=user_id, library_item_id=item.id, score=rating))
        if watched:
            db.add(ActivityEvent(user_id=user_id, library_item_id=item.id, event_type="movie_watched", title=f"Watched {title}", source_provider="jellyfin", provenance="estimated", occurred_at=now - timedelta(days=idx + 2), duration_seconds=runtime, is_demo=True))

    demo_shows = [
        ("Breaking Bad", "tv_show", False, ["Crime", "Drama", "Thriller"], 5, 62, 62, "completed", 9.9, True,
         "A chemistry teacher diagnosed with inoperable lung cancer turns to manufacturing and selling methamphetamine."),
        ("Better Call Saul", "tv_show", False, ["Crime", "Drama"], 6, 63, 48, "watching", 9.6, True,
         "The trials and tribulations of criminal lawyer Jimmy McGill in the years leading up to Breaking Bad."),
        ("Vinland Saga", "anime", True, ["Action", "Historical", "Drama"], 2, 48, 48, "completed", 9.5, True,
         "Thorfinn pursues a journey with his father's killer in order to take revenge and end his life in a duel as an honorable warrior."),
        ("Frieren", "anime", True, ["Adventure", "Fantasy", "Drama"], 1, 28, 22, "watching", 9.7, True,
         "After a ten-year quest to defeat the Demon King, elven mage Frieren embarks on a new journey to understand humanity."),
        ("Monster", "anime", True, ["Psychological", "Mystery", "Thriller"], 1, 74, 30, "watching", 9.4, False,
         "Brilliant neurosurgeon Kenzo Tenma saves a young boy's life, only to discover years later the boy grew up to be a ruthless serial killer."),
    ]
    for idx, (title, mtype, is_anime, genres, seasons_cnt, ep_cnt, watched_cnt, status, rating, fav, desc) in enumerate(demo_shows):
        item = LibraryItem(
            user_id=user_id,
            media_type=mtype,
            title=title,
            description=desc,
            genres=genres,
            source="jellyfin",
            status=status,
            is_favorite=fav,
            is_demo=True,
        )
        db.add(item)
        db.flush()
        items_by_title[title] = item
        tv = TelevisionSeries(
            library_item_id=item.id,
            is_anime=is_anime,
            total_seasons=seasons_cnt,
            total_episodes=ep_cnt,
            episode_runtime_seconds=24 * 60 if is_anime else 48 * 60,
            jellyfin_library_name="Anime" if is_anime else "TV Shows",
        )
        db.add(tv)
        db.flush()
        s1 = Season(series_id=item.id, season_number=1, title="Season 1")
        db.add(s1)
        db.flush()
        for ep_num in range(1, min(6, ep_cnt) + 1):
            ep = Episode(season_id=s1.id, series_id=item.id, episode_number=ep_num, title=f"Episode {ep_num}", runtime_seconds=tv.episode_runtime_seconds)
            db.add(ep)
        pct = round((watched_cnt / ep_cnt) * 100.0, 1)
        db.add(WatchProgress(library_item_id=item.id, user_id=user_id, provider_watched=(status == "completed"), completion_percent=pct, is_completed=(status == "completed"), provider_last_played_at=now - timedelta(days=idx + 1)))
        db.add(Rating(user_id=user_id, library_item_id=item.id, score=rating))
        if status == "watching":
            db.add(ActivityEvent(user_id=user_id, library_item_id=item.id, event_type="episode_watched", title=f"Completed an episode of {title}", source_provider="jellyfin", provenance="imported", occurred_at=now - timedelta(days=idx + 1), duration_seconds=tv.episode_runtime_seconds, is_demo=True))

    # 3. Manga & Comics (11 requested titles)
    demo_reading = [
        ("Vagabond", "manga", "Takehiko Inoue", "Hiatus", "reading", 37, 24, 9.9, True, ["Historical", "Action", "Samurai"],
         "The fictionalized biography of legendary Japanese swordsman Miyamoto Musashi."),
        ("Berserk", "manga", "Kentaro Miura", "Ongoing", "reading", 41, 35, 9.9, True, ["Dark Fantasy", "Action"],
         "Guts, a former mercenary now known as the Black Swordsman, seeks vengeance in a brutal medieval world."),
        ("Vinland Saga", "manga", "Makoto Yukimura", "Ongoing", "completed", 27, 27, 9.6, True, ["Historical", "Drama", "Seinen"],
         "A young Viking boy's journey from vengeance toward true peace."),
        ("The Climber", "manga", "Shin-ichi Sakamoto", "Completed", "completed", 17, 17, 9.5, True, ["Drama", "Psychological", "Sports"],
         "Buntaro Mori discovers solitude and purpose in solo mountain climbing."),
        ("Goodnight Punpun", "manga", "Inio Asano", "Completed", "completed", 13, 13, 9.4, False, ["Psychological", "Drama", "Slice of Life"],
         "A surreal coming-of-age story following Punpun Onodera from elementary school to adulthood."),
        ("Mushishi", "manga", "Yuki Urushibara", "Completed", "reading", 10, 6, 9.3, False, ["Supernatural", "Mystery", "Slice of Life"],
         "Ginko travels across Japan studying ethereal lifeforms known as Mushi."),
        ("Monster", "manga", "Naoki Urasawa", "Completed", "plan_to_read", 18, 0, 9.5, False, ["Psychological", "Mystery", "Thriller"],
         "Dr. Kenzo Tenma hunts the former patient whose life he once saved."),
        ("Yokohama Kaidashi Kikou", "manga", "Hitoshi Ashinano", "Completed", "reading", 14, 9, 9.2, True, ["Sci-Fi", "Slice of Life"],
         "An android named Alpha runs a quiet coffee shop in a slowly submerging future Japan."),
        ("Batman", "comic", "Scott Snyder & Greg Capullo", "Ongoing", "reading", 10, 7, 8.9, False, ["Superhero", "Crime", "Mystery"],
         "The Dark Knight confronts the Court of Owls and Gotham's deepest secrets."),
        ("The Flash", "comic", "Geoff Johns", "Completed", "plan_to_read", 12, 0, 8.5, False, ["Superhero", "Sci-Fi"],
         "Barry Allen and Wally West race across time and the Speed Force."),
        ("Green Lantern", "comic", "Geoff Johns", "Completed", "completed", 14, 14, 8.8, False, ["Superhero", "Sci-Fi"],
         "Hal Jordan returns to rebuild the Green Lantern Corps."),
    ]
    for idx, (title, subtype, author, pub_status, read_status, total_books, done_books, rating, fav, genres, desc) in enumerate(demo_reading):
        key_title = f"{title} ({subtype})" if title in items_by_title else title
        item = LibraryItem(
            user_id=user_id,
            media_type=subtype,
            title=title,
            description=desc,
            genres=genres,
            author=author,
            artist=author,
            source="komga",
            status=read_status,
            is_favorite=fav,
            is_demo=True,
        )
        db.add(item)
        db.flush()
        items_by_title[key_title] = item
        total_pages = total_books * 200
        series = ReadingSeries(
            library_item_id=item.id,
            media_subtype=subtype,
            publication_status=pub_status,
            reading_status=read_status,
            total_books=total_books,
            total_pages=total_pages,
            komga_library_name="Manga" if subtype == "manga" else "Comics",
        )
        db.add(series)
        db.flush()

        sample_count = min(total_books, 12)
        for vol in range(1, sample_count + 1):
            b = Book(series_id=item.id, number=str(vol), sort_number=float(vol), title=f"Volume {vol}", volume_label=f"Vol. {vol}", page_count=200)
            db.add(b)
            db.flush()
            is_done = vol <= done_books
            db.add(
                ReadingProgress(
                    series_id=item.id,
                    book_id=b.id,
                    user_id=user_id,
                    provider_completed=is_done,
                    provider_page=200 if is_done else (84 if vol == done_books + 1 and read_status == "reading" else 0),
                    provider_last_read_at=now - timedelta(days=idx + 1) if is_done else None,
                )
            )
        if done_books > 0:
            db.add(ReadingSession(series_id=item.id, user_id=user_id, started_at=now - timedelta(days=idx + 1), duration_seconds=3600, pages_read=95, source="manual"))
            db.add(ActivityEvent(user_id=user_id, library_item_id=item.id, event_type="manga_book_completed", title=f"Read {title} Volume {done_books}", source_provider="komga", provenance="imported", occurred_at=now - timedelta(days=idx + 1), duration_seconds=3600, is_demo=True))
        db.add(Rating(user_id=user_id, library_item_id=item.id, score=rating))

    # 4. Mixed-Media Collections
    demo_collections = [
        ("Rockstar Games", "Classic Rockstar open-world masterpieces", ["Red Dead Redemption 2", "GTA V", "GTA IV", "GTA Vice City"]),
        ("Soulslike Games", "FromSoftware punishing combat & rich worldbuilding", ["Elden Ring", "Sekiro"]),
        ("Christopher Nolan Movies", "Mind-bending cinema", ["Interstellar", "The Dark Knight"]),
        ("Samurai Stories", "Tales of the sword across games, anime, and manga", ["Sekiro", "Vagabond"]),
        ("Favorite Manga", "Essential seinen and atmospheric manga", ["Vagabond", "Berserk", "The Climber", "Yokohama Kaidashi Kikou"]),
        ("Entertainment Backlog", "Next up across gaming, watching, and reading", ["Death Stranding", "Assassin's Creed IV: Black Flag", "Blade Runner 2049", "Monster (manga)"]),
    ]
    for cname, cdesc, titles in demo_collections:
        col = Collection(user_id=user_id, name=cname, description=cdesc, is_favorite=True, is_demo=True)
        db.add(col)
        db.flush()
        for pos, t in enumerate(titles):
            target_item = items_by_title.get(t)
            if target_item:
                db.add(CollectionItem(collection_id=col.id, library_item_id=target_item.id, position=pos))

    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    if pref:
        pref.demo_mode_enabled = True

    db.commit()
    return {"seeded": True, "items_count": len(items_by_title)}


def clear_demo_data(db: Session, user_id: str) -> int:
    res = db.execute(delete(LibraryItem).where(LibraryItem.user_id == user_id, LibraryItem.is_demo.is_(True)))
    db.execute(delete(Collection).where(Collection.user_id == user_id, Collection.is_demo.is_(True)))
    db.execute(delete(ActivityEvent).where(ActivityEvent.user_id == user_id, ActivityEvent.is_demo.is_(True)))
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    if pref:
        pref.demo_mode_enabled = False
    db.commit()
    return res.rowcount or 0
