"""Νομοθεσία από σύνδεσμο κοινής χρήσης του grafis.sch.gr (Nextcloud), χωρίς εφαρμογή συγχρονισμού (0.2.43).

- Κατεβαίνει ΜΟΝΟ η βάση αναζήτησης (legislation.db, ~55 MB) και ξανακατεβαίνει μόνο όταν αλλάξει
  (σύγκριση ETag μέσω του δημόσιου WebDAV του Nextcloud, το πολύ μία φορά στις 6 ώρες).
- Τα PDF κατεβαίνουν μόνο όταν ανοίξει κάποιος ένα έγγραφο, και μένουν στον υπολογιστή.
- Ο προεπιλεγμένος σύνδεσμος (και οι προτάσεις κοινών υποδειγμάτων) διαβάζονται από το defaults.json
  του αποθετηρίου στο GitHub, ώστε να αλλάζουν χωρίς νέα έκδοση· αν δεν υπάρχει σύνδεση, ισχύει το BUILTIN.
Όλα είναι δημόσια έγγραφα· κανένα προσωπικό δεδομένο δεν φεύγει από τον υπολογιστή.
"""
import base64, json, os, re, shutil, sqlite3, threading, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath

import core, store

DB_NAME = 'legislation.db'
SHARE_RE = re.compile(r'^(https://[^/\s]+|http://127\.0\.0\.1:\d+)/(?:index\.php/)?s/([A-Za-z0-9]+)')   # 127.0.0.1: μόνο για τις δοκιμές
DEFAULTS_URL = 'https://raw.githubusercontent.com/stam1966/grammateia-sxoleiou/main/defaults.json'
BUILTIN = {'law_share': 'https://grafis.sch.gr/index.php/s/3GC6R9AMQoKHN7e',
           'templates': [{'name': 'Δ.Π.Ε. Φθιώτιδας', 'url': 'https://grafis.sch.gr/index.php/s/WBZ85pMWaFiLLrM'}]}
CHECK_EVERY = 6 * 3600
_lock = threading.Lock()
LOG = None          # ο server βάζει εδώ τη log(), για να γράφονται τα λάθη λήψης στο app.log
STATE = {'running': False, 'done': 0, 'total': 0, 'error': '', 'url': ''}


def is_share(s):
    return bool(SHARE_RE.match(str(s or '').strip()))


def parts(url):
    m = SHARE_RE.match(str(url or '').strip())
    if not m:
        raise ValueError('Ο σύνδεσμος δεν είναι σύνδεσμος κοινής χρήσης του grafis (…/s/κωδικός).')
    return m.group(1), m.group(2)


def cache():
    d = core.local_data_dir() / 'nomothesia'
    d.mkdir(parents=True, exist_ok=True)
    return d


def lib_dir():
    return cache() / 'lib'


def _meta():
    return store.read(cache() / 'meta.json', {}) or {}


def _save_meta(m):
    store.write(cache() / 'meta.json', m)


# ---- προεπιλογές από το GitHub
def defaults():
    d = dict(BUILTIN)
    d.update({k: v for k, v in (store.read(cache() / 'defaults.json', {}) or {}).items() if k in BUILTIN and v})
    return d


def refresh_defaults():
    """Μία φορά την ημέρα: το defaults.json του αποθετηρίου (αν αλλάξει ο σύνδεσμος, ενημερώνονται όλοι)."""
    p = cache() / 'defaults.json'
    try:
        if p.exists() and time.time() - p.stat().st_mtime < 86400:
            return
        req = urllib.request.Request(DEFAULTS_URL, headers={'User-Agent': 'GrammateiaSxoleiou/' + core.VERSION})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read(200_000).decode('utf-8'))
        if isinstance(d, dict) and (not d.get('law_share') or is_share(d['law_share'])):
            store.write(p, {k: d[k] for k in BUILTIN if k in d})
    except Exception:
        pass


# ---- WebDAV του Nextcloud (δημόσιος σύνδεσμος: χρήστης = κωδικός του συνδέσμου, χωρίς κωδικό)
# Δύο διευθύνσεις: η παλιά /public.php/webdav (Basic με τον κωδικό του συνδέσμου) και η νέα
# /public.php/dav/files/<κωδικός>/ (χωρίς Basic). Αν η παλιά απαντήσει 401/403, δοκιμάζεται η νέα.
DAV = {'new': False, 'dl': False}   # dl: χωρίς WebDAV, από το /s/<κωδικός>/download (όπως ο browser)


