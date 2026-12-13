from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from threading import RLock
from typing import Callable
from urllib.parse import parse_qs, urljoin, urlparse, urlunparse

import httpx

MAX_LISTING_BYTES = 2 * 1024 * 1024
MAX_UPDATES_PER_SOURCE = 40


@dataclass(frozen=True)
class OfficialListing:
    authority: str
    url: str
    allowed_hosts: tuple[str, ...]


OFFICIAL_LISTINGS = (
    OfficialListing(
        "RBI",
        "https://www.rbi.org.in/Scripts/NotificationUser.aspx",
        ("www.rbi.org.in",),
    ),
    OfficialListing(
        "SEBI",
        "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=1&ssid=7&smid=0",
        ("www.sebi.gov.in",),
    ),
    OfficialListing(
        "NISM",
        "https://www.nism.ac.in/news/",
        ("www.nism.ac.in",),
    ),
)


@dataclass(frozen=True)
class _Candidate:
    href: str
    title: str
    date_text: str


def _date_from_text(value: str) -> str | None:
    clean = re.sub(r"\s+", " ", value).strip()
    formats = ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d")
    for candidate in re.findall(
        r"(?:[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|\d{4}-\d{2}-\d{2})",
        clean,
    ):
        for date_format in formats:
            try:
                return datetime.strptime(candidate.replace(",", ""), date_format.replace(",", "")).date().isoformat()
            except ValueError:
                continue
    return None


class _ListingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.candidates: list[_Candidate] = []
        self.current_date = ""
        self._date_buffer: list[str] | None = None
        self._row_text: list[str] | None = None
        self._row_links: list[tuple[str, str, str]] = []
        self._anchor: dict[str, object] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "tr":
            self._row_text = []
            self._row_links = []
        elif tag in {"strong", "b"}:
            self._date_buffer = []
        elif tag == "a" and attributes.get("href"):
            self._anchor = {
                "href": str(attributes["href"]),
                "text": [],
                "date": self.current_date,
            }

    def handle_data(self, data: str) -> None:
        if self._row_text is not None:
            self._row_text.append(data)
        if self._date_buffer is not None:
            self._date_buffer.append(data)
        if self._anchor is not None:
            text = self._anchor["text"]
            if isinstance(text, list):
                text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor is not None:
            href = str(self._anchor["href"])
            text = " ".join(self._anchor["text"]) if isinstance(self._anchor["text"], list) else ""
            candidate = (href, text, str(self._anchor["date"]))
            if self._row_text is not None:
                self._row_links.append(candidate)
            else:
                self.candidates.append(_Candidate(*candidate))
            self._anchor = None
        elif tag == "tr" and self._row_text is not None:
            row_date = _date_from_text(" ".join(self._row_text)) or self.current_date
            self.candidates.extend(
                _Candidate(href, title, row_date)
                for href, title, _ in self._row_links
            )
            self._row_text = None
            self._row_links = []
        elif tag in {"strong", "b"} and self._date_buffer is not None:
            parsed = _date_from_text(" ".join(self._date_buffer))
            if parsed:
                self.current_date = parsed
            self._date_buffer = None


def _is_listing_item(source: OfficialListing, href: str) -> bool:
    try:
        parsed = urlparse(href)
        port = parsed.port
    except ValueError:
        return False
    if (
        parsed.scheme != "https"
        or parsed.hostname not in source.allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 443}
    ):
        return False
    path = parsed.path.casefold()
    if source.authority == "RBI":
        query = {key.casefold(): values for key, values in parse_qs(parsed.query).items()}
        has_id = bool(query.get("id"))
        return has_id and (
            path.endswith("notificationuser.aspx")
            or path.endswith("bs_viewmascirculardetails.aspx")
        )
    if source.authority == "SEBI":
        return "/legal/circulars/" in path or "/sebi_data/commondocs/" in path
    if source.authority == "NISM":
        return path.startswith("/news/") and path != "/news/"
    return False


def parse_official_listing(source: OfficialListing, html: str) -> list[dict[str, str | None]]:
    parser = _ListingParser()
    parser.feed(html)
    updates: list[dict[str, str | None]] = []
    seen_urls: set[str] = set()
    for candidate in parser.candidates:
        title = re.sub(r"\s+", " ", candidate.title).strip()
        if len(title) < 12:
            continue
        url = urljoin(source.url, candidate.href.strip())
        parsed = urlparse(url)
        url = urlunparse(parsed._replace(fragment=""))
        if not _is_listing_item(source, url) or url in seen_urls:
            continue
        seen_urls.add(url)
        updates.append(
            {
                "authority": source.authority,
                "title": title[:500],
                "source_url": url,
                "published_at": candidate.date_text or None,
                "listing_url": source.url,
            }
        )
        if len(updates) >= MAX_UPDATES_PER_SOURCE:
            break
    return updates


