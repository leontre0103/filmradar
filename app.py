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
    delete_film,
    import_csv,
    update_film_metadata,
    save_motn_departures,
    deduplicate_films,
    delete_expired_films,
)
st.set_page_config(page_title="FilmRadar", page_icon="🎬", layout="wide")
init_db()

st.title("🎬 FilmRadar")
st.caption("Dein persönlicher Überblick über sehenswerte Filme, die bald aus Streaming-Katalogen verschwinden.")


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

            progress.progress((i + 1) / len(films_to_enrich))

        st.sidebar.success(
            f"{updated_count} Filme mit IMDb-Daten ergänzt."
        )

        if not_found:
            st.sidebar.warning(
                "Nicht gefunden: " + ", ".join(not_found)
            )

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


if df.empty:
    st.info("Noch keine Filme gespeichert. Lade die Demodaten oder füge deinen ersten Film hinzu.")
else:
    today_ts = pd.Timestamp.today().normalize()
    df["days_left"] = (pd.to_datetime(df["expiry_date"], errors="coerce") - today_ts).dt.days
    def calculate_priority_score(dataframe: pd.DataFrame) -> pd.Series:
        # 1. IMDb-Rating in 6 Stufen – stärker gewichtet (0 bis 55 Punkte)
        r = dataframe["imdb_rating"].fillna(0).clip(0, 10)
        rating_pts = pd.Series(0.0, index=dataframe.index)

        rating_pts = np.where(
            r < 5.0,
            (r / 5.0) * 16.0,
            rating_pts,
        )
        rating_pts = np.where(
            (r >= 5.0) & (r < 6.0),
            16.0 + ((r - 5.0) / 1.0) * 9.0,
            rating_pts,
        )
        rating_pts = np.where(
            (r >= 6.0) & (r < 7.0),
            25.0 + ((r - 6.0) / 1.0) * 10.0,
            rating_pts,
        )
        rating_pts = np.where(
            (r >= 7.0) & (r < 7.5),
            35.0 + ((r - 7.0) / 0.5) * 5.5,
            rating_pts,
        )
        rating_pts = np.where(
            (r >= 7.5) & (r < 8.0),
            40.5 + ((r - 7.5) / 0.5) * 6.0,
            rating_pts,
        )
        rating_pts = np.where(
            r >= 8.0,
            46.5 + ((r - 8.0) / 2.0).clip(0, 1) * 8.5,
            rating_pts,
        )

        # 2. Dringlichkeit – bewusst etwas zurückgenommen, damit nicht nur Rot dominiert (0 bis 15 Punkte)
        days = dataframe["days_left"]
        urgency_pts = pd.Series(0.0, index=dataframe.index)
        urgency_pts = np.where((days >= 0) & (days <= 3), 15.0, urgency_pts)
        urgency_pts = np.where((days >= 4) & (days <= 7), 9.0, urgency_pts)
        urgency_pts = np.where((days >= 8) & (days <= 14), 5.0, urgency_pts)
        urgency_pts = np.where((days >= 15) & (days <= 30), 2.0, urgency_pts)
        urgency_pts = np.where(
            days.isna() & (dataframe["leaving_soon"].fillna(0) == 1),
            3.0,
            urgency_pts,
        )

        # 3. Beliebtheit nach IMDb-Stimmen – stärker gewichtet (0 bis 20 Punkte)
        votes = dataframe["imdb_votes"].fillna(0).clip(lower=0)
        popularity_pts = pd.Series(0.0, index=dataframe.index)
        popularity_pts = np.where(
            votes < 10_000,
            (votes / 10_000) * 6.0,
            popularity_pts,
        )
        popularity_pts = np.where(
            (votes >= 10_000) & (votes < 50_000),
            6.0 + ((votes - 10_000) / 40_000) * 4.5,
            popularity_pts,
        )
        popularity_pts = np.where(
            (votes >= 50_000) & (votes < 250_000),
            10.5 + ((votes - 50_000) / 200_000) * 5.5,
            popularity_pts,
        )
        popularity_pts = np.where(
            votes >= 250_000,
            16.0 + ((votes - 250_000) / 750_000).clip(0, 1) * 4.0,
            popularity_pts,
        )

        # 4. Basis-Laufzeitkomfort + Filter-Bump (inkl. Genre/Suchbegriff) (max. +10 Punkte)
        runtime = dataframe["runtime"].fillna(0)
        base_runtime_pts = pd.Series(0.0, index=dataframe.index)
        base_runtime_pts = np.where(
            (runtime >= 80) & (runtime <= 125),
            2.0,
            base_runtime_pts,
        )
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

        # Bereits abgelaufene Filme (days < 0) komplett nach hinten schieben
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
        last_updated = str(df["last_checked"].dropna().max())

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

        st.info(
            f"🎬 **Heute Abend empfiehlt FilmRadar:** **{pick_title}{pick_year}** "
            f"auf **{pick_platform}**{pick_runtime}{pick_rating} — **{pick_status}**"
        )

    st.subheader("Deine Filmliste")
    st.caption("Setze ein Häkchen in „Gesehen“, um einen Film direkt abzuhaken.")

    editor_df = view[[
        "id", "watched", "title", "year", "platform", "genre",
        "runtime", "imdb_rating", "imdb_votes", "expiry_date", "days_left", "leaving_soon"
    ]].copy()
    editor_df["watched"] = editor_df["watched"].astype(bool)
    editor_df["leaving_soon"] = editor_df["leaving_soon"].astype(bool)
    editor_df["status"] = editor_df["days_left"].apply(format_urgency_badge)


    def build_imdb_url(row):
        imdb_id = row.get("imdb_id")
        if pd.notna(imdb_id) and str(imdb_id).strip():
            return f"https://www.imdb.com/title/{str(imdb_id).strip()}/"
        return f"https://www.imdb.com/find/?q={quote_plus(str(row['title']))}"


    editor_df["imdb_link"] = view.apply(build_imdb_url, axis=1)
    editor_df["trailer_link"] = view.apply(
        lambda r: f"https://www.youtube.com/results?search_query={quote_plus(str(r['title']) + ' Trailer')}",
        axis=1,
    )

    edited = st.data_editor(
        editor_df,
        column_order=[
            "watched", "status", "title", "year", "platform", "genre",
            "runtime", "imdb_rating", "expiry_date", "imdb_link", "trailer_link", "leaving_soon"
        ],
        column_config={
            "id": None,
            "days_left": None,
            "imdb_votes": None,
            "watched": st.column_config.CheckboxColumn("Gesehen", default=False),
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
    if not changed_rows.empty:
        for _, row in changed_rows.iterrows():
            update_watched(int(row["id"]), bool(row["watched"]))
        st.rerun()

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
                {"title":"Beispiel-Thriller", "year":2020, "platform":"Prime Video", "country":"DE", "genre":"Thriller", "runtime":110, "imdb_rating":7.8, "imdb_votes":85000, "letterboxd_rating":None, "leaving_soon":True, "expiry_date":None, "source":"demo", "last_checked":date.today().isoformat(), "watched":False, "notes":"Fiktiver Beispieldatensatz"},
                {"title":"Beispiel-Drama", "year":2018, "platform":"Netflix", "country":"DE", "genre":"Drama", "runtime":125, "imdb_rating":8.1, "imdb_votes":230000, "letterboxd_rating":None, "leaving_soon":True, "expiry_date":None, "source":"demo", "last_checked":date.today().isoformat(), "watched":False, "notes":"Fiktiver Beispieldatensatz"},
                {"title":"Beispiel-Komödie", "year":1996, "platform":"Prime Video", "country":"DE", "genre":"Komödie", "runtime":117, "imdb_rating":7.2, "imdb_votes":42000, "letterboxd_rating":None, "leaving_soon":False, "expiry_date":None, "source":"demo", "last_checked":date.today().isoformat(), "watched":False, "notes":"Fiktiver Beispieldatensatz"}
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