def _dl_req(url, rel, headers=None):
    base, tok = parts(url)
    d, _, f = rel.strip('/').rpartition('/')
    q = urllib.parse.urlencode({'path': '/' + d, 'files': f})
    h = {'User-Agent': 'GrammateiaSxoleiou/' + core.VERSION}
    h.update(headers or {})
    return urllib.request.Request('%s/index.php/s/%s/download?%s' % (base, tok, q), headers=h)


def _probe(url, rel):
    """Υπάρχει το αρχείο στη διεύθυνση λήψης; → etag ή None."""
    try:
        with urllib.request.urlopen(_dl_req(url, rel, {'Range': 'bytes=0-15'}), timeout=20) as r:
            head = r.read(16)
            if not head.startswith(b'SQLite format 3'):
                return None
            return (r.headers.get('ETag') or r.headers.get('Last-Modified') or 'x').strip('"')
    except Exception as ex:
        if LOG:
            LOG('law share download probe', getattr(ex, 'code', type(ex).__name__), rel[:60])
        return None


def _dav_prefix(tok):
    return '/public.php/dav/files/%s/' % tok if DAV['new'] else '/public.php/webdav/'


def _req(url, rel, method='GET', headers=None):
    base, tok = parts(url)
    h = {'User-Agent': 'GrammateiaSxoleiou/' + core.VERSION}
    if not DAV['new']:
        h['Authorization'] = 'Basic ' + base64.b64encode((tok + ':').encode()).decode()
    h.update(headers or {})
    return urllib.request.Request(base + _dav_prefix(tok) + urllib.parse.quote(rel.strip('/')), method=method, headers=h)


def _list(url, rel='', depth=1):
    """[(σχετική διαδρομή, φάκελος;, etag, μέγεθος)] ενός φακέλου του συνδέσμου."""
    try:
        return _list1(url, rel, depth)
    except ValueError as ex:
        if DAV['new'] or not getattr(ex, 'auth', False):
            raise
        DAV['new'] = True
        try:
            out = _list1(url, rel, depth)
            if LOG:
                LOG('law share: νέα διεύθυνση WebDAV')
            return out
        except ValueError:
            DAV['new'] = False
            raise ex


def _list1(url, rel='', depth=1):
    try:
        with urllib.request.urlopen(_req(url, rel, 'PROPFIND', {'Depth': str(depth)}), timeout=30) as r:
            root = ET.fromstring(r.read(5_000_000))
    except urllib.error.HTTPError as ex:
        if LOG:
            LOG('law share PROPFIND', ex.code, rel[:80])
        if ex.code in (401, 403, 404, 405):
            e = ValueError('Ο σύνδεσμος του grafis δεν δίνει τα αρχεία (%s): είναι «Απόθεση αρχείου», έληξε ή έχει κωδικό. '
                             'Στο grafis, στην κοινή χρήση του φακέλου, ορίστε τον σύνδεσμο «Μόνο ανάγνωση».' % ex.code)
            e.auth = ex.code in (401, 403)
            raise e
        raise ValueError('Το grafis δεν απάντησε σωστά (%s).' % ex.code)
    except Exception as ex:
        raise ValueError('Δεν έγινε σύνδεση με το grafis (%s). Ελέγξτε το διαδίκτυο.' % type(ex).__name__)
    ns = {'d': 'DAV:'}
    out = []
    for resp in root.findall('d:response', ns):
        href = urllib.parse.unquote(resp.findtext('d:href', '', ns))
        path = href.split(_dav_prefix(parts(url)[1]).rstrip('/'), 1)[-1].strip('/')
        prop = resp.find('d:propstat/d:prop', ns)
        is_dir = prop is not None and prop.find('d:resourcetype/d:collection', ns) is not None
        etag = (prop.findtext('d:getetag', '', ns) if prop is not None else '').strip('"')
        size = int((prop.findtext('d:getcontentlength', '0', ns) if prop is not None else '0') or 0)
        out.append((path, is_dir, etag, size))
    return out


