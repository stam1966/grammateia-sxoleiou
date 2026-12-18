"""Κοινά υποδείγματα αδειών από το grafis (0.2.36).

Ένας φάκελος στο grafis.sch.gr (Nextcloud του ΠΣΔ) κρατά τα υποδείγματα της Διεύθυνσης για όλα τα σχολεία.
Τον στήνει ένα σχολείο ή η Διεύθυνση· όποιος έχει δικαίωμα επεξεργασίας (π.χ. η υπεύθυνη αδειών) αλλάζει τα αρχεία.
Κάθε σχολείο δίνει στις Ρυθμίσεις → Υποδείγματα:
  - τον σύνδεσμο κοινής χρήσης του φακέλου (https://…/s/<κωδικός>), οπότε η εφαρμογή κατεβάζει το zip του φακέλου, ή
  - τον τοπικό φάκελο που συγχρονίζει η εφαρμογή Nextcloud.
Τα αρχεία αναγνωρίζονται από το όνομά τους (όπως στο «Ανέβασμα πολλών»). Υποφάκελος ή όνομα με «αναπληρ» / «ΕΣΠΑ» → αναπληρωτές.
Τίποτα δεν αλλάζει χωρίς έγκριση: ο έλεγχος δείχνει τι είναι νέο ή άλλαξε, και ο χρήστης επιλέγει τι θα περάσει.
Η βάση (κεφαλίδα και υπογραφή του σχολείου) δεν έρχεται ποτέ από τον κοινό φάκελο.
"""
import base64, hashlib, io, re, threading, urllib.request, zipfile
from pathlib import Path
import core, leaves, store

MAX_BYTES = 40_000_000
MAX_FILES = 200
EXTS = ('.docx', '.dotx', '.doc')
CACHE_HOURS = 6
_LOCK = threading.Lock()


def source():
    return str(core.settings().get('shared_tpl') or '').strip()


def set_source(value):
    v = str(value or '').strip()
    if v and not (v.startswith('https://') or Path(v).is_absolute()):
        raise ValueError('Δώστε τον σύνδεσμο κοινής χρήσης (https://…) ή τον πλήρη φάκελο στον υπολογιστή.')
    if v.startswith('https://') and not re.search(r'/s/[A-Za-z0-9]+', v):
        raise ValueError('Ο σύνδεσμος πρέπει να είναι σύνδεσμος κοινής χρήσης φακέλου του grafis (…/s/κωδικός).')
    if v and not v.startswith('https://') and not Path(v).is_dir():
        raise ValueError('Ο φάκελος δεν βρέθηκε.')
    core.save_settings(shared_tpl=v, shared_tpl_check={})
    return v


def download_url(link):
    """Σύνδεσμος κοινής χρήσης Nextcloud → λήψη ολόκληρου του φακέλου ως zip."""
    m = re.match(r'(https://[^?#]+?/s/[A-Za-z0-9]+)', link)
    if not m:
        raise ValueError('Μη έγκυρος σύνδεσμος κοινής χρήσης.')
    return m.group(1) + '/download'


def _files_from_zip(raw):
    out = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in z.infolist():
            if info.is_dir() or Path(info.filename).suffix.lower() not in EXTS or Path(info.filename).name.startswith(('~$', '.')):
                continue
            if info.file_size > 15_000_000 or len(out) >= MAX_FILES:
                continue
            out.append((info.filename, z.read(info)))
    return out


def fetch(src=None):
    """[(σχετική διαδρομή, bytes)] από τον σύνδεσμο ή τον φάκελο."""
    src = src if src is not None else source()
    if not src:
        return []
    if src.startswith('https://'):
        req = urllib.request.Request(download_url(src), headers={'User-Agent': 'GrammateiaSxoleiou/' + core.VERSION})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read(MAX_BYTES + 1)
                cd = r.headers.get('Content-Disposition', '')
        except Exception as ex:
            raise ValueError('Δεν έγινε σύνδεση με τον κοινό φάκελο (%s). Ελέγξτε τον σύνδεσμο και το διαδίκτυο.' % type(ex).__name__)
        if len(raw) > MAX_BYTES:
            raise ValueError('Ο κοινός φάκελος είναι πολύ μεγάλος.')
        if raw.startswith(b'PK') and not re.search(r'\.(docx|dotx)', cd, re.I):
            try:
                files = _files_from_zip(raw)
                if files or not re.search(r'\.(docx|dotx)', cd, re.I):
                    return files
            except zipfile.BadZipFile:
                pass
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)       # κοινή χρήση ενός μόνο αρχείου
        name = urllib.request.unquote(m.group(1)) if m else 'ypodeigma.docx'
        if Path(name).suffix.lower() in EXTS:
            return [(name, raw)]
        raise ValueError('Ο σύνδεσμος δεν έδωσε αρχεία Word. Ίσως ο φάκελος έχει κωδικό ή ο σύνδεσμος έληξε.')
    root = Path(src)
    if not root.is_dir():
        raise ValueError('Ο κοινός φάκελος δεν βρέθηκε στον υπολογιστή.')
    out = []
    for p in sorted(root.rglob('*')):
        if p.is_file() and p.suffix.lower() in EXTS and not p.name.startswith(('~$', '.')) and len(out) < MAX_FILES:
            if p.stat().st_size <= 15_000_000:
                out.append((str(p.relative_to(root)).replace('\\', '/'), p.read_bytes()))
    return out


