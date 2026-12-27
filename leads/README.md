# Leads: kleine lokale Betriebe und der Zustand ihrer Website

Erzeugt für jeden Kanton eine nach Website-Bedarf sortierte JSON-Liste.

## Einmalig: Daten für die ganze Schweiz

```bash
python3 geo.py swissBOUNDARIES3D.gpkg    # Gemeindegrenzen und Einwohner (swisstopo)
python3 addresses.py amtliches-gebaeudeadressverzeichnis_ch.csv   # Gebäudeadressen (swisstopo), Sprache der Gemeinden
python3 overture.py 2026-12-16.0         # Overture Maps, Release angeben
python3 places.py                        # Overture-Orte den Gemeinden zuordnen
```

Das Handelsregister (Zefix über LINDAS) wird beim Zusammenführen pro Kanton geladen.

## Pro Kanton

```bash
python3 collect.py ZG LU                 # OpenStreetMap; vorhandene Kantone werden übersprungen
python3 build.py ZG merge                # zusammenführen, Ketten raus, Handelsregister abgleichen
python3 usual.py                         # lernen, welche Domainnamen je Branche und Sprache üblich sind (nach allen merge)
./guess_all.sh ZG LU                     # Websites abrufen und nicht eingetragene suchen (Protokoll in data/log)
python3 revisit.py ZG LU                 # Websites, die nicht erreichbar waren, später nochmals besuchen,
./guess_all.sh ZG LU                     # danach die Suche nochmals (geht schnell)
python3 build.py ZG render               # auffällige Seiten für den Handy-Test im echten Browser
node render.js data/render/list_ZG.json data/render 0 1 5 phone
python3 build.py ZG export               # bewerten: data/out/ZG.json
```

Jeder Schritt lässt sich wiederholen; was abgerufen und nachgeschlagen wurde, bleibt gespeichert. `guess_all.sh` wendet auch
verbesserte Regeln auf einen fertigen Kanton an (Schritte `refresh`, `fetch`, `guess`). Mehrere Kantone können gleichzeitig
laufen, aber nie zwei Schritte für denselben Kanton.

Wenn die Suche in allen Kantonen fertig ist, vergleicht `python3 elsewhere.py` (vor `render` und `export`, einmal) die Betriebe
ohne Website mit allen Seiten, die irgendwo in der Schweiz besucht wurden: Telefonnummer, E-Mail oder Name mit Adresse.

`python3 deliver.py` macht daraus die fertigen Dateien: ein Ordner pro Kanton mit Dateien zu 1000 Betrieben, die besten
zuerst, dazu eine Bestenliste der ganzen Schweiz (jeder Kunde nur einmal). Ketten, deren Website mindestens vier Gemeinden
bedient, fallen dabei weg; Filialen und Zweitbetriebe sind über `same_customer` verbunden.

## Was wo steht

| Datei | Aufgabe |
| --- | --- |
| `merge.py`, `normalize.py` | Quellen abgleichen, Doppelte und Ketten erkennen, Felder vereinheitlichen |
| `fetch_sites.py`, `resolver.py`, `prefetch.py` | Websites abrufen (robots.txt beachtet), Domains prüfen |
| `analyze.py`, `hosts.py` | Zustand einer Website beurteilen; Domainhändler, Portale und soziale Netzwerke erkennen |
| `design.py` | schätzt aus dem Quelltext, ob die Gestaltung veraltet wirkt; gelernt an von Auge beurteilten Seiten |
| `names.py`, `usual.py`, `find_site.py` | naheliegende und in der Branche übliche Domainnamen bilden und nur annehmen, wenn die Seite den Betrieb nachweislich nennt |
| `elsewhere.py` | Websites finden, die beim Besuch für einen anderen Betrieb aufgetaucht sind |
| `namesakes.py` | Ketten am Namen erkennen; Filialen, deren Schwesterbetrieb in der Nähe oder deren Firma an mehreren Orten eine Website hat; Domains, die auf gleichnamige Betriebe in vielen Orten passen und darum nichts beweisen |
| `export.py` | Note, Gründe und Warnhinweise je Betrieb |
| `deliver.py` | Dateien zum Weitergeben |

`data/review_<Kanton>.json` enthält die Sichtprüfung: `design` (ok / dated / poor je Screenshot), `closed`, `hijacked`,
`exclude`, `not_theirs`.

Alles unter `data/` (Kontaktdaten) bleibt lokal und gehört nicht ins öffentliche Repository.
Quellen: OpenStreetMap (ODbL), Overture Maps, swisstopo, Zefix über LINDAS. Google Maps wird nicht ausgelesen.
