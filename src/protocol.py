"""Ηλεκτρονικό βοηθητικό βιβλίο πρωτοκόλλου.

Ακολουθεί τη μορφή του χειρόγραφου βιβλίου «Πρωτόκολλο Αλληλογραφίας»: κάθε αύξων αριθμός (α/α) είναι μία γραμμή
σε δύο αντικριστές σελίδες — αριστερά το εισερχόμενο, δεξιά το εξερχόμενο / η διεκπεραίωση. Η απάντηση σε ένα
εισερχόμενο γράφεται στο δεξί μισό του ίδιου α/α· ένα εξερχόμενο χωρίς εισερχόμενο παίρνει νέο α/α με κενό αριστερό μισό.

Το επίσημο βιβλίο παραμένει το χειρόγραφο. Κάθε μισό έχει σημάδι «αντιγράφηκε στο βιβλίο».
Αρχεία: <δεδομένα>/protokollo/<έτος>.json (π.χ. 2026.json ή 2026-2027.json)."""
import base64, os, re, time
from pathlib import Path
import core, store

IN_FIELDS = {'received': 'Χρονολογία παραλαβής', 'number': 'Αριθμός εισερχομένου εγγράφου', 'doc_date': 'Χρονολογία εγγράφου',
             'place': 'Τόπος στον οποίο εκδόθηκε', 'authority': 'Αρχή που το έχει εκδώσει', 'summary': 'Περίληψη εισερχομένου εγγράφου',
             'given_to': 'Διεύθυνση, Τμήμα, Γραφείο ή Πρόσωπο για το οποίο εκδόθηκε'}
OUT_FIELDS = {'to': 'Αρχή προς την οποία απευθύνεται', 'summary': 'Περίληψη εξερχομένου εγγράφου', 'out_date': 'Χρονολογία εξερχομένου',
              'done_date': 'Χρονολογία διεκπεραίωσης', 'done_number': 'Αριθμός διεκπεραίωσης', 'related': 'Σχετικοί αριθμοί',
              'folder': 'Φάκελος αρχείου', 'notes': 'Παρατηρήσεις'}
SIDES = ('in', 'out')
MAX_FILE = 15_000_000


def folder():
    return core.data_dir() / 'protokollo'


def year_key(date, mode='calendar'):
    """Σε ποιο βιβλίο (έτος αρίθμησης) ανήκει μια ημερομηνία."""
    d, m, y = core.dmy(date or core.today())
    if mode == 'school':
        return core.school_year_of(date or core.today())
    return str(y)


def path(key):
    if not re.fullmatch(r'\d{4}(-\d{4})?', str(key)):
        raise ValueError('Μη έγκυρο έτος πρωτοκόλλου.')
    return folder() / (str(key) + '.json')


def blank(key):
    return {'format': 'grammateia-protokollo', 'version': 1, 'year': key, 'start': 1, 'entries': []}


def load(key):
    return store.read(path(key), None) or blank(key)


def years():
    f = folder()
    keys = sorted((p.stem for p in f.glob('*.json') if re.fullmatch(r'\d{4}(-\d{4})?', p.stem)), reverse=True) if f.exists() else []
    return keys


def next_aa(data):
    return max([e['aa'] for e in data['entries']] + [int(data.get('start') or 1) - 1]) + 1


# ---------------------------------------------------------------- έλεγχος πεδίων
def _text(v, n=600):
    return ' '.join(str(v or '').split())[:n]


def clean_in(d):
    out = {k: _text(d.get(k), 1000 if k == 'summary' else 300) for k in IN_FIELDS}
    out['received'] = core.check_date(d.get('received') or core.today(), 'Χρονολογία παραλαβής')
    out['doc_date'] = core.check_date(d.get('doc_date'), 'Χρονολογία εγγράφου', False)
    if not out['authority']:
        raise ValueError('Γράψτε την αρχή που εξέδωσε το έγγραφο.')
    if not out['summary']:
        raise ValueError('Γράψτε την περίληψη του εισερχομένου.')
    return out


def clean_out(d, reply=False):
    out = {k: _text(d.get(k), 1000 if k == 'summary' else 300) for k in OUT_FIELDS}
    out['out_date'] = core.check_date(d.get('out_date') or core.today(), 'Χρονολογία εξερχομένου')
    out['done_date'] = core.check_date(d.get('done_date'), 'Χρονολογία διεκπεραίωσης', False) or (out['out_date'] if reply else '')
    if not out['to']:
        raise ValueError('Γράψτε την αρχή προς την οποία απευθύνεται.')
    if not out['summary']:
        raise ValueError('Γράψτε την περίληψη του εξερχομένου.')
    return out


