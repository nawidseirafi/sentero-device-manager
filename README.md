# Sentero Device Manager

Kleine interne Verwaltungsanwendung fuer produzierte Sentero Boxen. Sie ist nicht Teil der Box-Firmware oder Appliance, sondern ein separates Werkzeug fuer Produktion, Support, Geraeteidentitaeten und Kundenverwaltung.

## Architektur

- Backend: Python, FastAPI, SQLAlchemy, Alembic.
- Datenbank: SQLite fuer V1, konfigurierbar per `SENTERO_DEVICE_MANAGER_DATABASE_URL`.
- Frontend: React, TypeScript, Vite, ohne schwere UI-Library.
- Default URL lokal: `http://127.0.0.1:8090`.

Die Anwendung erzeugt niemals automatisch eine `device_id`. Die UUID wird auf der Sentero Box erzeugt und im Device Manager gespeichert. Eine bestehende Geraete-ID kann im Detailpanel manuell korrigiert werden, solange sie eine UUID v4 ist und nicht bereits einem anderen Geraet gehoert.

## Datenmodell

`Device`

- `serial_number` unique, Format `STB-XXXXXXXX`
- `device_id` nullable, unique wenn vorhanden, UUID v4
- `status`
- `current_customer_id`
- `notes`
- `created_at`, `updated_at`
- `manufactured_at`, `shipped_at`, `activated_at`, `retired_at`

`Customer`

- `name`
- `customer_number` unique optional
- `email`, `phone`, `notes`
- `created_at`, `updated_at`

`DeviceAssignment`

- Historie der Kundenzuordnungen mit `assigned_at` und optional `unassigned_at`.

`AuditLog`

- Wichtige Aktionen wie Device-Anlage, UUID-Import, Statuswechsel, Kundenzuordnung, Bearbeitung und Loeschung.

## Regeln

- Seriennummernformat: `^STB-[0-9]{8}$`
- Setup-WLAN: `STB-00001234 -> Sentero-Setup-1234`
- `serial_number` wird zentral reserviert und sollte im Produktionsbetrieb nicht wiederverwendet werden. Manuelle Korrektur ist moeglich, wenn keine andere Box dieselbe Seriennummer nutzt.
- `device_id` ist eine von der Box erzeugte UUID v4.
- Kundenwechsel veraendert weder Seriennummer noch UUID.
- Fuer normale Produktionsablaeufe ist Ausmustern per Status `retired` besser als Loeschen. Loeschen ist fuer Fehleingaben/Testdaten verfuegbar.
- Kunden koennen nur geloescht werden, wenn keine Geraete und keine Zuordnungshistorie an ihnen haengen.
- Setup-SSID ist kein Primaerschluessel.
- UUID ist kein Authentifizierungstoken.

## Entwicklung

Backend:

```bash
cd sentero-device-manager
python3 -m venv .venv
. .venv/bin/activate
cd backend
pip install -r requirements.txt
mkdir -p data
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8090
```

Frontend:

```bash
cd sentero-device-manager/frontend
npm install
npm run dev
```

Im Development-Modus laeuft das Frontend auf `http://localhost:5174` und proxyt `/api` an `http://127.0.0.1:8090`.

## Production Start

```bash
cd sentero-device-manager/backend
SENTERO_DEVICE_MANAGER_HOST=127.0.0.1 \
SENTERO_DEVICE_MANAGER_PORT=8090 \
SENTERO_DEVICE_MANAGER_DATABASE_URL=sqlite:///data/sentero-devices.sqlite \
alembic upgrade head

uvicorn app.main:app --host 127.0.0.1 --port 8090
```

Wenn die App im LAN erreichbar sein soll, spaeter Login/User Accounts aktivieren. V1 ist fuer lokalen oder intern geschuetzten Betrieb ausgelegt.

## Docker

```bash
cd sentero-device-manager
docker compose up -d
```

Die SQLite-Datenbank liegt dann persistent unter `sentero-device-manager/data/`, Backups unter `sentero-device-manager/backups/`.

## Demo-Daten

Nur fuer Entwicklung:

```bash
cd sentero-device-manager/backend
../.venv/bin/python -m app.seed
```

Production-Datenbanken starten leer.

## Backup

Per API/UI kann ein SQLite-Backup erstellt werden:

```bash
curl -X POST http://127.0.0.1:8090/api/backup
```

Dateiname:

```text
backups/sentero-devices-YYYY-MM-DD-HHMMSS.sqlite
```

Alternativ bei gestoppter App:

```bash
cp data/sentero-devices.sqlite backups/sentero-devices-manual.sqlite
```

## Restore

App stoppen, Datenbank ersetzen, App starten:

```bash
cp backups/sentero-devices-2026-08-30-120000.sqlite data/sentero-devices.sqlite
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8090
```

## Produktionsworkflow

1. Device Manager oeffnen.
2. `+ Neue Box` klicken.
3. Vorgeschlagene Seriennummer bestaetigen, z. B. `STB-00000128`.
4. Datensatz anlegen. Damit ist die Seriennummer reserviert.
5. Installationsbefehl kopieren:

```bash
sudo ./first-install.sh --serial STB-00000128
```

