"""Ολοήμερο πρόγραμμα: εγγεγραμμένοι, πρόωρη υποδοχή, ώρες αποχώρησης, τμήματα, μηνιαία παρουσιολόγια.

Ένα αρχείο ανά σχολικό έτος: <δεδομένα>/oloimero/<έτος>.json
  {cfg: {exits: ['15:00', '16:00'], sections: [{id, name}], min_section, max_section, min_early},
   kids: [{id, name, cls, exit, early, gender, address, phone, section, start, end}]}
Τα στοιχεία μένουν μόνο στον υπολογιστή του σχολείου. Τα όρια τμημάτων τα ορίζει ο χρήστης από την
εγκύκλιο της χρονιάς· η εφαρμογή μόνο προειδοποιεί.
"""
import datetime as dt
import html
import re

import core, leaves, store
from parousiologio import upper, check_month, MONTHS, DAYS

CLASSES = ['Α', 'Β', 'Γ', 'Δ', 'Ε', 'ΣΤ']
GENDERS = {'Α': 'ΑΓΟΡΙ', 'Κ': 'ΚΟΡΙΤΣΙ'}
DEFAULT_CFG = {'exits': ['15:00', '16:00'], 'sections': [], 'min_section': '', 'max_section': '', 'min_early': ''}
TIME = re.compile(r'^([01]?\d|2[0-3])[:.]([0-5]\d)$')


def _e(s):
    return html.escape(str(s or ''), quote=True)


def check_sy(sy):
    if not re.fullmatch(r'(\d{4})-(\d{4})', str(sy or '')) or int(sy[5:]) != int(sy[:4]) + 1:
        raise ValueError('Άγνωστο σχολικό έτος.')
    return sy


def path(sy):
    return core.data_dir() / 'oloimero' / ('%s.json' % check_sy(sy))


def _enrich(kids):
    """Διεύθυνση, τηλέφωνο και φύλο που λείπουν, από τους «Μαθητές» (με το ονοματεπώνυμο). Δεν αποθηκεύονται εδώ:
    αν αλλάξουν στους Μαθητές, φαίνονται αμέσως. Ό,τι έχει γραφτεί στο ολοήμερο έχει προτεραιότητα."""
    try:
        import students, anafores
        rows = students.load()['students']
    except Exception:
        return kids
    if not rows:
        return kids
    idx = {}
    for x in rows:
        tels = []
        for k in ('g1_mobile', 'g2_mobile', 'g1_phone1', 'g2_phone1', 'mobile', 'phone1'):
            v = ' '.join(str(x.get(k) or '').split())
            if v and v not in tels:
                tels.append(v)
        idx[_key(' '.join((x.get('surname', '') + ' ' + x.get('name', '')).split()))] = {
            'address': anafores.value(x, 'address'), 'phone': ' - '.join(tels[:2]), 'gender': _gender(x.get('gender'))}
    out = []
    for k in kids:
        m = idx.get(_key(k['name']))
        if m:
            k = {**k, **{f: m[f] for f in ('address', 'phone', 'gender') if not k.get(f) and m[f]}}
        out.append(k)
    return out


def load(sy):
    d = store.read(path(sy), {}) or {}
    cfg = {**DEFAULT_CFG, **(d.get('cfg') or {})}
    return {'cfg': cfg, 'kids': list(d.get('kids') or [])}


def _time(v):
    """«15:00», «15.00», «3:00», «03.00», 0.625 (ώρα του Excel) → «15:00»· κενό αν δεν είναι ώρα."""
    s = str(v or '').strip()
    if not s:
        return ''
    if re.fullmatch(r'0?\.\d+', s):                          # κλάσμα ημέρας του Excel
        mins = round(float(s) * 24 * 60)
        h, m = divmod(mins, 60)
    else:
        mt = TIME.match(s.replace(' ', ''))
        if not mt:
            raise ValueError('Η ώρα «%s» δεν είναι σωστή (π.χ. 15:00).' % s)
        h, m = int(mt.group(1)), int(mt.group(2))
    if h < 12:                                                # «3:00» / «04.00» στα φύλλα του σχολείου = απόγευμα
        h += 12
    return '%02d:%02d' % (h, m)


def _cls(v):
    s = upper(str(v or '').replace("'", '').replace('΄', '').replace('’', '')).strip().rstrip('.')
    s = {'A': 'Α', 'B': 'Β', 'E': 'Ε', 'ΣΤ': 'ΣΤ', 'ΣT': 'ΣΤ', 'ST': 'ΣΤ'}.get(s, s)
    m = re.match(r'(ΣΤ|[ΑΒΓΔΕ])', s)
    return m.group(1) if m else ''