def _fetch_official_listing(source: OfficialListing) -> str:
    with httpx.Client(timeout=10.0, follow_redirects=False) as client:
        with client.stream(
            "GET",
            source.url,
            headers={"User-Agent": "Rbuta-Curriculum-Updates/1.0"},
        ) as response:
            if response.status_code in {301, 302, 303, 307, 308}:
                raise ValueError(f"{source.authority} listing redirected; refresh the approved source URL.")
            response.raise_for_status()
            if response.url.scheme != "https" or response.url.host not in source.allowed_hosts:
                raise ValueError(f"{source.authority} listing resolved outside its approved host.")
            content_type = response.headers.get("content-type", "").casefold()
            if "html" not in content_type and "xhtml" not in content_type:
                raise ValueError(f"{source.authority} listing did not return HTML.")
            content_length = response.headers.get("content-length")
            if content_length and int(content_length) > MAX_LISTING_BYTES:
                raise ValueError(f"{source.authority} listing exceeds the size limit.")
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > MAX_LISTING_BYTES:
                    raise ValueError(f"{source.authority} listing exceeds the size limit.")
                chunks.append(chunk)
    return b"".join(chunks).decode("utf-8-sig", errors="replace")


class CurriculumUpdateRepository:
    def __init__(self, path: str = ":memory:") -> None:
        if path != ":memory:":
            Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS curriculum_updates (
                id TEXT PRIMARY KEY,
                authority TEXT NOT NULL,
                title TEXT NOT NULL,
                source_url TEXT NOT NULL UNIQUE,
                published_at TEXT,
                listing_url TEXT NOT NULL,
                fetched_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS curriculum_updates_published
                ON curriculum_updates(published_at DESC, fetched_at DESC);
            CREATE TABLE IF NOT EXISTS curriculum_update_sync (
                authority TEXT PRIMARY KEY,
                synced_at TEXT,
                error TEXT
            );
            """
        )
        self._connection.commit()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def save_updates(self, updates: list[dict[str, str | None]], fetched_at: str) -> int:
        with self._lock, self._connection:
            for update in updates:
                source_url = str(update["source_url"])
                update_id = hashlib.sha256(source_url.encode("utf-8")).hexdigest()
                self._connection.execute(
                    """INSERT INTO curriculum_updates
                       (id, authority, title, source_url, published_at, listing_url, fetched_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(source_url) DO UPDATE SET
                         title = excluded.title,
                         published_at = excluded.published_at,
                         listing_url = excluded.listing_url,
                         fetched_at = excluded.fetched_at""",
                    (
                        update_id,
                        update["authority"],
                        update["title"],
                        source_url,
                        update["published_at"],
                        update["listing_url"],
                        fetched_at,
                    ),
                )
            return len(updates)

    def set_sync_status(self, authority: str, synced_at: str | None, error: str | None) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                """INSERT INTO curriculum_update_sync (authority, synced_at, error)
                   VALUES (?, ?, ?)
                   ON CONFLICT(authority) DO UPDATE SET
                     synced_at = COALESCE(excluded.synced_at, curriculum_update_sync.synced_at),
                     error = excluded.error""",
                (authority, synced_at, error),
            )

    def feed(self, limit: int = 40) -> dict[str, object]:
        with self._lock:
            rows = self._connection.execute(
                """SELECT id, authority, title, source_url, published_at, listing_url, fetched_at
                   FROM curriculum_updates
                   ORDER BY COALESCE(published_at, '') DESC, fetched_at DESC
                   LIMIT ?""",
                (limit,),
            ).fetchall()
            sync_rows = self._connection.execute(
                "SELECT authority, synced_at, error FROM curriculum_update_sync ORDER BY authority"
            ).fetchall()
        statuses = [dict(row) for row in sync_rows]
        synced_at = max(
            (str(row["synced_at"]) for row in statuses if row["synced_at"]),
            default=None,
        )
        return {
            "updates": [dict(row) for row in rows],
            "synced_at": synced_at,
            "sources": statuses,
            "mode": "live" if rows else "unavailable",
            "source": "Official RBI and SEBI circular and NISM education listing metadata",
            "content_notice": (
                "Titles, publication dates, and official links only. The underlying circular text "
                "is not copied or interpreted; review the original source for current requirements."
            ),
        }


class CurriculumUpdateService:
    def __init__(
        self,
        repository: CurriculumUpdateRepository,
        fetch_listing: Callable[[OfficialListing], str] = _fetch_official_listing,
    ) -> None:
        self.repository = repository
        self.fetch_listing = fetch_listing

    def feed(self, limit: int = 40) -> dict[str, object]:
        return self.repository.feed(limit)

    def sync(self) -> dict[str, object]:
        synced_at = datetime.now(timezone.utc).isoformat()
        results: list[dict[str, object]] = []
        errors: list[dict[str, str]] = []
        for source in OFFICIAL_LISTINGS:
            try:
                html = self.fetch_listing(source)
                updates = parse_official_listing(source, html)
                if not updates:
                    raise ValueError("No circular entries matched the expected listing format.")
                count = self.repository.save_updates(updates, synced_at)
                self.repository.set_sync_status(source.authority, synced_at, None)
                results.append({"authority": source.authority, "updates_seen": count})
            except (httpx.HTTPError, ValueError, UnicodeError) as error:
                message = str(error)[:240] or error.__class__.__name__
                self.repository.set_sync_status(source.authority, None, message)
                errors.append({"authority": source.authority, "error": message})
        if not results:
            raise RuntimeError(f"No official circular listing could be refreshed: {errors}")
        return {
            "results": results,
            "errors": errors,
            "synced_at": synced_at,
            "source": "Official RBI and SEBI circular and NISM education listing metadata",
            "mode": "live",
        }