KNOWN = ['Για_εφαρμογή_γραμματείας/' + DB_NAME, DB_NAME]


def _head(url, rel):
    """ETag ενός αρχείου με HEAD (για δίκτυα που κόβουν το PROPFIND)· None αν δεν υπάρχει."""
    try:
        with urllib.request.urlopen(_req(url, rel, 'HEAD'), timeout=20) as r:
            return (r.headers.get('ETag') or r.headers.get('Last-Modified') or 'x').strip('"')
    except Exception:
        return None


def _locate(url, rel_hint=''):
    """(διαδρομή της βάσης, etag): με PROPFIND, κι αν αυτό αποτύχει, με HEAD στις γνωστές θέσεις."""
    try:
        rel = rel_hint or _find_db(url)
        info = [x for x in _list(url, rel, 0) if not x[1]]
        if not info and rel_hint:
            rel = _find_db(url); info = [x for x in _list(url, rel, 0) if not x[1]]
        return rel, (info[0][2] if info else '')
    except ValueError as ex:
        for rel in ([rel_hint] if rel_hint else []) + KNOWN:
            et = _head(url, rel)
            if et:
                if LOG:
                    LOG('law share: PROPFIND failed, HEAD ok', rel)
                return rel, et
        for rel in ([rel_hint] if rel_hint else []) + KNOWN:
            et = _probe(url, rel)
            if et:
                DAV['dl'] = True
                if LOG:
                    LOG('law share: WebDAV failed, download link ok', rel)
                return rel, et
        raise ex


def _find_db(url):
    """Πού είναι η βάση μέσα στον σύνδεσμο: στη ρίζα ή σε υποφάκελο (π.χ. «Για_εφαρμογή_γραμματείας»)."""
    items = _list(url)
    for path, d, etag, size in items:
        if not d and path.rsplit('/', 1)[-1] == DB_NAME:
            return path
    for path, d, _, _ in items:
        if d and path:
            for p2, d2, _, _ in _list(url, path):
                if not d2 and p2.rsplit('/', 1)[-1] == DB_NAME:
                    return p2
    raise ValueError('Δεν βρέθηκε το %s στον σύνδεσμο του grafis.' % DB_NAME)


def _download(url, rel, dest, progress=False):
    tmp = dest.with_name(dest.name + '.part')
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(_dl_req(url, rel) if DAV['dl'] else _req(url, rel), timeout=60) as r, open(tmp, 'wb') as f:
            if progress:
                STATE['total'] = int(r.headers.get('Content-Length') or 0); STATE['done'] = 0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                if progress:
                    STATE['done'] += len(chunk)
        for i in range(10):                    # στα Windows μια ανοιχτή αναζήτηση κρατά το αρχείο για λίγο
            try:
                os.replace(tmp, dest)
                return dest
            except PermissionError:
                time.sleep(0.5)
        raise ValueError('Η βάση νομοθεσίας είναι ανοιχτή και δεν αντικαταστάθηκε· θα ξαναδοκιμάσει αργότερα.')
    except urllib.error.HTTPError as ex:
        raise ValueError('Το αρχείο δεν κατέβηκε από το grafis (%s).' % ex.code)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def valid_db(p):
    """Η βάση που κατέβηκε είναι ολόκληρη; (Το build_search.py ξαναχτίζει το αρχείο επιτόπου· το grafis
    μπορεί να έχει πάρει μισό αρχείο.) Ελέγχει την κεφαλίδα SQLite, την ακεραιότητα και ότι έχει έγγραφα και ημερομηνία."""
    try:
        with open(p, 'rb') as f:
            if f.read(16) != b'SQLite format 3\x00':
                return False
        con = sqlite3.connect('file:' + urllib.parse.quote(Path(p).resolve().as_posix(), safe='/:') + '?mode=ro', uri=True, timeout=5)
        try:
            if con.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                return False
            built = con.execute("SELECT v FROM meta WHERE k='built'").fetchone()
            return bool(built and built[0]) and con.execute('SELECT COUNT(*) FROM documents').fetchone()[0] > 0
        finally:
            con.close()
    except (OSError, sqlite3.Error):
        return False


def db(url):
    p = cache() / DB_NAME
    return p if p.is_file() and _meta().get('url') == url else None


