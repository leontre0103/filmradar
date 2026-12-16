import requests

API_URL = "https://api.movieofthenight.com/v4/changes"


def fetch_expiring_changes(api_key, max_pages=5):
    """Lädt mehrere Seiten ablaufender Filme aus Deutschland (ohne Addons/Kanäle)."""

    params = {
        "country": "de",
        "catalogs": "netflix,prime.subscription",
        "change_type": "expiring",
        "item_type": "show",
        "show_type": "movie",
    }

    all_changes = []
    all_shows = {}
    pages_fetched = 0
    has_more = False

    while pages_fetched < max_pages:
        response = requests.get(
            API_URL,
            headers={"X-API-Key": api_key},
            params=params,
            timeout=30,
        )

        response.raise_for_status()
        data = response.json()

        page_shows = data.get("shows", {})
        if not isinstance(page_shows, dict):
            page_shows = {}

        # Nur echte Filme übernehmen und Addons/Kanäle ausschließen
        filtered_changes = []
        valid_show_ids = set()

        for change in data.get("changes", []):
            show_id = str(change.get("showId", ""))
            show_info = page_shows.get(show_id, {})

            change_show_type = change.get("showType") or show_info.get("showType")
            if change_show_type and change_show_type != "movie":
                continue

            if change.get("addon") is not None or change.get("streamingOptionType") == "addon":
                continue

            filtered_changes.append(change)
            if show_id:
                valid_show_ids.add(show_id)

        all_changes.extend(filtered_changes)

        for show_id, show_info in page_shows.items():
            if show_info.get("showType") == "movie" or str(show_id) in valid_show_ids:
                all_shows[str(show_id)] = show_info

        pages_fetched += 1
        has_more = data.get("hasMore", False)

        if not has_more:
            break

        cursor = data.get("nextCursor")
        if not cursor:
            raise ValueError(
                "Weitere Ergebnisse angekündigt, aber kein Cursor vorhanden."
            )

        params["cursor"] = cursor

    return {
        "changes": all_changes,
        "shows": all_shows,
        "pages_fetched": pages_fetched,
        "hasMore": has_more,
    }

if __name__ == "__main__":
    import json
    from pathlib import Path
    from datetime import datetime, timezone
    import tomllib

    secrets_path = (
        Path(__file__).parent
        / ".streamlit"
        / "secrets.toml"
    )

    with open(secrets_path, "rb") as file:
        secrets = tomllib.load(file)

    api_key = secrets["MOVIE_OF_THE_NIGHT_API_KEY"]

    result = fetch_expiring_changes(api_key)

    print(f"Abgerufene Seiten: {result['pages_fetched']}")
    print(f"Änderungen: {len(result['changes'])}")
    print(f"Shows: {len(result['shows'])}")

    print("\n--- Karakuri Circus ---")
    print(json.dumps(
        result["shows"].get("27050"),
        indent=4,
        ensure_ascii=False
    ))

    print("\n--- Änderungen für Karakuri Circus ---")

    for change in result["changes"]:
        if change.get("showId") == "27050":
            print(json.dumps(
                change,
                indent=4,
                ensure_ascii=False
            ))

    timestamp = 1796857200

    ablaufdatum = datetime.fromtimestamp(
        timestamp,
        tz=timezone.utc
    ).astimezone()

    print(ablaufdatum)
