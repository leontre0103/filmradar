import streamlit as st
import pandas as pd
from datetime import date, datetime
from omdb import fetch_movie_data  # ggf. den genauen Modulnamen anpassen
from movieofthenight import fetch_expiring_changes  # ggf. den genauen Modulnamen anpassen
from urllib.parse import quote_plus
import numpy as np

from database import (
    init_db,
    get_films,
    add_film,
    update_watched,
    update_available_elsewhere,
    delete_film,
    import_csv,
    update_film_metadata,
    save_motn_departures,
    deduplicate_films,
    delete_expired_films,
)

st.set_page_config(page_title="FilmRadar", page_icon="🎬", layout="wide")
init_db()

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.6rem;
        padding-bottom: 3rem;
        max-width: 1280px;
    }

    /* Kino-Hero-Banner */
    .cinema-hero {
        background: linear-gradient(135deg, #1E1B4B 0%, #111827 55%, #3B0764 100%);
        border: 1px solid rgba(245, 158, 11, 0.28);
        border-radius: 18px;
        padding: 1.5rem 2rem;
        margin-bottom: 1.25rem;
        box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
    }
    .cinema-hero h1 {
        margin: 0;
        font-size: 2.05rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        color: #FFFFFF;
    }
    .cinema-hero p {
        margin: 0.35rem 0 0 0;
        color: #CBD5E1;
        font-size: 0.96rem;
    }

    /* Abend-Spotlight-Karte */
    .spotlight-card {
        background: linear-gradient(135deg, #1E1B4B 0%, #131826 60%, #31102F 100%);
        border: 1px solid rgba(245, 158, 11, 0.38);
        border-radius: 16px;
        padding: 1.2rem 1.5rem;
        margin: 0.9rem 0 1.4rem 0;
        box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
    }
    .spotlight-title {
        font-size: 1.2rem;
        font-weight: 800;
        color: #FFFFFF;
        margin: 0.35rem 0 0.25rem 0;
    }
    .spotlight-sub {
        color: #CBD5E1;
        font-size: 0.9rem;
    }

    /* Badges & Pills */
    .spotlight-tag {
        display: inline-block;
        background: rgba(245, 158, 11, 0.18);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.42);
        padding: 0.16rem 0.65rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 700;
    }
    .rating-pill {
        display: inline-block;
        background: rgba(245, 158, 11, 0.16);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.35);
        padding: 0.16rem 0.58rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 700;
        margin-right: 0.35rem;
    }
    .stream-pill {
        display: inline-block;
        background: rgba(56, 189, 248, 0.15);
        color: #38BDF8;
        border: 1px solid rgba(56, 189, 248, 0.35);
        padding: 0.16rem 0.58rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 600;
        margin-right: 0.35rem;
    }
    .elsewhere-pill {
        display: inline-block;
        background: rgba(168, 85, 247, 0.18);
        color: #D8B4FE;
        border: 1px solid rgba(168, 85, 247, 0.4);
        padding: 0.16rem 0.58rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 600;
    }
    .movie-meta {
        color: #94A3B8;
        font-size: 0.85rem;
        line-height: 1.48;
        margin: 0.45rem 0 0.7rem 0;
    }

    /* Metriken */
    div[data-testid="stMetric"] {
        background: #121722;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 14px;
        padding: 0.8rem 1rem;
    }

    /* Filmkarten mit Hover-Effekt */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: linear-gradient(180deg, #141A26 0%, #0E131D 100%);
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 16px !important;
        padding: 0.35rem 0.45rem;
        transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:hover {
        transform: translateY(-2px);
        border-color: rgba(245, 158, 11, 0.5) !important;
        box-shadow: 0 10px 24px rgba(0, 0, 0, 0.45);
    }

    .stButton > button, .stLinkButton > a {
        border-radius: 10px !important;
        font-weight: 600 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="cinema-hero">
        <h1>🎬 FilmRadar</h1>
        <p>Dein persönlicher Überblick über sehenswerte Filme, die bald aus Streaming-Katalogen verschwinden.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


# OMDb-Verbindung testen
if st.sidebar.button("OMDb-Verbindung testen"):
    try:
        api_key = st.secrets["OMDB_API_KEY"]

        with st.spinner("Teste OMDb-Verbindung ..."):
            result = fetch_movie_data(api_key, "Rheingold")

        if result:
            st.sidebar.success("OMDb-Verbindung erfolgreich!")
            st.sidebar.json(result)
        else:
            st.sidebar.warning("Film nicht gefunden.")

    except Exception as exc:
        st.sidebar.error(f"Fehler: {exc}")


if st.sidebar.button("IMDb-Daten für alle Abgänge ergänzen"):
    try:
        api_key = st.secrets["OMDB_API_KEY"]
        df = get_films()

        films_to_enrich = df[
            (df["leaving_soon"] == 1) & (df["imdb_rating"].isna())
        ]

        updated_count = 0
        not_found = []

        progress = st.sidebar.progress(0)

        for i, (_, film) in enumerate(films_to_enrich.iterrows()):
            result = fetch_movie_data(api_key, film["title"])

            if result:
                update_film_metadata(film["title"], result)
                updated_count += 1
            else:
                not_found.append(film["title"])

            progress.progress((i + 1) / max(len(films_to_enrich), 1))

        st.sidebar.success(f"{updated_count} Filme mit IMDb-Daten ergänzt.")

        if not_found:
            st.sidebar.warning("Nicht gefunden: " + ", ".join(not_found))

        st.rerun()

    except Exception as exc:
        st.sidebar.error(f"Fehler: {exc}")


if st.sidebar.button("Movie of the Night importieren"):
    try:
        api_key = st.secrets["MOVIE_OF_THE_NIGHT_API_KEY"]

        with st.spinner("Lade und importiere MOTN-Abgänge ..."):
            result = fetch_expiring_changes(api_key)
            inserted, updated, skipped = save_motn_departures(
                result.get("changes", []),
                result.get("shows", {})
            )

        st.sidebar.success(
            f"Import fertig ({result['pages_fetched']} Seiten): "
            f"{inserted} neu, {updated} aktualisiert, {skipped} übersprungen."
        )
        if result.get("hasMore"):
            st.sidebar.info(
                "Hinweis: Es gibt noch weitere Seiten über das aktuelle Limit (max_pages=5) hinaus."
            )
        st.rerun()

    except Exception as exc:
        st.sidebar.error(f"Fehler beim MOTN-Import: {exc}")

df = get_films()


def reset_filters():
    st.session_state["filter_search"] = ""
    st.session_state["filter_platform"] = "Alle"
    st.session_state["filter_unwatched"] = True
    st.session_state["filter_leaving"] = False
    st.session_state["filter_hide_elsewhere"] = True
    st.session_state["filter_days"] = 0
    st.session_state["filter_rating"] = 0.0
    st.session_state["filter_runtime"] = 0
    st.session_state["filter_sort"] = "Ablaufdatum (dringend zuerst)"


with st.sidebar:
    st.header("Filter")
    search_query = st.text_input(
        "Suche (Titel oder Genre)",
        placeholder="z. B. Dark Knight, Thriller ...",
        key="filter_search",
    )
    platforms = ["Alle"] + sorted([p for p in df["platform"].dropna().unique().tolist() if p])
    platform = st.selectbox("Streamingdienst", platforms, key="filter_platform")
    only_unwatched = st.checkbox("Nur ungesehene Filme", value=True, key="filter_unwatched")
    only_leaving = st.checkbox("Nur Filme mit Abgangs-Hinweis", value=False, key="filter_leaving")
    hide_elsewhere = st.checkbox(
        "Woanders verfügbare ausblenden",
        value=True,
        key="filter_hide_elsewhere",
    )
    max_days = st.selectbox(
        "Ablauf-Zeitraum",
        options=[0, 3, 7, 14, 30],
        format_func=lambda x: "Alle Zeiträume" if x == 0 else f"In den nächsten {x} Tagen",
        key="filter_days",
    )
    min_rating = st.slider("IMDb-Mindestwertung", 0.0, 10.0, 0.0, 0.1, key="filter_rating")
    max_runtime = st.selectbox(
        "Maximale Laufzeit",
        options=[0, 90, 105, 120, 150],
        format_func=lambda x: "Alle Laufzeiten" if x == 0 else f"Max. {x} Min.",
        key="filter_runtime",
    )
    sort_by = st.selectbox(
        "Sortierung",
        ["Ablaufdatum (dringend zuerst)", "IMDb-Wertung (beste zuerst)", "Prioritäts-Score (höchster zuerst)"],
        key="filter_sort",
    )
    st.button("🔄 Filter zurücksetzen", on_click=reset_filters, use_container_width=True)

    st.divider()

    st.subheader("Daten")
    upload = st.file_uploader("CSV importieren", type=["csv"])
    if upload is not None and st.button("CSV importieren"):
        try:
            import_csv(upload)
            st.success("CSV importiert.")
            st.rerun()
        except Exception as e:
            st.error(f"Fehler beim CSV-Import: {e}")

    if st.button("🧹 Abgelaufene Filme entfernen"):
        removed = delete_expired_films()
        if removed > 0:
            st.success(f"{removed} abgelaufene Filme entfernt.")
            st.rerun()
        else:
            st.info("Keine abgelaufenen Filme vorhanden.")


def format_urgency_badge(days):
    if pd.isna(days):
        return "⚪ Unbekannt"
    days = int(days)
    if days < 0:
        return f"⚫ Abgelaufen ({abs(days)} T.)"
    elif days <= 3:
        return f"🔴 Dringend ({days} T.)"
    elif days <= 7:
        return f"🟠 Bald ({days} T.)"
    elif days <= 14:
        return f"🟡 Vormerken ({days} T.)"
    else:
        return f"🟢 Entspannt ({days} T.)"


def style_days_left(val):
    if pd.isna(val):
        return ""
    if val <= 3:
        return "background-color: rgba(255, 75, 75, 0.25); color: #ff6b6b; font-weight: bold;"
    elif val <= 7:
        return "background-color: rgba(255, 165, 0, 0.25); color: #ffa94d; font-weight: bold;"
    elif val <= 14:
        return "background-color: rgba(255, 212, 59, 0.22); color: #ffd43b;"
    else:
        return "background-color: rgba(81, 207, 102, 0.20); color: #69db7c;"


def build_imdb_url(row):
    imdb_id = row.get("imdb_id")
    if pd.notna(imdb_id) and str(imdb_id).strip():
        return f"https://www.imdb.com/title/{str(imdb_id).strip()}/"
    return f"https://www.imdb.com/find/?q={quote_plus(str(row['title']))}"


def build_trailer_url(row):
    return f"https://www.youtube.com/results?search_query={quote_plus(str(row['title']) + ' Trailer')}"


if df.empty:
    st.info("Noch keine Filme gespeichert. Lade die Demodaten oder füge deinen ersten Film hinzu.")
else:
    today_ts = pd.Timestamp.today().normalize()
    df["days_left"] = (pd.to_datetime(df["expiry_date"], errors="coerce") - today_ts).dt.days

    if "available_elsewhere" not in df.columns:
        df["available_elsewhere"] = 0
    if "elsewhere_platforms" not in df.columns:
        df["elsewhere_platforms"] = None

    def calculate_priority_score(dataframe: pd.DataFrame) -> pd.Series:
        r = dataframe["imdb_rating"].fillna(0).clip(0, 10)
        rating_pts = pd.Series(0.0, index=dataframe.index)

        rating_pts = np.where(r < 5.0, (r / 5.0) * 16.0, rating_pts)
        rating_pts = np.where((r >= 5.0) & (r < 6.0), 16.0 + ((r - 5.0) / 1.0) * 9.0, rating_pts)
        rating_pts = np.where((r >= 6.0) & (r < 7.0), 25.0 + ((r - 6.0) / 1.0) * 10.0, rating_pts)
        rating_pts = np.where((r >= 7.0) & (r < 7.5), 35.0 + ((r - 7.0) / 0.5) * 5.5, rating_pts)
        rating_pts = np.where((r >= 7.5) & (r < 8.0), 40.5 + ((r - 7.5) / 0.5) * 6.0, rating_pts)
        rating_pts = np.where(r >= 8.0, 46.5 + ((r - 8.0) / 2.0).clip(0, 1) * 8.5, rating_pts)

        days = dataframe["days_left"]
        urgency_pts = pd.Series(0.0, index=dataframe.index)
        urgency_pts = np.where((days >= 0) & (days <= 3), 15.0, urgency_pts)
        urgency_pts = np.where((days >= 4) & (days <= 7), 9.0, urgency_pts)
        urgency_pts = np.where((days >= 8) & (days <= 14), 5.0, urgency_pts)
        urgency_pts = np.where((days >= 15) & (days <= 30), 2.0, urgency_pts)
        urgency_pts = np.where(days.isna() & (dataframe["leaving_soon"].fillna(0) == 1), 3.0, urgency_pts)

        votes = dataframe["imdb_votes"].fillna(0).clip(lower=0)
        popularity_pts = pd.Series(0.0, index=dataframe.index)
        popularity_pts = np.where(votes < 10_000, (votes / 10_000) * 6.0, popularity_pts)
        popularity_pts = np.where((votes >= 10_000) & (votes < 50_000), 6.0 + ((votes - 10_000) / 40_000) * 4.5, popularity_pts)
        popularity_pts = np.where((votes >= 50_000) & (votes < 250_000), 10.5 + ((votes - 50_000) / 200_000) * 5.5, popularity_pts)
        popularity_pts = np.where(votes >= 250_000, 16.0 + ((votes - 250_000) / 750_000).clip(0, 1) * 4.0, popularity_pts)

        runtime = dataframe["runtime"].fillna(0)
        base_runtime_pts = pd.Series(0.0, index=dataframe.index)
        base_runtime_pts = np.where((runtime >= 80) & (runtime <= 125), 2.0, base_runtime_pts)
        base_runtime_pts = np.where(runtime > 165, -2.0, base_runtime_pts)

        filter_bonus = pd.Series(0.0, index=dataframe.index)
        if max_runtime > 0:
            valid_rt = (runtime > 0) & (runtime <= max_runtime)
            fit_ratio = (1.0 - (runtime / max_runtime)).clip(0, 1)
            filter_bonus += np.where(valid_rt, 2.0 + fit_ratio * 2.0, 0.0)

        if max_days > 0:
            valid_days = days.notna() & (days >= 0) & (days <= max_days)
            closeness = (1.0 - (days / max_days)).clip(0, 1)
            filter_bonus += np.where(valid_days, 1.0 + closeness * 1.0, 0.0)

        if min_rating > 0:
            margin = ((r - min_rating) / 2.0).clip(0, 1)
            filter_bonus += margin * 1.5

        query_clean = search_query.strip().lower()
        if query_clean:
            genre_match = dataframe["genre"].fillna("").str.lower().str.contains(query_clean, regex=False)
            filter_bonus += np.where(genre_match, 1.5, 0.0)

        context_pts = (base_runtime_pts + filter_bonus).clip(lower=-2.0, upper=10.0)

        is_expired = days.notna() & (days < 0)
        raw_total = (rating_pts + urgency_pts + popularity_pts + context_pts).clip(lower=0, upper=100)
        final_score = np.where(is_expired, 0.0, raw_total)

        return pd.Series(final_score, index=dataframe.index).round(1)

    df["priority_score"] = calculate_priority_score(df)

    view = df.copy()
    if search_query.strip():
        q = search_query.strip().lower()
        view = view[
            view["title"].fillna("").str.lower().str.contains(q, regex=False)
            | view["genre"].fillna("").str.lower().str.contains(q, regex=False)
        ]
    if platform != "Alle":
        view = view[view["platform"] == platform]
    if only_unwatched:
        view = view[view["watched"] == 0]
    if only_leaving:
        view = view[view["leaving_soon"] == 1]
    if hide_elsewhere:
        view = view[view["available_elsewhere"].fillna(0) == 0]
    if max_days > 0:
        view = view[view["days_left"].notna() & (view["days_left"] >= 0) & (view["days_left"] <= max_days)]
    view = view[view["imdb_rating"].fillna(0) >= min_rating]

    if max_runtime > 0:
        view = view[view["runtime"].notna() & (view["runtime"] > 0) & (view["runtime"] <= max_runtime)]

    if sort_by == "Ablaufdatum (dringend zuerst)":
        view = view.sort_values(["days_left", "priority_score"], ascending=[True, False], na_position="last")
    elif sort_by == "IMDb-Wertung (beste zuerst)":
        view = view.sort_values(["imdb_rating", "imdb_votes"], ascending=[False, False], na_position="last")
    else:
        view = view.sort_values("priority_score", ascending=False)

    last_updated = "–"
    if "last_checked" in df.columns and df["last_checked"].dropna().any():
        last_updated = str(df["last_checked"].dropna().max())[:10]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Filme in der Datenbank", len(df))
    c2.metric("Ungesehen", int((df["watched"] == 0).sum()))
    c3.metric("Treffer im aktuellen Filter", len(view))
    c4.metric("Zuletzt aktualisiert", last_updated)

    if not view.empty:
        top_pick = view.sort_values(
            ["priority_score", "days_left"],
            ascending=[False, True],
            na_position="last",
        ).iloc[0]

        pick_title = top_pick["title"]
        pick_year = f" ({int(top_pick['year'])})" if pd.notna(top_pick["year"]) else ""
        pick_platform = top_pick["platform"] or "Unbekannte Plattform"
        pick_runtime = (
            f" · {int(top_pick['runtime'])} Min."
            if pd.notna(top_pick["runtime"]) and top_pick["runtime"] > 0
            else ""
        )
        pick_rating = f" · ⭐ {top_pick['imdb_rating']:.1f} IMDb" if pd.notna(top_pick["imdb_rating"]) else ""
        pick_status = format_urgency_badge(top_pick["days_left"])

        st.markdown(
            f"""
            <div class="spotlight-card">
                <span class="spotlight-tag">🍿 HEUTE ABEND EMPFOHLEN · {pick_status}</span>
                <div class="spotlight-title">{pick_title}{pick_year}</div>
                <div class="spotlight-sub">
                    Auf <strong>{pick_platform}</strong>{pick_runtime}{pick_rating}
                    · Prioritäts-Score: <strong>{top_pick['priority_score']:.1f}</strong>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    head_left, head_right = st.columns([2, 1.4])
    with head_left:
        st.subheader("Deine Filmliste")
        st.caption("Wechsle zwischen interaktiver Tabelle und Karten-Ansicht.")
    with head_right:
        view_mode = st.radio(
            "Ansicht",
            ["📋 Tabelle", "🎬 Karten"],
            horizontal=True,
            label_visibility="collapsed",
        )

    if view_mode == "📋 Tabelle":
        editor_df = view[[
            "id", "watched", "available_elsewhere", "elsewhere_platforms",
            "title", "year", "platform", "genre",
            "runtime", "imdb_rating", "imdb_votes", "expiry_date", "days_left", "leaving_soon"
        ]].copy()
        editor_df["watched"] = editor_df["watched"].astype(bool)
        editor_df["available_elsewhere"] = editor_df["available_elsewhere"].fillna(0).astype(bool)
        editor_df["leaving_soon"] = editor_df["leaving_soon"].astype(bool)
        editor_df["status"] = editor_df["days_left"].apply(format_urgency_badge)
        editor_df["imdb_link"] = view.apply(build_imdb_url, axis=1)
        editor_df["trailer_link"] = view.apply(build_trailer_url, axis=1)

        edited = st.data_editor(
            editor_df,
            column_order=[
                "watched", "available_elsewhere", "elsewhere_platforms",
                "status", "title", "year", "platform", "genre",
                "runtime", "imdb_rating", "expiry_date", "imdb_link", "trailer_link", "leaving_soon"
            ],
            column_config={
                "id": None,
                "days_left": None,
                "imdb_votes": None,
                "watched": st.column_config.CheckboxColumn("Gesehen", default=False),
                "available_elsewhere": st.column_config.CheckboxColumn("Woanders", default=False),
                "elsewhere_platforms": st.column_config.TextColumn("Alternativen", disabled=True),
                "status": st.column_config.TextColumn("Dringlichkeit", disabled=True),
                "title": st.column_config.TextColumn("Film", disabled=True),
                "year": st.column_config.NumberColumn("Jahr", format="%d", disabled=True),
                "platform": st.column_config.TextColumn("Plattform", disabled=True),
                "genre": st.column_config.TextColumn("Genre", disabled=True),
                "runtime": st.column_config.NumberColumn("Min.", disabled=True),
                "imdb_rating": st.column_config.NumberColumn("IMDb", format="%.1f", disabled=True),
                "expiry_date": st.column_config.TextColumn("Ablaufdatum", disabled=True),
                "imdb_link": st.column_config.LinkColumn("IMDb-Seite", display_text="IMDb ↗"),
                "trailer_link": st.column_config.LinkColumn("Trailer", display_text="Trailer ↗"),
                "leaving_soon": st.column_config.CheckboxColumn("Abgangshinweis", disabled=True),
            },
            use_container_width=True,
            hide_index=True,
            key="film_table_editor",
        )

        changed_rows = edited[edited["watched"] != editor_df["watched"]]
        changed_elsewhere = edited[edited["available_elsewhere"] != editor_df["available_elsewhere"]]
        did_update = False

        if not changed_rows.empty:
            for _, row in changed_rows.iterrows():
                update_watched(int(row["id"]), bool(row["watched"]))
            did_update = True

        if not changed_elsewhere.empty:
            for _, row in changed_elsewhere.iterrows():
                update_available_elsewhere(int(row["id"]), bool(row["available_elsewhere"]))
            did_update = True

        if did_update:
            st.rerun()

    else:
        if view.empty:
            st.info("Keine Filme passen aktuell zu deinen Filtern.")
        else:
            cols = st.columns(3, gap="medium")
            for idx, (_, row) in enumerate(view.reset_index(drop=True).iterrows()):
                with cols[idx % 3]:
                    with st.container(border=True):
                        rating_txt = f"⭐ {row['imdb_rating']:.1f}" if pd.notna(row["imdb_rating"]) else "⭐ –"
                        plat_txt = row["platform"] or "Streaming"
                        year_txt = f" ({int(row['year'])})" if pd.notna(row["year"]) else ""
                        rt_txt = f"{int(row['runtime'])} Min." if pd.notna(row["runtime"]) and row["runtime"] > 0 else "Laufzeit unbekannt"
                        exp_txt = row["expiry_date"] if pd.notna(row["expiry_date"]) and str(row["expiry_date"]).strip() else "Kein Datum"
                        status_txt = format_urgency_badge(row["days_left"])

                        is_elsewhere = bool(row.get("available_elsewhere", 0))
                        else_plats = row.get("elsewhere_platforms")
                        else_badge = ""
                        if is_elsewhere:
                            label_plats = f": {else_plats}" if pd.notna(else_plats) and str(else_plats).strip() else ""
                            else_badge = f'<span class="elsewhere-pill">🔁 Woanders{label_plats}</span>'

                        st.markdown(
                            f"""
                            <span class="rating-pill">{rating_txt}</span>
                            <span class="stream-pill">{plat_txt}</span>
                            {else_badge}
                            <div class="spotlight-title">{row['title']}{year_txt}</div>
                            <div class="movie-meta">
                                {status_txt} · ⏳ {exp_txt}<br>
                                🎭 {row['genre'] or 'Genre offen'} · 🕒 {rt_txt}<br>
                                🔥 Score: <strong>{row['priority_score']:.1f}</strong>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                        b1, b2, b3, b4 = st.columns([1.05, 1.05, 0.7, 0.7])
                        is_watched = bool(row["watched"])
                        btn_label = "✅ Gesehen" if is_watched else "👁️ Gesehen"
                        if b1.button(btn_label, key=f"card_watch_{row['id']}", use_container_width=True):
                            update_watched(int(row["id"]), not is_watched)
                            st.rerun()

                        else_btn_label = "↩️ Behalten" if is_elsewhere else "🔁 Woanders"
                        if b2.button(else_btn_label, key=f"card_else_{row['id']}", use_container_width=True):
                            update_available_elsewhere(int(row["id"]), not is_elsewhere)
                            st.rerun()

                        b3.link_button("IMDb", build_imdb_url(row), use_container_width=True)
                        b4.link_button("Trailer", build_trailer_url(row), use_container_width=True)

    st.subheader("Prioritäten")
    ranked = view.sort_values("priority_score", ascending=False).head(10)
    if not ranked.empty:
        ranked_display = ranked[
            [
                "title",
                "platform",
                "imdb_rating",
                "imdb_votes",
                "expiry_date",
                "days_left",
                "priority_score",
            ]
        ].rename(columns={
            "title": "Film",
            "platform": "Plattform",
            "imdb_rating": "IMDb",
            "imdb_votes": "Stimmen",
            "expiry_date": "Ablaufdatum",
            "days_left": "Tage übrig",
            "priority_score": "Score",
        })

        styled_ranked = (
            ranked_display.style
            .map(style_days_left, subset=["Tage übrig"])
            .format(
                {
                    "IMDb": "{:.1f}",
                    "Stimmen": lambda x: f"{int(x):,}".replace(",", ".") if pd.notna(x) else "–",
                    "Tage übrig": "{:.0f}",
                    "Score": "{:.1f}",
                },
                na_rep="–",
            )
        )
        st.dataframe(styled_ranked, use_container_width=True, hide_index=True)

st.divider()
left, right = st.columns([2, 1])

with left:
    with st.expander("➕ Film manuell hinzufügen", expanded=df.empty):
        with st.form("add_film_form"):
            title = st.text_input("Filmtitel *")
            year = st.number_input("Erscheinungsjahr", min_value=1888, max_value=2100, value=2020)
            platform_new = st.selectbox("Plattform", ["Prime Video", "Netflix", "Disney+", "Andere"])
            genre = st.text_input("Genre")
            runtime = st.number_input("Laufzeit in Minuten", min_value=0, max_value=600, value=0)
            rating = st.number_input("IMDb-Rating (0 = unbekannt)", min_value=0.0, max_value=10.0, value=0.0, step=0.1)
            votes = st.number_input("IMDb-Stimmen", min_value=0, value=0, step=1000)
            leaving = st.checkbox("Als bald ablaufend markieren")
            expiry = st.date_input("Ablaufdatum (optional)", value=None)
            notes = st.text_area("Notizen")
            submitted = st.form_submit_button("Film speichern")
            if submitted:
                if not title.strip():
                    st.error("Bitte einen Filmtitel eingeben.")
                else:
                    add_film({
                        "title": title.strip(), "year": int(year), "platform": platform_new,
                        "country": "DE", "genre": genre, "runtime": int(runtime),
                        "imdb_rating": None if rating == 0 else float(rating),
                        "imdb_votes": None if votes == 0 else int(votes),
                        "letterboxd_rating": None, "leaving_soon": leaving,
                        "expiry_date": expiry.isoformat() if expiry else None,
                        "source": "manual",
                        "last_checked": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "watched": False,
                        "notes": notes,
                    })
                    st.success("Film gespeichert.")
                    st.rerun()

with right:
    with st.expander("Demo-Daten laden"):
        st.write("Fügt drei klar gekennzeichnete Beispieldatensätze hinzu.")
        if st.button("Demo-Filme hinzufügen"):
            demos = [
                {"title": "Beispiel-Thriller", "year": 2020, "platform": "Prime Video", "country": "DE", "genre": "Thriller", "runtime": 110, "imdb_rating": 7.8, "imdb_votes": 85000, "letterboxd_rating": None, "leaving_soon": True, "expiry_date": None, "source": "demo", "last_checked": date.today().isoformat(), "watched": False, "notes": "Fiktiver Beispieldatensatz"},
                {"title": "Beispiel-Drama", "year": 2018, "platform": "Netflix", "country": "DE", "genre": "Drama", "runtime": 125, "imdb_rating": 8.1, "imdb_votes": 230000, "letterboxd_rating": None, "leaving_soon": True, "expiry_date": None, "source": "demo", "last_checked": date.today().isoformat(), "watched": False, "notes": "Fiktiver Beispieldatensatz"},
                {"title": "Beispiel-Komödie", "year": 1996, "platform": "Prime Video", "country": "DE", "genre": "Komödie", "runtime": 117, "imdb_rating": 7.2, "imdb_votes": 42000, "letterboxd_rating": None, "leaving_soon": False, "expiry_date": None, "source": "demo", "last_checked": date.today().isoformat(), "watched": False, "notes": "Fiktiver Beispieldatensatz"}
            ]
            for film in demos:
                add_film(film)
            st.success("Demo-Daten eingefügt.")
            st.rerun()

    if not df.empty:
        with st.expander("Film löschen"):
            options = {f'{r["title"]} ({r["year"]}) – ID {r["id"]}': int(r["id"]) for _, r in df.iterrows()}
            chosen = st.selectbox("Film auswählen", list(options.keys()))
            chosen_id = options[chosen]
            if st.button("Film löschen"):
                delete_film(chosen_id)
                st.rerun()

if not df.empty:
    csv = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Filmliste als CSV exportieren", csv, "filmradar_filme.csv", "text/csv")