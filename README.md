# FilmRadar

Lokaler Streaming-Filmassistent (MVP) für Windows.

## Voraussetzungen
- Python 3.10 oder neuer
- Internetverbindung nur für die Installation der Pakete; die Demo läuft danach lokal.

## Installation (Windows / PowerShell)
```powershell
cd FilmRadar
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Falls PowerShell die Aktivierung blockiert, kannst du stattdessen direkt ausführen:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Was der MVP kann
- Filme lokal in SQLite speichern
- Plattform, Status, Ablaufdatum, IMDb-Rating und Stimmenzahl verwalten
- Filme nach Priorität sortieren
- CSV-Datei importieren und exportieren
- Demo-Datensätze laden

## Datenquellen
Die Beispieldaten sind ausdrücklich nur Demodaten. Es gibt noch keinen automatischen Abruf von Prime Video oder Netflix.
Die Streaming-Datenbeschaffung wird als separates Modul ergänzt, sobald wir eine stabile und zulässige Quelle festgelegt haben.
IMDb-Ratings sollten bevorzugt aus den offiziellen IMDb-Datensätzen oder einer zulässigen API stammen; kein direktes IMDb-Webscraping.

## Datenbank
Die Datenbank `data/filmr​​adar.db` wird beim ersten Start automatisch erstellt.
Sie bleibt lokal auf deinem Rechner.