def _gender(v):
    s = upper(v).strip()
    return 'Α' if s.startswith('Α') or s == 'A' else 'Κ' if s.startswith('Κ') or s == 'K' else ''


def _date(v):
    s = str(v or '').strip()
    if not s:
        return ''
    dt.date.fromisoformat(s)
    return s


def _key(name):
    return re.sub(r'[^Α-ΩA-Z0-9]', '', upper(core.strip_accents(str(name or ''))))


def _order(k):
    return (CLASSES.index(k['cls']) if k.get('cls') in CLASSES else 9, upper(core.strip_accents(k.get('name', ''))))


# ---------------------------------------------------------------- αποθήκευση
def save_cfg(sy, req):
    exits = []
    for x in req.get('exits') or []:
        t = _time(x)
        if t and t not in exits:
            exits.append(t)
    if not exits:
        raise ValueError('Χρειάζεται τουλάχιστον μία ώρα αποχώρησης.')
    secs = []
    for s in req.get('sections') or []:
        name = ' '.join(str(s.get('name') or '').split())[:40]
        if name:
            secs.append({'id': str(s.get('id') or '') or core.uid(), 'name': name})
    lim = {}
    for k in ('min_section', 'max_section', 'min_early'):
        v = str(req.get(k) or '').strip()
        if v and not (v.isdigit() and 0 < int(v) < 100):
            raise ValueError('Τα όρια μαθητών είναι αριθμοί από 1 έως 99.')
        lim[k] = v

    def fn(d):
        d['cfg'] = {'exits': sorted(exits), 'sections': secs, **lim}
        ids = {s['id'] for s in secs}
        for k in d.get('kids') or []:                       # τμήμα που σβήστηκε → χωρίς τμήμα
            if k.get('section') and k['section'] not in ids:
                k['section'] = ''
    store.update(path(sy), fn, {})
    return state(sy)


def _clean_kid(req, cfg):
    name = ' '.join(str(req.get('name') or '').split())[:80]
    if not name:
        raise ValueError('Γράψτε το ονοματεπώνυμο του παιδιού.')
    cls = _cls(req.get('cls'))
    if not cls:
        raise ValueError('Διαλέξτε τάξη.')
    ex = _time(req.get('exit'))
    early = bool(req.get('early'))
    if not ex and not early:
        raise ValueError('Διαλέξτε ώρα αποχώρησης ή πρόωρη υποδοχή.')
    start, end = _date(req.get('start')), _date(req.get('end'))
    if start and end and end < start:
        raise ValueError('Η διακοπή φοίτησης είναι πριν από την έναρξη.')
    sec = str(req.get('section') or '')
    if sec and sec not in {s['id'] for s in cfg['sections']}:
        sec = ''
    phone = re.sub(r'[^\d+ ,/]', '', str(req.get('phone') or ''))[:40]
    return {'name': name, 'cls': cls, 'exit': ex, 'early': early, 'gender': _gender(req.get('gender')),
            'address': ' '.join(str(req.get('address') or '').split())[:120], 'phone': phone.strip(),
            'section': sec if ex else '', 'start': start, 'end': end}


def save_kid(sy, req):
    kid = str(req.get('id') or '')

    def fn(d):
        cfg = {**DEFAULT_CFG, **(d.get('cfg') or {})}
        rec = _clean_kid(req, cfg)
        kids = d.setdefault('kids', [])
        if kid:
            cur = next((k for k in kids if k['id'] == kid), None)
            if not cur:
                raise ValueError('Το παιδί δεν βρέθηκε.')
            cur.update(rec)
        else:
            if any(_key(k['name']) == _key(rec['name']) for k in kids):
                raise ValueError('Ο/Η «%s» είναι ήδη γραμμένος/η.' % rec['name'])
            kids.append({'id': core.uid(), **rec})
    store.update(path(sy), fn, {})
    return state(sy)


def delete_kid(sy, kid):
    def fn(d):
        n = len(d.get('kids') or [])
        d['kids'] = [k for k in d.get('kids') or [] if k['id'] != kid]
        if len(d['kids']) == n:
            raise ValueError('Το παιδί δεν βρέθηκε.')
    store.update(path(sy), fn, {})
    return state(sy)


