"""Temporary empty instance for browser QA. Never connects to the production database.

Run from backend: python tests/ui_smoke_server.py
Login: smoke / nexus-browser-test-only (temporary test account, no media).
"""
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
from app.models.core import User


def main():
    with TemporaryDirectory(prefix="nexus-ui-smoke-") as temp:
        engine = create_engine(f"sqlite:///{Path(temp) / 'smoke.db'}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, autoflush=False)
        with factory() as db:
            db.add(User(username="smoke", password_hash=hash_password("nexus-browser-test-only")))
            db.commit()

        def smoke_db():
            with factory() as db:
                yield db

        @asynccontextmanager
        async def smoke_lifespan(_app):
            yield

        app.dependency_overrides[get_db] = smoke_db
        app.router.lifespan_context = smoke_lifespan
        dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}")
        def frontend(path: str):
            if path.startswith("api/"):
                raise HTTPException(status_code=404)
            return FileResponse(dist / "index.html")

        try:
            uvicorn.run(app, host="127.0.0.1", port=8765, log_level="warning")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
