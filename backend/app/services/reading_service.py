"""Reading state derived from known per-book progress, independent of personal status."""
from collections import defaultdict

from sqlalchemy import select

from app.models.reading import Book, ReadingProgress, ReadingSeries


def reading_states(db, user_id, items):
    ids = [item.id for item in items]
    if not ids:
        return {}
    series = {s.library_item_id: s for s in db.scalars(
        select(ReadingSeries).where(ReadingSeries.library_item_id.in_(ids))
    )}
    books = defaultdict(list)
    for book in db.scalars(select(Book).where(Book.series_id.in_(ids))):
        books[book.series_id].append(book)
    progress = {p.book_id: p for p in db.scalars(select(ReadingProgress).where(
        ReadingProgress.user_id == user_id, ReadingProgress.series_id.in_(ids),
        ReadingProgress.book_id.is_not(None),
    ))}
    result = {}
    for item in items:
        s = series.get(item.id)
        total = max(s.total_books if s else 0, len(books[item.id]))
        completed = partial = unread = known = pages = 0
        latest = None
        for book in books[item.id]:
            p = progress.get(book.id)
            if p is None:
                continue
            known += 1
            done = p.local_completed_override if p.local_completed_override is not None else p.provider_completed
            page = p.local_page_override if p.local_page_override is not None else p.provider_page
            page = max(0, page or 0)
            if done:
                completed += 1
                pages += book.page_count or 0
            elif page > 0:
                partial += 1
                pages += min(page, book.page_count) if book.page_count else page
            else:
                unread += 1
            if p.provider_last_read_at and (latest is None or p.provider_last_read_at > latest):
                latest = p.provider_last_read_at
        state = "completed" if total > 0 and completed >= total else (
            "reading" if completed or partial else (
                "unread" if total > 0 and known >= total else "unknown"
            )
        )
        result[item.id] = {
            "reading_status": state, "total_books": total,
            "completed_books": completed, "in_progress_books": partial,
            "unread_books": unread, "unknown_books": max(0, total - known),
            "observed_pages_read": pages if known else None,
            "completion_percent": round(completed / total * 100, 1) if total else 0.0,
            "last_read_at": latest.isoformat() if latest else None,
        }
    return result


def in_reading_list(item):
    # Preserve existing manually selected backlogs while new membership is independent.
    return (item.custom_fields or {}).get("in_reading_list", item.status == "plan_to_read")