def add_students(sy, ids, ex, early):
    """Από τους «Μαθητές» (myschool): ονοματεπώνυμο και τάξη. Όσοι υπάρχουν ήδη παραλείπονται."""
    import students
    pick = {str(i) for i in ids or []}
    rows = [s for s in students.load()['students'] if s['id'] in pick]
    if not rows:
        raise ValueError('Δεν διαλέξατε μαθητές.')
    ex = _time(ex)
    if not ex and not early:
        raise ValueError('Διαλέξτε ώρα αποχώρησης ή πρόωρη υποδοχή.')
    added = []

    def fn(d):
        kids = d.setdefault('kids', [])
        have = {_key(k['name']) for k in kids}
        for s in rows:
            name = ' '.join((s.get('surname', '') + ' ' + s.get('name', '')).split())
            if not name or _key(name) in have:
                continue
            kids.append({'id': core.uid(), 'name': name, 'cls': _cls(s.get('grade') or s.get('section')), 'exit': ex,
                         'early': bool(early), 'gender': _gender(s.get('gender')), 'address': '', 'phone': '', 'section': '', 'start': '', 'end': ''})
            have.add(_key(name)); added.append(name)
    store.update(path(sy), fn, {})
    return {**state(sy), 'added': len(added)}


def quick(sy, req):
    """Εγγραφή με ένα κλικ από τον πίνακα ανά τμήμα: ώρα αποχώρησης και πρόωρη υποδοχή για έναν μαθητή.
    Χωρίς ώρα και χωρίς πρόωρη: όποιος γράφτηκε σήμερα σβήνεται (λάθος κλικ), οι άλλοι παίρνουν διακοπή φοίτησης από σήμερα."""
    ex, early, kid_id, sid = _time(req.get('exit')), bool(req.get('early')), str(req.get('id') or ''), str(req.get('student') or '')
    today = core.today()
    s = None
    if sid and not kid_id:
        import students
        s = next((x for x in students.load()['students'] if x['id'] == sid), None)
        if not s:
            raise ValueError('Ο μαθητής δεν βρέθηκε στους Μαθητές.')
    out = {'action': ''}

    def fn(d):
        kids = d.setdefault('kids', [])
        cur = next((k for k in kids if k['id'] == kid_id), None) if kid_id else None
        if kid_id and not cur:
            raise ValueError('Το παιδί δεν βρέθηκε.')
        if s and not cur:
            name = ' '.join((s.get('surname', '') + ' ' + s.get('name', '')).split())
            cur = next((k for k in kids if _key(k['name']) == _key(name)), None)
        if not ex and not early:
            if not cur or (cur.get('end') and cur['end'] <= today):
                return
            if cur.get('added') == today:
                kids.remove(cur); out['action'] = 'removed'
            else:
                cur['end'] = today; out['action'] = 'stopped'
            return
        if cur:
            out['action'] = 'back' if cur.get('end') else 'changed'
            cur.update(exit=ex, early=early, end='', section=cur.get('section', '') if ex else '')
        else:
            name = ' '.join((s.get('surname', '') + ' ' + s.get('name', '')).split())
            kids.append({'id': core.uid(), 'name': name, 'cls': _cls(s.get('grade') or s.get('section')), 'exit': ex, 'early': early,
                         'gender': _gender(s.get('gender')), 'address': '', 'phone': '', 'section': '', 'start': '', 'end': '', 'added': today})
            out['action'] = 'added'
    store.update(path(sy), fn, {})
    return {**state(sy), **out}


# ---------------------------------------------------------------- εισαγωγή από τα φύλλα Excel του σχολείου
HEAD = [('name', re.compile(r'ΟΝΟΜΑΤΕΠΩΝΥΜΟ|ΕΠΩΝΥΜΟ')), ('cls', re.compile(r'^ΤΑΞΗ')), ('exit', re.compile(r'ΑΠΟΧ')),
        ('address', re.compile(r'Δ\s*/\s*ΝΣΗ|ΔΙΕΥΘΥΝΣΗ')), ('phone', re.compile(r'ΤΗΛ')), ('gender', re.compile(r'ΦΥΛΟ')),
        ('early', re.compile(r'ΠΡΟΩΡΗΣ|ΠΡΩΙΝ'))]


