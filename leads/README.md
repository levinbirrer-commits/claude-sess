# Leads: kleine lokale Betriebe und der Zustand ihrer Website

Erzeugt pro Kanton eine sortierte JSON-Liste. Reihenfolge der Schritte:

```bash
python3 collect.py ZG                    # OpenStreetMap
python3 overture.py 2026-12-16.0         # Overture Maps, ganze Schweiz, einmalig (Release angeben)
python3 build.py ZG merge                # zusammenführen, Ketten raus, Handelsregister abgleichen
python3 build.py ZG fetch                # eingetragene Websites abrufen (wiederholen, bis «0 left»)
python3 build.py ZG guess                # nicht eingetragene Websites suchen
python3 build.py ZG render               # Liste für den Browser
node render.js data/render/list_ZG.json data/render 0 1   # Handy-Test und Screenshots
python3 build.py ZG export 1000          # data/leads_ZG_1000.json
```

`data/review_<Kanton>.json` enthält die Sichtprüfung: `design` (ok / dated / poor je Screenshot), `closed`, `hijacked`,
`exclude`, `not_theirs`.

Alles unter `data/` (Kontaktdaten) bleibt lokal und gehört nicht ins öffentliche Repository.
Quellen: OpenStreetMap (ODbL), Overture Maps, swisstopo, Zefix über LINDAS. Google Maps wird nicht ausgelesen.
