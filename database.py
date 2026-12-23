from pathlib import Path
import sqlite3
import pandas as pd
from datetime import date, datetime, timezone


def now_timestamp() -> str:
    """Gibt Datum und Uhrzeit im Format YYYY-MM-DD HH:MM zurück."""
    return datetime.now().strftime("%Y-%m-%d %H:%M")


DB_PATH = Path(__file__).parent / "data" / "filmradar.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

COLUMNS = [
    "title", "year", "platform", "country", "genre", "runtime",
    "imdb_rating", "imdb_votes", "letterboxd_rating",
    "leaving_soon", "expiry_date", "source", "last_checked",
    "watched", "notes",
    "watchmode_id", "title_type", "season", "provider_id", "leaving_type",
    "motn_show_id", "motn_provider_id",
    "available_elsewhere", "elsewhere_platforms",
]


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS films (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                year INTEGER,
                platform TEXT,
                country TEXT DEFAULT 'DE',
                genre TEXT,
                runtime INTEGER,
                imdb_rating REAL,
                imdb_votes INTEGER,
                letterboxd_rating REAL,
                leaving_soon INTEGER DEFAULT 0,
                expiry_date TEXT,
                source TEXT,
                last_checked TEXT,
                watched INTEGER DEFAULT 0,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Neue Spalten ergänzen (inkl. Migration für bestehende DBs)
        new_columns = {
            "watchmode_id": "INTEGER",
            "title_type": "TEXT",
            "season": "INTEGER",
            "provider_id": "INTEGER",
            "leaving_type": "TEXT",
            "motn_show_id": "TEXT",
            "motn_provider_id": "TEXT",
            "available_elsewhere": "INTEGER DEFAULT 0",
            "elsewhere_platforms": "TEXT",
        }

        existing = {
            row["name"]
            for row in con.execute("PRAGMA table_info(films)")
        }

        for column, datatype in new_columns.items():
            if column not in existing:
                con.execute(
                    f"ALTER TABLE films ADD COLUMN {column} {datatype}"
                )


def get_films():
    with connect() as con:
        return pd.read_sql_query(
            "SELECT * FROM films ORDER BY watched ASC, expiry_date IS NULL, expiry_date ASC, imdb_rating DESC",
            con,
        )


def add_film(data):
    payload = {k: data.get(k) for k in COLUMNS}
    payload["leaving_soon"] = int(bool(payload.get("leaving_soon")))
    payload["watched"] = int(bool(payload.get("watched")))
    payload["available_elsewhere"] = int(bool(payload.get("available_elsewhere")))
    keys = ", ".join(payload.keys())
    placeholders = ", ".join(["?"] * len(payload))
    with connect() as con:
        con.execute(
            f"INSERT INTO films ({keys}) VALUES ({placeholders})",
            list(payload.values()),
        )


def update_watched(film_id, watched):
    with connect() as con:
        con.execute(
            "UPDATE films SET watched=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (int(watched), int(film_id)),
        )


def update_available_elsewhere(film_id, value, platforms=None):
    """Markiert manuell oder automatisch, ob ein Film noch auf anderen Abo-Plattformen läuft."""
    with connect() as con:
        con.execute(
            """
            UPDATE films
            SET available_elsewhere = ?,
                elsewhere_platforms = COALESCE(?, elsewhere_platforms),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (int(bool(value)), platforms, int(film_id)),
        )


def delete_film(film_id):
    with connect() as con:
        con.execute("DELETE FROM films WHERE id=?", (int(film_id),))


def import_csv(file):
    df = pd.read_csv(file)
    allowed = set(COLUMNS)
    df = df[[c for c in df.columns if c in allowed]]
    with connect() as con:
        df.to_sql("films_import", con, if_exists="replace", index=False)
        cols = [c for c in df.columns if c in allowed]
        if "title" not in cols:
            raise ValueError("Die CSV benötigt eine Spalte 'title'.")
        col_sql = ", ".join(cols)
        con.execute(f"INSERT INTO films ({col_sql}) SELECT {col_sql} FROM films_import")
        con.execute("DROP TABLE films_import")


def detect_other_platforms(show_data: dict, expiring_provider_id: str, country: str = "de") -> list[str]:
    """
    Prüft anhand der MOTN-Daten, ob der Film im selben Land aktuell noch
    auf anderen Abo-Plattformen (ohne Addons) verfügbar ist.
    """
    if not isinstance(show_data, dict):
        return []

    options = show_data.get("streamingOptions", {}).get(country, [])
    other_services = set()

    for opt in options:
        if opt.get("type") != "subscription":
            continue
        if opt.get("addon") is not None:
            continue
        service_info = opt.get("service") or {}
        service_id = (service_info.get("id") or "").strip().lower()
        service_name = (service_info.get("name") or service_id).strip()
        if service_id and service_id != (expiring_provider_id or "").strip().lower():
            other_services.add(service_name)

    return sorted(other_services)


def save_motn_departures(changes, shows):
    """Speichert oder aktualisiert ablaufende Filme (ohne Shows/Addons) aus Movie of the Night."""
    provider_names = {
        "netflix": "Netflix",
        "prime": "Prime Video",
    }

    inserted = 0
    updated = 0
    skipped = 0

    with connect() as con:
        for change in changes:
            if change.get("changeType") != "expiring":
                skipped += 1
                continue

            # Nur reguläre Abo-Einträge übernehmen (keine Addons/Kanäle)
            if change.get("addon") is not None or change.get("streamingOptionType") == "addon":
                skipped += 1
                continue

            service = change.get("service") or {}
            provider_id = service.get("id")
            if provider_id not in provider_names:
                skipped += 1
                continue

            show_id = str(change.get("showId") or "")
            show = shows.get(show_id, {}) if isinstance(shows, dict) else {}

            # Nur echte Filme speichern (keine Serien/Shows)
            title_type = change.get("showType") or show.get("showType")
            if title_type != "movie":
                skipped += 1
                continue

            title = show.get("title") or f"Unbekannter Titel ({show_id})"
            platform = provider_names[provider_id]
            year = show.get("releaseYear") or show.get("firstAirYear")

            # Automatische Prüfung auf andere Abo-Plattformen in DE
            other_platforms = detect_other_platforms(show, provider_id, country="de")
            avail_elsewhere = 1 if other_platforms else 0
            elsewhere_text = ", ".join(other_platforms) if other_platforms else None

            genres = show.get("genres")
            if isinstance(genres, list):
                genre = ", ".join(
                    g.get("name", "") if isinstance(g, dict) else str(g)
                    for g in genres
                    if (g.get("name") if isinstance(g, dict) else g)
                ) or None
            else:
                genre = genres

            timestamp = change.get("timestamp")
            expiry_date = None
            if timestamp is not None:
                dt_local = datetime.fromtimestamp(int(timestamp), tz=timezone.utc).astimezone()
                expiry_date = dt_local.date().isoformat()

            existing = con.execute(
                """
                SELECT id FROM films
                WHERE motn_show_id = ?
                  AND motn_provider_id = ?
                  AND country = 'DE'
                """,
                (show_id, provider_id),
            ).fetchone()

            if existing:
                con.execute(
                    """
                    UPDATE films
                    SET title = ?,
                        year = COALESCE(?, year),
                        platform = ?,
                        genre = COALESCE(?, genre),
                        title_type = COALESCE(?, title_type),
                        expiry_date = ?,
                        leaving_soon = 1,
                        available_elsewhere = ?,
                        elsewhere_platforms = ?,
                        source = COALESCE(source, 'Movie of the Night'),
                        last_checked = CURRENT_DATE,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (
                        title,
                        year,
                        platform,
                        genre,
                        title_type,
                        expiry_date,
                        avail_elsewhere,
                        elsewhere_text,
                        existing["id"],
                    ),
                )
                updated += 1
            else:
                con.execute(
                    """
                    INSERT INTO films (
                        title, year, platform, country, genre,
                        title_type, leaving_soon, expiry_date,
                        available_elsewhere, elsewhere_platforms,
                        source, last_checked, motn_show_id, motn_provider_id
                    )
                    VALUES (?, ?, ?, 'DE', ?, ?, 1, ?, ?, ?, 'Movie of the Night', CURRENT_DATE, ?, ?)
                    """,
                    (
                        title,
                        year,
                        platform,
                        genre,
                        title_type,
                        expiry_date,
                        avail_elsewhere,
                        elsewhere_text,
                        show_id,
                        provider_id,
                    ),
                )
                inserted += 1

    return inserted, updated, skipped


def update_film_metadata(title, metadata):
    """Ergänzt einen Film mit Daten aus OMDb."""

    year = metadata.get("year")
    if year and year[:4].isdigit():
        year = int(year[:4])
    else:
        year = None

    runtime = metadata.get("runtime")
    if runtime:
        runtime = runtime.replace(" min", "")
        runtime = int(runtime) if runtime.isdigit() else None

    rating = metadata.get("imdb_rating")
    if rating and rating != "N/A":
        rating = float(rating)
    else:
        rating = None

    votes = metadata.get("imdb_votes")
    if votes and votes != "N/A":
        votes = int(votes.replace(",", ""))
    else:
        votes = None

    with connect() as con:
        con.execute("""
            UPDATE films
            SET year = ?,
                genre = ?,
                runtime = ?,
                imdb_rating = ?,
                imdb_votes = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE LOWER(title) = LOWER(?)
        """, (
            year,
            metadata.get("genre"),
            runtime,
            rating,
            votes,
            title,
        ))


def deduplicate_films() -> int:
    """Entfernt echte Dubletten (Titel + Plattform + Jahr) und behält die besten Metadaten."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, platform, year, genre, runtime, imdb_rating, imdb_votes,
                   expiry_date, watched, motn_show_id, motn_provider_id,
                   available_elsewhere, elsewhere_platforms
            FROM films
            ORDER BY id ASC
            """
        ).fetchall()

        groups = {}
        for r in rows:
            key = (
                (r["title"] or "").strip().lower(),
                (r["platform"] or "").strip().lower(),
                r["year"] or 0,
            )
            groups.setdefault(key, []).append(dict(r))

        deleted = 0
        for group in groups.values():
            if len(group) <= 1:
                continue

            group.sort(key=lambda x: (x["imdb_rating"] is not None, x["runtime"] is not None), reverse=True)
            keep = group[0]
            duplicates = group[1:]

            best_runtime = keep["runtime"] or next((d["runtime"] for d in duplicates if d["runtime"]), None)
            best_rating = keep["imdb_rating"] if keep["imdb_rating"] is not None else next((d["imdb_rating"] for d in duplicates if d["imdb_rating"] is not None), None)
            best_votes = keep["imdb_votes"] if keep["imdb_votes"] is not None else next((d["imdb_votes"] for d in duplicates if d["imdb_votes"] is not None), None)
            best_genre = keep["genre"] or next((d["genre"] for d in duplicates if d["genre"]), "")
            watched = 1 if any(x["watched"] == 1 for x in group) else 0
            avail_elsewhere = 1 if any(x["available_elsewhere"] == 1 for x in group) else 0
            elsewhere_platforms = keep["elsewhere_platforms"] or next((d["elsewhere_platforms"] for d in duplicates if d["elsewhere_platforms"]), None)

            valid_dates = [x["expiry_date"] for x in group if x["expiry_date"]]
            earliest_expiry = min(valid_dates) if valid_dates else keep["expiry_date"]

            motn_show_id = keep["motn_show_id"] or next((d["motn_show_id"] for d in duplicates if d["motn_show_id"]), None)
            motn_provider_id = keep["motn_provider_id"] or next((d["motn_provider_id"] for d in duplicates if d["motn_provider_id"]), None)

            conn.execute(
                """
                UPDATE films
                SET genre = ?, runtime = ?, imdb_rating = ?, imdb_votes = ?,
                    expiry_date = ?, watched = ?, available_elsewhere = ?,
                    elsewhere_platforms = ?, motn_show_id = ?, motn_provider_id = ?
                WHERE id = ?
                """,
                (
                    best_genre, best_runtime, best_rating, best_votes,
                    earliest_expiry, watched, avail_elsewhere, elsewhere_platforms,
                    motn_show_id, motn_provider_id, keep["id"],
                ),
            )

            dup_ids = [d["id"] for d in duplicates]
            placeholders = ",".join("?" for _ in dup_ids)
            conn.execute(f"DELETE FROM films WHERE id IN ({placeholders})", dup_ids)
            deleted += len(dup_ids)

        conn.commit()
        return deleted


def delete_expired_films() -> int:
    """Löscht alle Filme aus der Datenbank, deren Ablaufdatum in der Vergangenheit liegt."""
    today_iso = date.today().isoformat()
    with connect() as conn:
        cursor = conn.execute(
            """
            DELETE FROM films
            WHERE expiry_date IS NOT NULL
              AND expiry_date != ''
              AND expiry_date < ?
            """,
            (today_iso,),
        )
        conn.commit()
        return cursor.rowcount