def parse_xlsx(raw):
    """Πίνακες εγγραφέντων / παρουσιολόγια σε Excel: η γραμμή επικεφαλίδων βρίσκεται από τα ονόματα των στηλών.
    Φύλλο «Πρωινό»/«Πρόωρης» → πρόωρη υποδοχή· «1ο τμήμα» → τμήμα· «03.00»/«04.00» → ώρα αποχώρησης."""
    import students
    out = []
    for sheet, rows in students._sheets(raw):
        sname = upper(core.strip_accents(sheet))
        early_sheet = bool(re.search(r'ΠΡΩΙΝ|ΠΡΟΩΡ', sname))
        msec = re.search(r'(\d+)\s*Ο?\s*ΤΜΗΜΑ', sname)
        sec_name = ('%sο τμήμα' % msec.group(1)) if msec else ''
        try:
            sheet_exit = _time(sheet) if re.fullmatch(r'\d{1,2}[.:]\d{2}', sheet.strip()) else ''
        except ValueError:
            sheet_exit = ''
        head = None
        for r in rows:
            cells = [upper(core.strip_accents(c)) for c in r]
            if head is None:
                cols = {}
                for i, c in enumerate(cells):
                    for key, rx in HEAD:
                        if key not in cols and c and rx.search(c) and not (key == 'name' and 'ΠΑΤΡ' in c):
                            cols[key] = i; break
                if 'name' in cols and ('cls' in cols or 'exit' in cols):
                    head = cols
                continue
            g = lambda k: r[head[k]] if k in head and head[k] < len(r) else ''
            name = ' '.join(g('name').split())
            if not name or re.fullmatch(r'[\d\s.=()A-Z+*/-]*', name):
                continue
            cls = _cls(g('cls'))
            if not cls:
                continue
            try:
                ex = _time(g('exit')) or sheet_exit
            except ValueError:
                ex = sheet_exit
            early = early_sheet or upper(g('early')).strip() in ('ΝΑΙ', 'NAI', 'Χ', 'X', '✓')
            out.append({'name': name, 'cls': cls, 'exit': '' if early_sheet and not g('exit') else ex, 'early': early,
                        'gender': _gender(g('gender')), 'address': ' '.join(g('address').split()),
                        'phone': g('phone').strip(), 'section_name': sec_name})
    if not out:
        raise ValueError('Δεν βρέθηκε πίνακας με ονοματεπώνυμο και τάξη στο αρχείο.')
    return out


def import_xlsx(sy, raw):
    """Συγχώνευση κατά ονοματεπώνυμο: συμπληρώνονται/ενημερώνονται τα στοιχεία, δεν σβήνεται κανείς."""
    rows = parse_xlsx(raw)
    rep = {'new': 0, 'updated': 0}

    def fn(d):
        cfg = d.setdefault('cfg', dict(DEFAULT_CFG))
        cfg.setdefault('sections', [])
        kids = d.setdefault('kids', [])
        by = {_key(k['name']): k for k in kids}
        for r in rows:
            sec = ''
            if r['section_name']:
                s = next((x for x in cfg['sections'] if x['name'] == r['section_name']), None)
                if not s:
                    s = {'id': core.uid(), 'name': r['section_name']}; cfg['sections'].append(s)
                sec = s['id']
            cur = by.get(_key(r['name']))
            if cur:
                for k in ('cls', 'exit', 'gender', 'address', 'phone'):
                    if r[k]:
                        cur[k] = r[k]
                cur['early'] = cur.get('early') or r['early']
                if sec:
                    cur['section'] = sec
                rep['updated'] += 1
            else:
                k = {'id': core.uid(), 'name': r['name'], 'cls': r['cls'], 'exit': r['exit'], 'early': r['early'],
                     'gender': r['gender'], 'address': r['address'], 'phone': r['phone'], 'section': sec, 'start': '', 'end': ''}
                kids.append(k); by[_key(k['name'])] = k
                rep['new'] += 1
            if r['exit'] and r['exit'] not in cfg.setdefault('exits', list(DEFAULT_CFG['exits'])):
                cfg['exits'] = sorted(cfg['exits'] + [r['exit']])
    store.update(path(sy), fn, {})
    return {**state(sy), 'report': rep}