def _find(data, eid):
    e = next((x for x in data['entries'] if x['id'] == eid), None)
    if not e:
        raise ValueError('Ο αριθμός πρωτοκόλλου δεν βρέθηκε (ίσως άλλαξε από άλλον υπολογιστή· η λίστα θα ανανεωθεί).')
    return e


def _touch(e, side):
    """Αλλαγή σε μισό που είχε ήδη αντιγραφεί: πρέπει να διορθωθεί και στο βιβλίο."""
    if e['copied'].get(side):
        e['copied'][side] = False
        e.setdefault('changed_after_copy', {})[side] = True
    e['updated'] = core.now()


# ---------------------------------------------------------------- ενέργειες (κάθε μία κάτω από κλείδωμα)
def add(kind, fields, mode='calendar', key=None, by=''):
    """Νέος α/α: kind = 'in' (εισερχόμενο) ή 'out' (εξερχόμενο χωρίς εισερχόμενο). Επιστρέφει (έτος, εγγραφή)."""
    if kind not in SIDES:
        raise ValueError('Άγνωστο είδος εγγραφής.')
    clean = clean_in(fields) if kind == 'in' else clean_out(fields)
    key = key or year_key(clean['received'] if kind == 'in' else clean['out_date'], mode)

    def fn(data):
        e = {'id': core.uid(), 'aa': next_aa(data), 'kind': kind, 'created': core.now(), 'updated': core.now(), 'by': by,
             'in': clean if kind == 'in' else None, 'out': clean if kind == 'out' else None,
             'copied': {'in': False, 'out': False}, 'changed_after_copy': {}, 'cancelled': False, 'cancel_reason': '', 'files': [], 'links': {}}
        data['entries'].append(e)
        return e
    return key, store.update(path(key), fn, lambda: blank(key))[1]


def set_side(key, eid, side, fields):
    """Συμπλήρωση ή διόρθωση ενός μισού (π.χ. η απάντηση στο δεξί μισό ενός εισερχομένου)."""
    if side not in SIDES:
        raise ValueError('Άγνωστη πλευρά.')

    def fn(data):
        e = _find(data, eid)
        if e['cancelled']:
            raise ValueError('Ο α/α ' + str(e['aa']) + ' έχει ακυρωθεί.')
        e[side] = clean_in(fields) if side == 'in' else clean_out(fields, reply=bool(e.get('in')))
        _touch(e, side)
        return e
    return store.update(path(key), fn, lambda: blank(key))[1]


def clear_side(key, eid, side):
    """Αφαίρεση του δεξιού μισού (π.χ. καταχωρίστηκε κατά λάθος). Το αριστερό μισό ενός εισερχομένου δεν σβήνεται."""
    def fn(data):
        e = _find(data, eid)
        if side != 'out' or e['kind'] == 'out':
            raise ValueError('Αυτό το μισό δεν αφαιρείται· χρησιμοποιήστε «Ακύρωση α/α».')
        e['out'] = None
        if e['copied'].get('out'):
            e.setdefault('changed_after_copy', {})['out'] = True
        e['copied']['out'] = False; e['updated'] = core.now()
        return e
    return store.update(path(key), fn, lambda: blank(key))[1]


def cancel(key, eid, reason, undo=False):
    """Ακύρωση α/α: ο αριθμός μένει δεσμευμένος και σημειώνεται «ΑΚΥΡΟ» (όπως στο βιβλίο). Δεν διαγράφεται ποτέ."""
    def fn(data):
        e = _find(data, eid)
        e['cancelled'] = not undo; e['cancel_reason'] = '' if undo else _text(reason, 300)
        for s in SIDES:
            if e['copied'].get(s):
                e['copied'][s] = False; e.setdefault('changed_after_copy', {})[s] = True
        e['updated'] = core.now()
        return e
    return store.update(path(key), fn, lambda: blank(key))[1]


def mark_copied(key, ids, side='both', value=True):
    """Σημάδι «αντιγράφηκε στο βιβλίο» για ένα ή και τα δύο μισά. Επιστρέφει πόσα μισά άλλαξαν."""
    sides = SIDES if side == 'both' else (side,)
    ids = set(ids)

    def fn(data):
        n = 0
        for e in data['entries']:
            if e['id'] not in ids:
                continue
            for s in sides:
                if (e.get(s) or e['cancelled']) and bool(e['copied'].get(s)) != value:
                    e['copied'][s] = value; n += 1
                if value:
                    e.setdefault('changed_after_copy', {}).pop(s, None)
        return n
    return store.update(path(key), fn, lambda: blank(key))[1]