def sync(url, force=False, wait=True):
    """Κατεβάζει τη βάση αν λείπει ή άλλαξε στο grafis. Ασφαλές να τρέχει στο παρασκήνιο.
    wait=False (από το ensure): αν τρέχει ήδη λήψη, δεν περιμένει."""
    if not _lock.acquire(blocking=wait, timeout=-1 if not wait else 300):
        return
    try:
        STATE.update(running=True, error='', url=url)
        if LOG:
            LOG('law share sync', url.rsplit('/', 1)[-1], 'force' if force else '')
        m = _meta()
        same = m.get('url') == url
        have = (cache() / DB_NAME).is_file() and same
        if have and not force and time.time() - (m.get('checked') or 0) < CHECK_EVERY:
            return
        if not same:                           # άλλος σύνδεσμος: τα παλιά PDF δεν ισχύουν
            shutil.rmtree(lib_dir(), ignore_errors=True)
            m = {'url': url}
        rel, etag = _locate(url, m.get('db_rel') or '')
        if not (have and etag and etag == m.get('etag')):
            new = cache() / (DB_NAME + '.new')
            _download(url, rel, new, progress=True)
            if not valid_db(new):              # μισή βάση (ξαναχτίζεται εκείνη την ώρα): κρατάμε την παλιά, ξαναδοκιμάζουμε σε 30'
                try:
                    new.unlink()
                except OSError:
                    pass
                m['checked'] = time.time() - CHECK_EVERY + 1800
                if same:
                    _save_meta(m)
                raise ValueError('Η βάση στο grafis ενημερώνεται αυτή τη στιγμή· θα ξαναδοκιμάσει σε λίγο.' +
                                 (' Η αναζήτηση συνεχίζει με την προηγούμενη βάση.' if have else ''))
            for i in range(10):                # στα Windows μια ανοιχτή αναζήτηση κρατά το αρχείο για λίγο
                try:
                    os.replace(new, cache() / DB_NAME)
                    break
                except PermissionError:
                    time.sleep(0.5)
            else:
                raise ValueError('Η βάση νομοθεσίας είναι ανοιχτή και δεν αντικαταστάθηκε· θα ξαναδοκιμάσει αργότερα.')
        m.update(url=url, db_rel=rel, etag=etag, checked=time.time(), synced=time.strftime('%Y-%m-%d %H:%M'))
        _save_meta(m)
    except Exception as ex:
        STATE['error'] = str(ex) if isinstance(ex, ValueError) else 'Σφάλμα λήψης (%s).' % type(ex).__name__
        STATE['err_at'] = time.time()
        if LOG:
            LOG('law share error', type(ex).__name__, STATE['error'][:200])
    finally:
        STATE['running'] = False
        _lock.release()


_thread = {'t': None}


def busy():
    t = _thread['t']
    return bool(t and t.is_alive())


def ensure(url, force=False):
    """Ξεκινά τη λήψη/τον έλεγχο στο παρασκήνιο, αν δεν τρέχει ήδη."""
    if not url or busy():
        return
    if not force and STATE['error'] and STATE['url'] == url and time.time() - STATE.get('err_at', 0) < 120:
        return                                 # μόλις απέτυχε: κρατάμε το μήνυμα, ξαναδοκιμάζει σε 2 λεπτά
    STATE.update(error='', url=url)
    t = threading.Thread(target=sync, args=(url, force, False), daemon=True)
    _thread['t'] = t; t.start()


def state(url):
    m = _meta() if _meta().get('url') == url else {}
    return {'running': busy() and STATE['url'] == url, 'done': STATE['done'], 'total': STATE['total'],
            'error': STATE['error'] if STATE['url'] == url else '', 'synced': m.get('synced', ''), 'have': bool(db(url))}


def pdf(url, rel):
    """Το PDF στον υπολογιστή· αν δεν έχει κατέβει ακόμη, κατεβαίνει τώρα από τον σύνδεσμο."""
    rel = PureWindowsPath(rel).as_posix() if '\\' in rel else rel
    base = lib_dir().resolve()
    p = (base / rel).resolve()
    if base != p and base not in p.parents:
        raise ValueError('Μη έγκυρη διαδρομή εγγράφου.')
    if not p.is_file():
        _download(url, rel, p)
    return p
