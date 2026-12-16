
import time
import requests

API_URL = "https://www.omdbapi.com/"


def fetch_movie_data(api_key, title, retries=2, timeout=10):
    """Ruft Filminformationen über die OMDb-API ab und fängt Timeouts ab."""
    params = {
        "apikey": api_key,
        "t": title,
        "type": "movie",
        "plot": "short",
    }

    for attempt in range(retries + 1):
        try:
            response = requests.get(API_URL, params=params, timeout=timeout)
            response.raise_for_status()
            data = response.json()
            break
        except requests.RequestException:
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
            else:
                return None

    if data.get("Response") == "False":
        return None

    # Prüfen, ob der zurückgegebene Titel wirklich passt
    requested_title = title.strip().casefold()
    returned_title = data.get("Title", "").strip().casefold()

    if requested_title != returned_title:
        return None

    return {
        "title": data.get("Title"),
        "year": data.get("Year"),
        "genre": data.get("Genre"),
        "runtime": data.get("Runtime"),
        "imdb_rating": data.get("imdbRating"),
        "imdb_votes": data.get("imdbVotes"),
        "imdb_id": data.get("imdbID"),
    }