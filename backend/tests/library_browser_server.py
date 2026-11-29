"""Disposable library QA server. Never loads production data or starts sync workers.

Run from backend: python tests/library_browser_server.py
Test-only login: library-smoke / nexus-library-test-only
"""
import argparse
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn
from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.core import Artwork, LibraryItem, User
from app.models.gaming import Game
from app.models.reading import ReadingSeries
from app.models.watching import Movie, TelevisionSeries


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="nexus-library-qa-") as temp:
        engine = create_engine(f"sqlite:///{Path(temp) / 'test.db'}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, autoflush=False)
        with factory() as db:
            user = User(username="library-smoke", password_hash=hash_password("nexus-library-test-only"))
            db.add(user)
            db.flush()
            for index in range(150):
                item = LibraryItem(user_id=user.id, title=f"Game {index:03}", media_type="game", source="manual", status="not_played", is_favorite=index < 3)
                db.add(item)
                db.flush()
                db.add(Game(library_item_id=item.id, effective_playtime_seconds=index * 60))
                db.add(Artwork(library_item_id=item.id, kind="cover", source="provider_url", url=f"/favicon.svg?card={index}"))
            for media_type in ("movie", "tv_show", "anime", "manga", "comic"):
                item = LibraryItem(user_id=user.id, title=f"Favorite {media_type}", media_type=media_type, source="manual", is_favorite=True)
                db.add(item)
                db.flush()
                model = Movie if media_type == "movie" else TelevisionSeries if media_type in ("tv_show", "anime") else ReadingSeries
                db.add(model(library_item_id=item.id))
                db.add(Artwork(library_item_id=item.id, kind="cover", source="provider_url", url=f"/favicon.svg?type={media_type}"))
            db.commit()

        def test_database():
            with factory() as db:
                yield db

        @asynccontextmanager
        async def test_lifespan(_app):
            yield

        app.dependency_overrides[get_db] = test_database
        app.router.lifespan_context = test_lifespan
        dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}")
        def frontend(path: str):
            if path.startswith("api/"):
                raise HTTPException(status_code=404)
            return FileResponse(dist / "favicon.svg" if path == "favicon.svg" else dist / "index.html")

        try:
            uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
