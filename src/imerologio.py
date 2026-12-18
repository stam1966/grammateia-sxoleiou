"""Ημερολόγιο: επαναλαμβανόμενες εργασίες με υπενθύμιση, μεμονωμένες υπενθυμίσεις, αργίες.

<δεδομένα>/imerologio.json
  {tasks: [{id, title, days: [1, 15], months: [9..6], shift: 'next'|'none', page, note, active}],
   events: [{id, date, title, note}],
   done: {'<taskId>@<ημερομηνία>': 'ΥΥΥΥ-ΜΜ-ΗΗ ωω:λλ'}}
Η ημερομηνία κάθε εργασίας, αν πέσει σε Σαββατοκύριακο ή αργία, πάει στην επόμενη εργάσιμη.
"""
import datetime as dt
import re
import time

import core, leaves, store

FILE = 'imerologio.json'
PAGES = {'': 'Καμία', 'oloimero': 'Ολοήμερο', 'espa': 'Παρουσιολόγια ΕΣΠΑ', 'anlist': 'Αναπληρωτές', 'leavebook': 'Βιβλίο αδειών',
         'students': 'Μαθητές', 'protocol': 'Πρωτόκολλο', 'law': 'Νομοθεσία'}
SCHOOL_MONTHS = [9, 10, 11, 12, 1, 2, 3, 4, 5, 6]
DEFAULTS = [
    {'id': 'myschool', 'title': 'Επιβεβαίωση στοιχείων στο myschool', 'days': [1, 15], 'months': SCHOOL_MONTHS, 'page': '',
     'note': 'Έλεγχος και επιβεβαίωση των στοιχείων του σχολείου στο myschool.'},
    {'id': 'olo_dnsi', 'title': 'Κατάσταση εγγραφέντων ολοημέρου προς τη Διεύθυνση', 'days': [1],
     'months': [10, 11, 12, 1, 2, 3, 4, 5, 6], 'page': 'oloimero', 'note': 'Πίνακας εγγραφέντων από το Ολοήμερο.'},
    {'id': 'olo_par', 'title': 'Παρουσιολόγια ολοημέρου του μήνα', 'days': [1], 'months': SCHOOL_MONTHS, 'page': 'oloimero', 'note': ''},
    {'id': 'espa', 'title': 'Παρουσιολόγια αναπληρωτών του προηγούμενου μήνα', 'days': [1],
     'months': [10, 11, 12, 1, 2, 3, 4, 5, 6, 7], 'page': 'espa', 'note': 'Αν υπάρχουν αναπληρωτές ΕΣΠΑ.'},
]


def path():
    return core.data_dir() / FILE


def _base():
    return {'tasks': [dict(t, shift='next', active=True) for t in DEFAULTS], 'events': [], 'done': {}, 'since': core.today()}


def load():
    d = store.read(path(), None)
    if not isinstance(d, dict):
        return _base()
    return {'tasks': list(d.get('tasks') or []), 'events': list(d.get('events') or []), 'done': dict(d.get('done') or {}),
            'since': d.get('since') or core.today()}


def _save(fn):
    def wrap(d):
        if not d or 'tasks' not in d:
            d.clear(); d.update(_base())
        d.setdefault('events', []); d.setdefault('done', {}); d.setdefault('since', core.today())
        return fn(d)
    return store.update(path(), wrap, {})[1]


# ---------------------------------------------------------------- ημερομηνίες
def _holidays(years, school=None):
    school = school or core.school()
    local = [x for x in str(school.get('local_holidays') or '').splitlines()]
    out = {}
    for y in years:
        out.update(leaves.holidays(y, local))
    return out


def _work(d, hol):
    return d.weekday() < 5 and d not in hol


def _shift(d, hol):
    for _ in range(20):
        if _work(d, hol):
            return d
        d += dt.timedelta(days=1)
    return d


def occurrences(start, end, data=None, school=None):
    """Οι εργασίες και οι υπενθυμίσεις στο διάστημα [start, end] (ISO), ταξινομημένες."""
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if (b - a).days > 400:
        raise ValueError('Πολύ μεγάλο διάστημα.')
    d = data or load()
    hol = _holidays(range(a.year - 1, b.year + 2), school)
    out = []
    olo = core.has_oloimero(school)
    for t in d['tasks']:
        if t.get('active') is False or (t.get('page') == 'oloimero' and not olo):      # Γυμνάσιο/Λύκειο: χωρίς Ολοήμερο
            continue
        y, m = a.year, a.month
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)          # από τον προηγούμενο μήνα: η μετάθεση μπορεί να φέρει ημέρα μέσα στο διάστημα
        while (y, m) <= (b.year, b.month):
            if m in (t.get('months') or SCHOOL_MONTHS):
                for day in t.get('days') or [1]:
                    try:
                        base = dt.date(y, m, int(day))
                    except ValueError:
                        continue
                    when = _shift(base, hol) if t.get('shift', 'next') == 'next' else base
                    if a <= when <= b:
                        key = '%s@%s' % (t['id'], base.isoformat())
                        out.append({'key': key, 'task': t['id'], 'date': when.isoformat(), 'base': base.isoformat(), 'title': t['title'],
                                    'note': t.get('note', ''), 'page': t.get('page', ''), 'done': d['done'].get(key, ''), 'kind': 'task'})
            y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    for e in d['events']:
        if start <= e['date'] <= end:
            key = 'ev:%s' % e['id']
            out.append({'key': key, 'event': e['id'], 'date': e['date'], 'title': e['title'], 'note': e.get('note', ''), 'page': '',
                        'done': d['done'].get(key, ''), 'kind': 'event'})
    return sorted(out, key=lambda x: (x['date'], x['title']))