def set_start(key, n):
    """Αρχικός α/α (όταν ξεκινά κανείς στη μέση της χρονιάς). Αλλάζει μόνο πριν από την πρώτη εγγραφή."""
    n = int(n)
    if not 1 <= n <= 99999:
        raise ValueError('Μη έγκυρος αριθμός.')

    def fn(data):
        if data['entries']:
            raise ValueError('Το βιβλίο του ' + key + ' έχει ήδη εγγραφές· ο αρχικός αριθμός δεν αλλάζει πια.')
        data['start'] = n
    store.update(path(key), fn, lambda: blank(key))
    return n


# ---------------------------------------------------------------- συνημμένα έγγραφα
def _safe(name):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', Path(str(name)).name).strip(' .') or 'eggrafo'
    return name[-120:]


def attach(key, eid, side, name, b64):
    raw = base64.b64decode(b64)
    if not 0 < len(raw) <= MAX_FILE:
        raise ValueError('Το αρχείο πρέπει να είναι έως 15 MB.')

    def fn(data):
        e = _find(data, eid)
        rel = Path(key) / ('%04d_%s_%s' % (e['aa'], side if side in SIDES else 'in', _safe(name)))
        dst = core.data_dir() / 'eggrafa' / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        base, k = dst, 2
        while dst.exists():
            dst = base.with_name('%s_%d%s' % (base.stem, k, base.suffix)); k += 1
        dst.write_bytes(raw)
        f = {'name': _safe(name), 'stored': dst.relative_to(core.data_dir() / 'eggrafa').as_posix(), 'side': side, 'added': core.now(), 'size': len(raw)}
        e.setdefault('files', []).append(f); e['updated'] = core.now()
        return f
    return store.update(path(key), fn, lambda: blank(key))[1]


def file_path(stored):
    base = (core.data_dir() / 'eggrafa').resolve()
    p = (base / stored).resolve()
    if base not in p.parents or not p.is_file():
        raise ValueError('Το αρχείο δεν βρέθηκε.')
    return p


# ---------------------------------------------------------------- αναζήτηση και εκκρεμότητες
def pending_sides(e):
    """Τα μισά που πρέπει να γραφτούν (ή να διορθωθούν) στο χειρόγραφο βιβλίο."""
    out = []
    for s in SIDES:
        if (e.get(s) or (e['cancelled'] and s == 'in')) and not e['copied'].get(s):
            out.append(s)
    return out


def search(data, q='', only=''):
    words = [w for w in core.fold(q).split() if w]
    out = []
    for e in data['entries']:
        if only == 'pending' and not pending_sides(e):
            continue
        if only == 'noreply' and (e['kind'] != 'in' or e.get('out') or e['cancelled']):
            continue
        if words:
            hay = core.fold(' '.join([str(e['aa'])] + [str(v) for s in SIDES for v in (e.get(s) or {}).values()] + [f['name'] for f in e.get('files', [])]))
            if not all(w in hay for w in words):
                continue
        out.append(e)
    return sorted(out, key=lambda e: -e['aa'])


def summary(data, alert_days=7):
    pend = [e for e in data['entries'] if pending_sides(e)]
    oldest = min((e['updated'] for e in pend), default='')
    old = sum(1 for e in pend if e['updated'] < time.strftime('%Y-%m-%d', time.localtime(time.time() - alert_days * 86400)))
    return {'total': len(data['entries']), 'next': next_aa(data), 'pending': len(pend), 'pending_halves': sum(len(pending_sides(e)) for e in pend),
            'old_pending': old, 'oldest_pending': oldest, 'noreply': sum(1 for e in data['entries'] if e['kind'] == 'in' and not e.get('out') and not e['cancelled']),
            'changed': sum(1 for e in data['entries'] if any((e.get('changed_after_copy') or {}).values()))}


def gaps(data):
    """Α/α που λείπουν στη σειρά (δεν πρέπει να συμβαίνει· έλεγχος ακεραιότητας)."""
    have = sorted(e['aa'] for e in data['entries'])
    if not have:
        return []
    start = int(data.get('start') or 1)
    s = set(have)
    return [n for n in range(start, have[-1] + 1) if n not in s]


def open_file(p):
    if os.name == 'nt':
        os.startfile(str(p))   # noqa: για τον χρήστη των Windows
    else:
        raise ValueError('Το άνοιγμα αρχείων γίνεται μόνο στα Windows.')
