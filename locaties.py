#!/usr/bin/env python3
"""Ingebouwde ontvanger voor OwnTracks (HTTP-modus). Optioneel en standaard UIT.

Wie geen eigen locatie-logger heeft, kan de OwnTracks-app op de telefoon rechtstreeks
naar deze viewer laten sturen. De viewer bewaart de posities en gebruikt ze om de
route van een rit te tekenen, precies zoals hij dat met een externe logger doet.

Privacy, bewust zo:
- Staat alleen aan met `owntracks.aan` én een wachtwoord in config.json. Zonder
  wachtwoord wordt niets opgeslagen: een open eindpunt waar iedereen in het netwerk
  posities in kan schieten, is erger dan geen eindpunt.
- Van elk bericht worden vier dingen bewaard: tijdstip, breedte, lengte en
  nauwkeurigheid, met de apparaatnaam. Accu, wifinaam (SSID/BSSID), snelheid, regio's,
  foto's en de rest van het bericht worden niet opgeslagen.
- Alles staat in een eigen bestand, data/locaties.db, los van de clipdatabase. Weg
  ermee = alle posities weg. Met `bewaar_dagen` ruimt de viewer oude punten zelf op.
- Er is GEEN eindpunt dat de posities weer uitgeeft. Alleen de routeberekening leest
  ze, binnen het programma. Over HTTP komt hooguit een telling en de tijd van het
  laatste punt naar buiten, zodat je kunt zien of de telefoon iets stuurt.
- Er gaat niets naar buiten. Het tekenen van een weg gaat wel via de publieke
  routeplanner (OSRM), net als bij een externe logger; zie INSTALL.md.

De koppeling met de routes: `punten()` geeft dezelfde vorm als het /api/track-antwoord
van een externe logger. Staat er een `logger.url` ingesteld, dan gaat die voor.
"""
import secrets
import sqlite3
import sys
import time
from base64 import b64decode
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import store

DB_PATH = HERE / 'data' / 'locaties.db'
_laatst_opgeruimd = 0.0


def instellingen(cfg=None):
    cfg = cfg or store.load_config()
    return cfg.get('owntracks') or {}


def aan(cfg=None):
    return bool(instellingen(cfg).get('aan'))


def connect(pad=None):
    pad = Path(pad or DB_PATH)
    pad.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(pad)
    con.row_factory = sqlite3.Row
    con.execute('''CREATE TABLE IF NOT EXISTS punten (
                     bron TEXT NOT NULL,
                     tst  INTEGER NOT NULL,
                     lat  REAL NOT NULL,
                     lon  REAL NOT NULL,
                     acc  REAL,
                     PRIMARY KEY (bron, tst))''')
    con.execute('CREATE INDEX IF NOT EXISTS punten_tst ON punten (tst)')
    return con


# ── Ontvangen ─────────────────────────────────────────────────────────────────
def toegang(cfg, authorization):
    """None = welkom; anders de reden om te weigeren (zonder details over wat klopte)."""
    o = instellingen(cfg)
    if not o.get('aan'):
        return 'uit'
    wachtwoord = str(o.get('wachtwoord') or '')
    if not wachtwoord:
        return 'geen wachtwoord ingesteld'
    if not authorization or not authorization.lower().startswith('basic '):
        return 'niet aangemeld'
    try:
        gebruiker, _, gegeven = b64decode(authorization[6:].strip()).decode('utf-8').partition(':')
    except Exception:
        return 'niet aangemeld'
    goed_gebruiker = secrets.compare_digest(gebruiker, str(o.get('gebruiker') or gebruiker))
    goed_wachtwoord = secrets.compare_digest(gegeven, wachtwoord)
    return None if (goed_gebruiker and goed_wachtwoord) else 'niet aangemeld'


def bron_naam(apparaat='', bericht=None):
    """De naam van het apparaat: kopregel X-Limit-D, anders het laatste deel van het
    topic, anders de tweeletterige tid. Kort en zonder vreemde tekens."""
    bericht = bericht or {}
    naam = apparaat or str(bericht.get('topic') or '').rstrip('/').rpartition('/')[2] \
        or str(bericht.get('tid') or '') or 'telefoon'
    schoon = ''.join(c for c in naam if c.isalnum() or c in '-_.')[:40]
    return schoon or 'telefoon'