def pending(today=None, ahead=7):
    """Για την αρχική: όσα έχουν περάσει και δεν έγιναν (έως 60 ημέρες πίσω, όχι πριν από την πρώτη χρήση του
    ημερολογίου) και όσα έρχονται τις επόμενες ημέρες. Από κάθε εργασία μένει μόνο η πιο πρόσφατη εκκρεμότητα."""
    today = today or core.today()
    t = dt.date.fromisoformat(today)
    d = load()
    start = max((t - dt.timedelta(days=60)).isoformat(), d['since'])
    occ = occurrences(min(start, today), (t + dt.timedelta(days=ahead)).isoformat(), d)
    due, seen = [], {}
    for o in reversed([o for o in occ if o['date'] <= today and not o['done']]):
        k = o.get('task') or o['key']
        if k in seen:
            seen[k]['older'] = seen[k].get('older', 0) + 1
            continue
        seen[k] = o; due.append(o)
    return {'today': today, 'due': list(reversed(due)), 'soon': [o for o in occ if o['date'] > today]}


def month(ym):
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', str(ym or '')):
        raise ValueError('Άγνωστος μήνας.')
    y, m = int(ym[:4]), int(ym[5:])
    first = dt.date(y, m, 1); last = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
    school = core.school()
    hol = _holidays([y], school)
    d = load()
    return {'ym': ym, 'items': occurrences(first.isoformat(), last.isoformat(), d, school),
            'holidays': {k.isoformat(): v for k, v in hol.items() if k.year == y and k.month == m},
            'tasks': [t for t in d['tasks'] if core.has_oloimero(school) or t.get('page') != 'oloimero'],
            'pages': {k: v for k, v in PAGES.items() if k != 'oloimero' or core.has_oloimero(school)}, 'since': d['since'], **pending()}


# ---------------------------------------------------------------- αλλαγές
def set_done(key, value=True):
    key = str(key or '')
    if not re.fullmatch(r'(?:[\w-]{1,40}@\d{4}-\d{2}-\d{2}|ev:[\w-]{1,40})', key):
        raise ValueError('Άγνωστη εργασία.')

    def fn(d):
        if value:
            d['done'][key] = time.strftime('%Y-%m-%d %H:%M')
        else:
            d['done'].pop(key, None)
        cut = (dt.date.today() - dt.timedelta(days=800)).isoformat()            # τα πολύ παλιά «έγινε» δεν χρειάζονται
        for k in [k for k in d['done'] if k.split('@')[-1] < cut and '@' in k]:
            d['done'].pop(k)
    _save(fn)


def save_task(req):
    title = ' '.join(str(req.get('title') or '').split())[:120]
    if not title:
        raise ValueError('Γράψτε τι πρέπει να γίνει.')
    try:
        days = sorted({int(x) for x in req.get('days') or []})
    except (TypeError, ValueError):
        raise ValueError('Οι ημέρες του μήνα είναι αριθμοί από 1 έως 31.')
    if not days or any(not 1 <= x <= 31 for x in days):
        raise ValueError('Διαλέξτε ημέρα του μήνα (1 έως 31).')
    try:
        months = [int(x) for x in req.get('months') or []]
    except (TypeError, ValueError):
        months = []
    months = [m for m in months if 1 <= m <= 12]
    if not months:
        raise ValueError('Διαλέξτε τουλάχιστον έναν μήνα.')
    pg = str(req.get('page') or '')
    rec = {'title': title, 'days': days, 'months': months, 'shift': 'none' if req.get('shift') == 'none' else 'next',
           'page': pg if pg in PAGES else '', 'note': str(req.get('note') or '').strip()[:300], 'active': req.get('active', True) is not False}
    tid = str(req.get('id') or '')

    def fn(d):
        if tid:
            cur = next((t for t in d['tasks'] if t['id'] == tid), None)
            if not cur:
                raise ValueError('Η εργασία δεν βρέθηκε.')
            cur.update(rec)
        else:
            d['tasks'].append({'id': core.uid(), **rec})
    _save(fn)


def delete_task(tid):
    def fn(d):
        n = len(d['tasks'])
        d['tasks'] = [t for t in d['tasks'] if t['id'] != tid]
        if len(d['tasks']) == n:
            raise ValueError('Η εργασία δεν βρέθηκε.')
        for k in [k for k in d['done'] if k.startswith(tid + '@')]:
            d['done'].pop(k)
    _save(fn)


def save_event(req):
    title = ' '.join(str(req.get('title') or '').split())[:120]
    if not title:
        raise ValueError('Γράψτε την υπενθύμιση.')
    date = core.check_date(req.get('date'), 'Ημερομηνία')
    rec = {'date': date, 'title': title, 'note': str(req.get('note') or '').strip()[:300]}
    eid = str(req.get('id') or '')

    def fn(d):
        if eid:
            cur = next((e for e in d['events'] if e['id'] == eid), None)
            if not cur:
                raise ValueError('Η υπενθύμιση δεν βρέθηκε.')
            cur.update(rec)
        else:
            d['events'].append({'id': core.uid(), **rec})
    _save(fn)


def delete_event(eid):
    def fn(d):
        n = len(d['events'])
        d['events'] = [e for e in d['events'] if e['id'] != eid]
        if len(d['events']) == n:
            raise ValueError('Η υπενθύμιση δεν βρέθηκε.')
        d['done'].pop('ev:' + eid, None)
    _save(fn)


def restore_defaults():
    """Ξαναβάζει όποια από τις έτοιμες εργασίες λείπει."""
    def fn(d):
        have = {t['id'] for t in d['tasks']}
        for t in DEFAULTS:
            if t['id'] not in have:
                d['tasks'].append(dict(t, shift='next', active=True))
    _save(fn)