# ---------------------------------------------------------------- τμήματα
def auto_sections(sy, n):
    """Μοιράζει όσους μένουν το απόγευμα σε n τμήματα: κατά τάξη (μικρότερες μαζί), ισομερώς."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= 9:
        raise ValueError('Ο αριθμός τμημάτων είναι από 1 έως 9.')

    def fn(d):
        cfg = d.setdefault('cfg', dict(DEFAULT_CFG))
        secs = list(cfg.get('sections') or [])
        while len(secs) < n:
            secs.append({'id': core.uid(), 'name': '%dο τμήμα' % (len(secs) + 1)})
        secs = secs[:n]
        cfg['sections'] = secs
        pm = sorted([k for k in d.get('kids') or [] if k.get('exit') and not k.get('end')], key=_order)
        for k in d.get('kids') or []:
            k['section'] = ''
        size, extra = divmod(len(pm), n)
        i = 0
        for j, s in enumerate(secs):
            for k in pm[i:i + size + (j < extra)]:
                k['section'] = s['id']
            i += size + (j < extra)
    store.update(path(sy), fn, {})
    return state(sy)


# ---------------------------------------------------------------- κατάσταση
def active(k, on):
    """Γράφεται στο ολοήμερο στην ημερομηνία on (ISO)."""
    return (not k.get('start') or k['start'] <= on) and (not k.get('end') or k['end'] >= on)


def state(sy, on=None):
    d = load(sy)
    d['kids'] = _enrich(d.get('kids') or [])
    cfg, kids = d['cfg'], sorted(d['kids'], key=_order)
    on = on or core.today()
    now = [k for k in kids if active(k, on)]
    pm = [k for k in now if k.get('exit')]
    by_class = []
    for c in CLASSES:
        ks = [k for k in now if k['cls'] == c]
        by_class.append({'cls': c, 'boys': sum(k['gender'] == 'Α' for k in ks), 'girls': sum(k['gender'] == 'Κ' for k in ks),
                         'total': len(ks), 'early': sum(bool(k['early']) for k in ks)})
    warn = []
    mn, mx, me = (int(cfg[k]) if cfg.get(k) else 0 for k in ('min_section', 'max_section', 'min_early'))
    secs = []
    for s in cfg['sections']:
        c = sum(k.get('section') == s['id'] for k in pm)
        secs.append({**s, 'count': c})
        if mn and c < mn:
            warn.append('Το «%s» έχει %d παιδιά, λιγότερα από το ελάχιστο (%d).' % (s['name'], c, mn))
        if mx and c > mx:
            warn.append('Το «%s» έχει %d παιδιά, περισσότερα από το ανώτατο (%d).' % (s['name'], c, mx))
    no_sec = sum(not k.get('section') for k in pm)
    if cfg['sections'] and no_sec:
        warn.append('%d παιδιά του απογεύματος δεν έχουν τμήμα.' % no_sec)
    early = sum(bool(k['early']) for k in now)
    if me and early and early < me:
        warn.append('Η πρόωρη υποδοχή έχει %d παιδιά, λιγότερα από το ελάχιστο (%d).' % (early, me))
    if mx and pm and not cfg['sections']:
        need = -(-len(pm) // mx)
        if need > 1:
            warn.append('Με %d παιδιά το απόγευμα και ανώτατο %d ανά τμήμα χρειάζονται %d τμήματα.' % (len(pm), mx, need))
    return {'sy': sy, 'cfg': cfg, 'kids': kids, 'classes': CLASSES, 'by_class': by_class, 'sections': secs,
            'totals': {'all': len(now), 'early': early, 'afternoon': len(pm), 'left': len(kids) - len(now),
                       'by_exit': {t: sum(k['exit'] == t for k in pm) for t in cfg['exits']}},
            'warnings': warn, 'students_count': _students_count()}


def _students_count():
    try:
        import students
        return students.count()
    except Exception:
        return 0


# ---------------------------------------------------------------- εκτυπώσεις
CSS = '''@page{size:A4 %s;margin:9mm}
body{margin:0;font:11px/1.3 Arial,Helvetica,sans-serif;color:#000;background:#e9ecea;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.page{background:#fff;margin:10px auto;padding:7mm;box-sizing:border-box;break-after:page;width:%s}
table{border-collapse:collapse;width:100%%}td,th{border:1px solid #000;padding:2px 4px;vertical-align:middle}
th{background:#f2f2f2;font-size:10px}.c{text-align:center}.top td{border:0;padding:0 0 2px}
h1{font-size:13px;text-align:center;margin:8px 0}.sub{text-align:center;margin:-4px 0 8px;font-weight:bold}
.foot{display:flex;justify-content:space-between;margin-top:10px}.sig{text-align:center;min-width:70mm}.sp{height:34px}
.off{background:#cfcfcf}.out{background:repeating-linear-gradient(135deg,#fff 0 3px,#bbb 3px 4px)}
.grid td{height:17px;padding:0 3px}.grid th{padding:1px;font-size:9px}.sum{width:auto;margin-top:8px}.sum td,.sum th{padding:2px 8px}.legend{margin-top:6px;font-size:10px}
.legend i{display:inline-block;width:14px;height:10px;border:1px solid #000;vertical-align:middle;margin-right:4px}
.bar{position:sticky;top:0;background:#1F4A4D;color:#fff;padding:8px 14px;font:14px Arial;display:flex;gap:12px;align-items:center}
.bar button{font:inherit;padding:4px 12px;cursor:pointer}
@media print{body{background:#fff}.bar{display:none}.page{margin:0;width:auto;padding:0}}'''


def _doc(title, pages, landscape=True):
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>%s</title><style>%s</style>'
            '<div class="bar"><b>%s</b><span>Εκτύπωση ή «Αποθήκευση ως PDF» από το παράθυρο εκτύπωσης.</span>'
            '<button onclick="print()">Εκτύπωση</button></div>%s</html>') % (
        _e(title), CSS % (('landscape', '279mm') if landscape else ('portrait', '192mm')), _e(title), ''.join(pages))


def _school_head(school):
    sch = upper(school.get('name'))
    th = str(school.get('thesio') or '').strip()
    return ('<table class="top"><tr><td>%s</td></tr><tr><td>ΣΧΟΛΕΙΟ: %s</td></tr></table>' % (
        _e(upper(school.get('directorate') or school.get('directorate_head') or '')),
        _e(('%s - %s' % (upper(th), sch)) if th else sch)))


def _sign(school, when):
    place = school.get('place') or 'Λαμία'
    d = dt.date.fromisoformat(when)
    return ('<div class="foot"><div></div><div class="sig">%s, %d/%d/%d<br>Ο ΔΙΕΥΘΥΝΤΗΣ ΤΟΥ ΣΧΟΛΕΙΟΥ<div class="sp"></div>%s</div></div>' % (
        _e(place), d.day, d.month, d.year, _e(school.get('director_formal') or school.get('director') or '')))


LISTS = {'all': ('', 'Όλοι οι εγγεγραμμένοι'), 'early': ('ΤΜΗΜΑ ΠΡΟΩΡΗΣ ΥΠΟΔΟΧΗΣ (7.00-8.00)', 'Πρόωρη υποδοχή')}


def list_kinds(cfg):
    out = [{'id': k, 'label': v[1]} for k, v in LISTS.items()]
    out += [{'id': 'exit:' + t, 'label': 'Αποχώρηση %s' % t} for t in cfg['exits']]
    out += [{'id': 'sec:' + s['id'], 'label': s['name']} for s in cfg['sections']]
    return out


def _pick(kind, cfg, kids, on):
    kids = [k for k in kids if active(k, on)]
    if kind == 'all':
        return kids, ''
    if kind == 'early':
        return [k for k in kids if k['early']], LISTS['early'][0]
    if kind.startswith('exit:'):
        t = kind[5:]
        return [k for k in kids if k['exit'] == t], 'ΑΠΟΧΩΡΗΣΗ ΣΤΙΣ %s' % t
    if kind.startswith('sec:'):
        s = next((x for x in cfg['sections'] if x['id'] == kind[4:]), None)
        if s:
            return [k for k in kids if k.get('section') == s['id'] and k.get('exit')], upper(s['name'])
    raise ValueError('Άγνωστη λίστα.')


def print_list(sy, kind='all', on=None):
    """«Πίνακας εγγραφέντων ολοήμερου τμήματος», όπως το φύλλο του σχολείου, με σύνολα ανά τάξη και φύλο."""
    school = core.school()
    d = load(sy)
    d['kids'] = _enrich(d.get('kids') or [])
    on = on or core.today()
    kids, sub = _pick(kind, d['cfg'], sorted(d['kids'], key=_order), on)
    rows = ''.join('<tr><td class="c">%d</td><td>%s</td><td class="c">%s</td><td class="c">%s</td><td>%s</td><td>%s</td><td class="c">%s</td><td class="c">%s</td></tr>' % (
        i, _e(upper(k['name'])), _e(k['cls']), _e(k['exit'] or '—'), _e(k['address']), _e(k['phone']),
        _e(GENDERS.get(k['gender'], '')), 'ΝΑΙ' if k['early'] else 'ΟΧΙ') for i, k in enumerate(kids, 1))
    cnt = {c: [sum(k['cls'] == c and k['gender'] == g for k in kids) for g in ('Α', 'Κ')] for c in CLASSES}
    summ = ('<table class="sum"><tr><th>ΤΑΞΗ</th>%s<th>ΣΥΝΟΛΟ</th></tr><tr><th>ΑΓΟΡΙΑ</th>%s<td class="c"><b>%d</b></td></tr>'
            '<tr><th>ΚΟΡΙΤΣΙΑ</th>%s<td class="c"><b>%d</b></td></tr><tr><th>ΣΥΝΟΛΟ</th>%s<td class="c"><b>%d</b></td></tr></table>') % (
        ''.join('<th>%s</th>' % c for c in CLASSES),
        ''.join('<td class="c">%d</td>' % cnt[c][0] for c in CLASSES), sum(v[0] for v in cnt.values()),
        ''.join('<td class="c">%d</td>' % cnt[c][1] for c in CLASSES), sum(v[1] for v in cnt.values()),
        ''.join('<td class="c">%d</td>' % sum(1 for k in kids if k['cls'] == c) for c in CLASSES), len(kids))
    nog = sum(not k['gender'] for k in kids)
    page = ('<section class="page">%s<h1>ΠΙΝΑΚΑΣ ΕΓΓΡΑΦΕΝΤΩΝ ΟΛΟΗΜΕΡΟΥ ΤΜΗΜΑΤΟΣ ΣΧ. ΕΤΟΣ %s</h1>%s'
            '<table><thead><tr><th style="width:4%%">Α/Α</th><th style="width:23%%">ΟΝΟΜΑΤΕΠΩΝΥΜΟ ΠΑΙΔΙΟΥ</th><th style="width:5%%">ΤΑΞΗ</th>'
            '<th style="width:9%%">ΩΡΑ ΑΠΟΧΩΡΗΣΗΣ</th><th style="width:22%%">Δ/ΝΣΗ ΚΑΤΟΙΚΙΑΣ</th><th style="width:14%%">ΤΗΛ/ΝΟ ΕΠΙΚΟΙΝΩΝΙΑΣ</th>'
            '<th style="width:8%%">ΦΥΛΟ</th><th>ΦΟΙΤΗΣΗ ΣΤΟ ΤΜΗΜΑ ΠΡΟΩΡΗΣ ΥΠΟΔΟΧΗΣ (7.00-8.00)<br>ΝΑΙ / ΟΧΙ</th></tr></thead><tbody>%s</tbody></table>'
            '%s%s%s</section>') % (
        _school_head(school), _e(sy), ('<div class="sub">%s</div>' % _e(sub)) if sub else '',
        rows or '<tr><td colspan="8" class="c">Κανένα παιδί.</td></tr>', summ,
        ('<div class="legend">%d παιδιά χωρίς συμπληρωμένο φύλο.</div>' % nog) if nog else '', _sign(school, on))
    return _doc('Ολοήμερο %s · %s' % (sy, sub or 'Εγγεγραμμένοι'), [page])


def month_days(ym, school=None):
    check_month(ym)
    school = school or core.school()
    y, m = int(ym[:4]), int(ym[5:])
    hol = leaves.holidays(y, [x for x in str(school.get('local_holidays') or '').splitlines()])
    hol.setdefault(dt.date(y, 11, 17), '17 Νοεμβρίου (εορτή, αποχώρηση)') if m == 11 else None
    out, d = [], dt.date(y, m, 1)
    while d.month == m:
        out.append({'date': d.isoformat(), 'n': d.day, 'day': DAYS[d.weekday()], 'off': d.weekday() >= 5 or d in hol,
                    'holiday': hol.get(d, '') if d.weekday() < 5 else ''})
        d += dt.timedelta(days=1)
    return out


def _ranges(ns):
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(str(ns[i]) if i == j else '%d–%d' % (ns[i], ns[j])); i = j + 1
    return ', '.join(out)


def print_month(sy, ym, group='all'):
    """Μηνιαίο παρουσιολόγιο ανά ομάδα (πρόωρη υποδοχή / τμήμα), με σκιασμένα Σαββατοκύριακα και αργίες."""
    school = core.school()
    d = load(sy)
    d['kids'] = _enrich(d.get('kids') or [])
    days = month_days(ym, school)
    first, last = days[0]['date'], days[-1]['date']
    cfg = d['cfg']
    kids = [k for k in sorted(d['kids'], key=_order) if (not k.get('start') or k['start'] <= last) and (not k.get('end') or k['end'] >= first)]
    groups = []
    if group in ('all', 'early'):
        groups.append(('Παρουσιολόγιο Πρωινής Ζώνης (Πρόωρη υποδοχή 7:00-8:00)', [k for k in kids if k['early']], False))
    for s in cfg['sections']:
        if group in ('all', 'sec:' + s['id']):
            groups.append(('Παρουσιολόγιο Ολοήμερου · %s' % s['name'], [k for k in kids if k.get('section') == s['id'] and k['exit']], True))
    if group in ('all', 'pm') and not cfg['sections']:
        groups.append(('Παρουσιολόγιο Ολοήμερου', [k for k in kids if k['exit']], True))
    if not groups:
        raise ValueError('Άγνωστη ομάδα.')
    y, m = int(ym[:4]), int(ym[5:])
    pages = []
    for title, ks, with_exit in groups:
        if group == 'all' and not ks:
            continue
        head = ''.join('<th class="%s" title="%s">%s<br>%d</th>' % ('off' if x['off'] else '', _e(x['holiday']), x['day'], x['n']) for x in days)
        body = ''
        for i, k in enumerate(ks + [None] * 3, 1):
            cells = ''.join('<td class="%s"></td>' % ('off' if x['off'] else ('out' if k and not active(k, x['date']) else '')) for x in days)
            body += '<tr><td class="c">%s</td><td>%s</td><td class="c">%s</td>%s%s</tr>' % (
                i if k else '', _e(upper(k['name'])) if k else '', _e(k['cls']) if k else '',
                ('<td class="c">%s</td>' % _e(k['exit'] if k else '')) if with_exit else '', cells)
        hols = {}
        for x in days:
            if x['holiday']:
                hols.setdefault(x['holiday'], []).append(x['n'])
        hols = '; '.join('%s: %s' % (_ranges(v), k) for k, v in hols.items())
        pages.append(('<section class="page">%s<h1>%s</h1><div class="sub">%s %d</div>'
                      '<table class="grid" style="table-layout:fixed"><thead><tr><th style="width:22px">Αρ</th><th style="width:150px">Ονοματεπώνυμο</th>'
                      '<th style="width:28px">Τάξη</th>%s%s</tr></thead><tbody>%s</tbody></table>'
                      '<div class="legend"><i class="off"></i>Σαββατοκύριακο / αργία%s · <i class="out"></i>εκτός εγγραφής</div></section>') % (
            _school_head(school), _e(title), MONTHS[m - 1], y,
            '<th style="width:34px">Αποχ.</th>' if with_exit else '', head, body,
            (' (' + _e(hols) + ')') if hols else ''))
    if not pages:
        raise ValueError('Καμία ομάδα δεν έχει παιδιά αυτόν τον μήνα.')
    return _doc('Παρουσιολόγια ολοήμερου %s' % ym, pages)


# ---------------------------------------------------------------- από το School e-Forms (Εισερχόμενα)
def _safe_time(v):
    try:
        return _time(v)
    except ValueError:
        return ''


def _canon(name):
    """Όνομα από αίτηση γονέα («Νίκος Αλεξίου») → όπως στους Μαθητές («Αλεξίου Νίκος»), αν βρεθεί."""
    try:
        import students
        k = _key(name)
        for s in students.load()['students']:
            if k in (_key(s.get('surname', '') + s.get('name', '')), _key(s.get('name', '') + s.get('surname', ''))):
                return ' '.join(x for x in (s.get('surname'), s.get('name')) if x)
    except Exception:
        pass
    return ' '.join(str(name or '').split())


def eforms_kid(f):
    """Αίτηση εγγραφής στο Ολοήμερο (e-Forms «allday») → στοιχεία παιδιού για επιβεβαίωση από τον χρήστη."""
    zones = ' '.join(str(f.get('zone_%d_label' % i, '')) for i in range(6) if f.get('zone_%d' % i))
    zl = upper(zones)
    g = upper(f.get('student_gender_label') or f.get('student_gender'))
    addr = ' '.join(x for x in (f.get('street'), f.get('no')) if x)
    tail = ' '.join(x for x in (f.get('tk'), f.get('city')) if x)
    return {'name': _canon(f.get('student', '')), 'cls': _cls(f.get('class_label') or f.get('class')),
            'exit': _safe_time(f.get('leave_time_label') or f.get('leave_time')),
            'early': bool(re.search(r'ΠΡΟΩΡ|ΠΡΩΙΝ|7[:.]00', zl)), 'gender': 'Κ' if 'ΜΑΘΗΤΡΙΑ' in g else 'Α' if 'ΜΑΘΗΤΗΣ' in g else '',
            'address': ', '.join(x for x in (addr, tail) if x), 'phone': f.get('tel', ''), 'zones': zones}


def update_rows(sy, f):
    """Επικαιροποίηση (e-Forms «allday_update»): τα παιδιά της αίτησης και ποιο παιδί του Ολοημέρου είναι το καθένα."""
    kids = load(sy)['kids']
    out = []
    for i in range(1, 5):
        name = f.get('c%d_name' % i, '')
        if not name:
            continue
        m = next((k for k in kids if _key(k['name']) == _key(name) or _key(' '.join(reversed(name.split()))) == _key(k['name'])), None)
        out.append({'name': name, 'cls': _cls(f.get('c%d_class_label' % i) or f.get('c%d_class' % i)), 'exit': _safe_time(f.get('c%d_time' % i)),
                    'alone': f.get('c%d_pick' % i) == 'alone', 'match': {'id': m['id'], 'name': m['name'], 'exit': m['exit']} if m else None})
    return out


def apply_update(sy, f):
    rows = update_rows(sy, f)

    def fn(d):
        kids = d.setdefault('kids', [])
        for r in rows:
            if r['match']:
                k = next(k for k in kids if k['id'] == r['match']['id'])
                if r['exit']:
                    k['exit'] = r['exit']
                if r['cls']:
                    k['cls'] = r['cls']
            elif r['cls'] and r['exit']:
                kids.append({'id': core.uid(), 'name': _canon(r['name']), 'cls': r['cls'], 'exit': r['exit'], 'early': False, 'gender': '',
                             'address': '', 'phone': '', 'section': '', 'start': '', 'end': ''})
    store.update(path(sy), fn, {})
    return {**state(sy), 'applied': len(rows)}