def _variant(rel, raw):
    parts = core.strip_accents(rel).lower()
    if re.search(r'αναπλ|εσπα|espa|anapl|πδε\b', parts):
        return 'a'
    return leaves.guess_variant(Path(rel).name, raw)


def _local(tid, variant):
    m = store.read(leaves.tpl_dir() / (leaves.slot(tid, variant) + '.json'), {}) or {}
    return bool(leaves.template(tid, variant)), m


def check(src=None):
    """Σύγκριση κοινού φακέλου με τα υποδείγματα του σχολείου."""
    items = []
    for rel, raw in fetch(src):
        name = Path(rel).name
        tid = leaves.guess_type(name)
        sha = hashlib.sha256(raw).hexdigest()
        if not tid or tid == leaves.BASE:
            items.append({'rel': rel, 'name': name, 'status': 'unknown', 'label': ''})
            continue
        variant = _variant(rel, raw)
        has, meta = _local(tid, variant)
        if not has:
            status = 'new'
        elif meta.get('shared_sha') == sha:
            status = 'same'
        elif meta.get('source') == 'shared':
            status = 'changed'
        else:
            status = 'own'                                # δικό του υπόδειγμα του σχολείου: δεν προτείνεται αυτόματα
        items.append({'rel': rel, 'name': name, 'type': tid, 'variant': variant, 'status': status, 'sha': sha,
                      'label': leaves.BY_ID[tid]['label'] + (' — αναπληρωτές' if variant == 'a' else ''),
                      'local': meta.get('original', '') if has else ''})
    order = {'new': 0, 'changed': 1, 'own': 2, 'same': 3, 'unknown': 4}
    items.sort(key=lambda x: (order[x['status']], x.get('label') or x['name']))
    summary = {'at': core.now(), 'new': sum(x['status'] == 'new' for x in items), 'changed': sum(x['status'] == 'changed' for x in items)}
    core.save_settings(shared_tpl_check=summary)
    return {'source': src if src is not None else source(), 'items': items, **summary}


def cached_summary():
    """Για την Αρχική: ο τελευταίος έλεγχος, χωρίς σύνδεση (ο νέος γίνεται στο παρασκήνιο κάθε 6 ώρες)."""
    s = core.settings().get('shared_tpl_check') or {}
    return {'on': bool(source()), 'new': int(s.get('new') or 0), 'changed': int(s.get('changed') or 0), 'at': s.get('at', '')}


def refresh_if_old():
    if not source() or not _LOCK.acquire(blocking=False):
        return
    try:
        at = (core.settings().get('shared_tpl_check') or {}).get('at', '')
        import datetime as dt
        try:
            old = (dt.datetime.now() - dt.datetime.fromisoformat(at)).total_seconds() > CACHE_HOURS * 3600
        except Exception:
            old = True
        if old:
            try:
                check()
            except Exception:
                pass
    finally:
        _LOCK.release()


def apply(rels):
    """Περνά τα επιλεγμένα αρχεία στα υποδείγματα του σχολείου (τα παλιά μένουν στο «palia»)."""
    want = set(rels or [])
    if not want:
        raise ValueError('Δεν επιλέξατε υπόδειγμα.')
    done = []
    for rel, raw in fetch():
        if rel not in want:
            continue
        name = Path(rel).name
        tid = leaves.guess_type(name)
        if not tid or tid == leaves.BASE:
            continue
        variant = _variant(rel, raw)
        try:
            rep = leaves.save_template(tid, name, base64.b64encode(raw).decode(), variant)
            p = leaves.tpl_dir() / (leaves.slot(tid, variant) + '.json')
            store.update(p, lambda m: m.update(source='shared', shared_sha=hashlib.sha256(raw).hexdigest(), shared_rel=rel), {})
            done.append({'name': name, 'label': leaves.BY_ID[tid]['label'] + (' — αναπληρωτές' if variant == 'a' else ''),
                         'changes': rep.get('changes')})
        except ValueError as ex:
            done.append({'name': name, 'error': str(ex)})
    check()
    return {'results': done}