def opslaan(bericht, apparaat='', pad=None, cfg=None):
    """Bewaart één locatiebericht. Geeft True als het een bruikbare positie was.
    Alles wat geen positie is (transition, waypoint, status...) wordt genegeerd."""
    if not isinstance(bericht, dict) or bericht.get('_type') != 'location':
        return False
    try:
        lat, lon, tst = float(bericht['lat']), float(bericht['lon']), int(bericht['tst'])
    except (KeyError, TypeError, ValueError):
        return False
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return False
    if not (946684800 <= tst <= time.time() + 86400):     # 2000-01-01 .. morgen
        return False
    acc = bericht.get('acc')
    acc = float(acc) if isinstance(acc, (int, float)) else None
    con = connect(pad)
    con.execute('INSERT OR REPLACE INTO punten (bron, tst, lat, lon, acc) VALUES (?,?,?,?,?)',
                (bron_naam(apparaat, bericht), tst, round(lat, 6), round(lon, 6), acc))
    con.commit()
    opruimen(con, cfg)
    con.close()
    return True


def opruimen(con, cfg=None, nu=None):
    """Punten ouder dan `bewaar_dagen` gaan weg. Hooguit eens per uur; 0 = alles bewaren."""
    global _laatst_opgeruimd
    nu = nu or time.time()
    dagen = int(instellingen(cfg).get('bewaar_dagen') or 0)
    if dagen <= 0 or nu - _laatst_opgeruimd < 3600:
        return 0
    _laatst_opgeruimd = nu
    n = con.execute('DELETE FROM punten WHERE tst < ?', (int(nu - dagen * 86400),)).rowcount
    con.commit()
    return n


def stand(pad=None):
    """Alleen een telling en het moment van het laatste punt, geen posities."""
    if not Path(pad or DB_PATH).exists():
        return {'punten': 0, 'laatste': None}
    con = connect(pad)
    r = con.execute('SELECT count(*) AS n, max(tst) AS t FROM punten').fetchone()
    con.close()
    laatste = datetime.fromtimestamp(r['t'], timezone.utc).isoformat() if r['t'] else None
    return {'punten': r['n'], 'laatste': laatste}


# ── Uitgeven aan de routeberekening ───────────────────────────────────────────
def _epoch(lokaal, tz):
    """Een tijd zonder zone (zoals de ritten hem kennen) in de zone uit de instellingen."""
    d = datetime.fromisoformat(str(lokaal))
    if d.tzinfo is None:
        d = d.replace(tzinfo=tz)
    return int(d.timestamp())


def punten(van, tot, bron='', pad=None, cfg=None):
    """Zelfde vorm als het antwoord van een externe logger:
    [{'bron', 'ts' (ISO, UTC), 'lat', 'lon'}], op volgorde van tijd."""
    cfg = cfg or store.load_config()
    if not Path(pad or DB_PATH).exists():
        return []
    tz = ZoneInfo(cfg.get('timezone') or 'Europe/Amsterdam')
    sql = 'SELECT bron, tst, lat, lon FROM punten WHERE tst BETWEEN ? AND ?'
    args = [_epoch(van, tz), _epoch(tot, tz)]
    if bron:
        sql += ' AND bron = ?'
        args.append(bron)
    con = connect(pad)
    rows = con.execute(sql + ' ORDER BY tst', args).fetchall()
    con.close()
    return [{'bron': r['bron'], 'lat': r['lat'], 'lon': r['lon'],
             'ts': datetime.fromtimestamp(r['tst'], timezone.utc).isoformat()} for r in rows]


def haal(van, tot, bron='', timeout=20, cfg=None):
    """Posities tussen twee lokale tijden. Een externe logger (`logger.url`) gaat voor;
    anders de ingebouwde ontvanger als die aan staat; anders niets."""
    cfg = cfg or store.load_config()
    basis = (cfg.get('logger') or {}).get('url')
    if basis:
        import httpx
        params = {'van': datetime.fromisoformat(str(van)).isoformat(timespec='seconds'),
                  'tot': datetime.fromisoformat(str(tot)).isoformat(timespec='seconds')}
        if bron:
            params['bron'] = bron
        try:
            r = httpx.get(basis.rstrip('/') + '/api/track', params=params, timeout=timeout)
            r.raise_for_status()
            return r.json().get('punten', [])
        except Exception:
            return []
    if aan(cfg):
        return punten(van, tot, bron, cfg=cfg)
    return []