6. Sentero Box installieren. Die Box erzeugt lokal ihre UUID v4.
7. Auf der Box ausfuehren:

```bash
sudo /opt/sentero/box/scripts/set-device-identity.py --show --json
```

8. JSON in `Geräteidentität importieren` einfuegen.
9. Device Manager verknuepft Seriennummer und UUID, wenn keine Konflikte bestehen.

Der Import akzeptiert ein flaches Objekt:

```json
{
  "serial_number": "STB-00000128",
  "device_id": "e7d8d57c-899a-45e6-a752-7321871a6a68",
  "setup_ssid": "Sentero-Setup-0128"
}
```

Auch verschachtelte oder camelCase-Objekte werden normalisiert, zum Beispiel:

```json
{
  "device": {
    "serialNumber": "STB-00000128",
    "deviceUuid": "e7d8d57c-899a-45e6-a752-7321871a6a68",
    "setupSsid": "Sentero-Setup-0128"
  }
}
```

Unterstuetzte Feldnamen sind unter anderem `serial_number`, `serialNumber`, `serial`, `device_id`, `deviceId`, `device_uuid`, `deviceUuid`, `uuid`, `setup_ssid`, `setupSsid` und `ssid`. Wenn `setup_ssid` angegeben ist, muss sie zur Seriennummer passen.

## Kundenworkflow

1. Kunde unter `Kunden` anlegen.
2. Geraet oeffnen.
3. Unter `Kundenzuordnung` Kunde auswaehlen.
4. Speichern.

Die Assignment-Historie bleibt erhalten. Jahre spaeter kann nach Seriennummer, vollstaendiger oder teilweiser UUID, Kundennamen oder Kundennummer gesucht werden.

Kunden koennen im Detailpanel bearbeitet werden. Loeschen ist nur fuer Kunden ohne Geraete und ohne Zuordnungshistorie moeglich, damit die Historie revisionssicher bleibt.

## Bearbeiten und Loeschen

Geraete koennen im Detailpanel bearbeitet werden:

- Seriennummer
- Geraete-ID
- Status
- Produktions-, Versand-, Aktivierungs- und Ausmusterungsdatum
- Notizen
- Kundenzuordnung

Geraete koennen geloescht werden. Dabei wird auch die lokale Zuordnungshistorie dieses Geraets entfernt. Fuer echte Produktionsgeraete sollte stattdessen der Status `retired` verwendet werden.

## Setup-Etikett

In der Geraetedetailansicht erzeugt der Device Manager ein fertiges druckbares Setup-Etikett als SVG und PDF.

- Format: 50 mm x 30 mm Querformat
- SVG: `width="50mm"`, `height="30mm"`, `viewBox="0 0 500 300"`
- PDF: eine Seite mit exakt 50 mm x 30 mm
- Inhalt: Sentero-Branding, Seriennummer, Setup-WLAN und WLAN-QR-Code
- Nicht enthalten: `device_id` / UUID

Der QR-Code ist der WLAN-Setup-QR. Der Payload entspricht dem offenen WLAN-Format, zum Beispiel:

```text
WIFI:T:nopass;S:Sentero-Setup-0002;;
```

Der Setup-WLAN-Name wird aus der Seriennummer abgeleitet, nicht manuell eingegeben. Dadurch kann kein Label mit falscher SSID erzeugt werden.

Download-Endpunkte:

```bash
curl -o sentero-STB-00000001-label.svg http://127.0.0.1:8090/api/devices/1/label.svg
curl -o sentero-STB-00000001-label.pdf http://127.0.0.1:8090/api/devices/1/label.pdf
```

Die Response setzt passende Content-Types und Dateinamen:

- `image/svg+xml`, `sentero-STB-00000001-label.svg`
- `application/pdf`, `sentero-STB-00000001-label.pdf`

Der alte reine QR-Endpunkt bleibt fuer Kompatibilitaet verfuegbar:

```bash
curl -o sentero-STB-00000001-setup-qr.svg http://127.0.0.1:8090/api/devices/1/setup-qr.svg
```

## CSV Export

```bash
curl -o sentero-devices.csv "http://127.0.0.1:8090/api/export/devices.csv"
```

Filter werden unterstuetzt:

```bash
curl -o active.csv "http://127.0.0.1:8090/api/export/devices.csv?status=active"
```

## JSON Export

```bash
curl -o sentero-devices.json "http://127.0.0.1:8090/api/export/devices.json"
```

Der JSON Export enthaelt Devices, Customers und Audit Logs und ist fuer spaetere Migrationen geeignet.

## Tests

```bash
cd sentero-device-manager/backend
../.venv/bin/python -m unittest discover -s tests

cd ../frontend
npm run tsc
npm run build
```

## Bekannte V1-Einschraenkungen

- Noch keine Benutzerverwaltung.
- Keine Cloud-Anbindung.
- Kein Remote-Zugriff auf Boxen.
- Kein Scanner-Modus; JSON-Import ist so strukturiert, dass Scanner/QR spaeter leicht angeschlossen werden koennen.
- Delete-Funktionen sind fuer Fehleingaben/Testdaten vorhanden, aber nicht als regulaerer Produktionsprozess gedacht.
