"""Ποιοι απουσιάζουν μια ημέρα και ποιος αναπληρώνει: η εκτύπωση «Απουσιάζουν» για κάθε απόντα.

Απόντες: όσοι έχουν άδεια στο Βιβλίο αδειών εκείνη την ημέρα, όσοι δηλώθηκαν στις Αναπληρώσεις του Ωρολογίου
(apousies.json) και όσοι προστέθηκαν εδώ με το χέρι.
Ώρες, τμήματα και μαθήματα: από το στιγμιότυπο του Ωρολογίου (orologio.json, «lessons» ανά ημέρα), όταν υπάρχει.
Αναπληρώνει: ό,τι γραφτεί εδώ (εκπαιδευτικός ή κείμενο, π.χ. «ΜΟΙΡΑΣΜΑ»)· αλλιώς ό,τι έχει οριστεί στο Ωρολόγιο.

Αποθήκευση: data/anaplirwseis.json = {'days': {'YYYY-MM-DD': {'extra': [ονόματα], 'hidden': [ονόματα],
                                                             'rows': {'<όνομα>|<ώρα>': {'classes','subject','cover'}}}}}
"""
import datetime as dt
import re

import core, store, suite, leaves

FILE = 'anaplirwseis.json'
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
DEFAULT_PERIODS = [{'index': i, 'name': str(i + 1), 'start': ''} for i in range(6)]


def _read_common(name, fmt):
    for folder in (suite.common_dir(), suite.config_path().parent / suite.COMMON):
        f = folder / name
        d = store.read(f, None) if f.exists() else None
        if isinstance(d, dict) and d.get('format') == fmt:
            return d
    return None


def _date(s):
    if not DATE.match(str(s or '')):
        raise ValueError('Μη έγκυρη ημερομηνία.')
    return dt.date.fromisoformat(s)


def _label(per):
    return f"{per['name']}η" + (f" ({per['start']})" if per.get('start') else '')


def _store():
    return store.read(core.data_dir() / FILE, None) or {'days': {}}


def day(date, hide_type=False):
    d = _date(date)
    snap = core.orologio_snapshot()
    ab = _read_common('apousies.json', 'orologio-absences') or {}
    T = [t for t in core.teachers() if t.get('active') is not False]
    by_fold = {core.fold(t['name']): t for t in T}
    st = _store()['days'].get(date, {})

    # ώρες του κύριου ωραρίου
    if snap and snap.get('periods'):
        P = {p['index']: p for p in snap['periods']}
        if snap.get('main_periods'):
            main = [P[i] for i in snap['main_periods'] if i in P]
        else:      # παλαιότερο Ωρολόγιο: μόνο 1η–6η (όχι πρωινή ζώνη, ολοήμερο)
            main = [p for p in snap['periods'] if str(p.get('name')).strip() in ('1', '2', '3', '4', '5', '6')] or list(P.values())
    else:
        main = DEFAULT_PERIODS
    wd = d.weekday()
    sT = {}
    if snap and wd < len(snap.get('days', [])):
        for x in snap.get('teachers', []):
            sT[x['id']] = x
            sT[core.fold(x['name'])] = x

    absent = {}      # όνομα → {reason, periods(None=όλη), source}

    def add(name, reason, src, periods=None):
        cur = absent.get(name)
        if cur:
            cur['sources'].append(src)
            if periods is None:
                cur['periods'] = None
            elif cur['periods'] is not None:
                cur['periods'] = sorted(set(cur['periods']) | set(periods))
            if reason and reason not in cur['reason']:
                cur['reason'] = (cur['reason'] + ', ' + reason).strip(', ')
        else:
            absent[name] = {'reason': reason or '', 'periods': periods, 'sources': [src]}

    if d.weekday() < 5:
        sy = core.school_year_of(date)
        try:
            book = leaves.load(sy)
        except ValueError:
            book = {'entries': []}
        types = {t['id']: t['label'] for t in leaves.TYPES}
        for e in book.get('entries', []):
            if e.get('cancelled') or not (e.get('from', '') <= date <= e.get('to', '')):
                continue
            t = next((x for x in T if x['id'] == e.get('teacher_id')), None)
            name = t['name'] if t else (e.get('teacher') or {}).get('name', '')
            if name:
                add(name, 'άδεια' if hide_type else types.get(e.get('type'), 'άδεια'), 'leave')
        for a in ab.get('absences', []):
            if a.get('date') == date:
                t = by_fold.get(core.fold(a.get('name')))
                add(t['name'] if t else a.get('name', ''), a.get('reason', ''), 'orologio', a.get('periods'))
    for n in st.get('extra', []):
        add(n, '', 'manual')
    for n in st.get('hidden', []):
        absent.pop(n, None)

    covers = {}
    for c in ab.get('covers', []):
        if c.get('date') == date:
            for n in c.get('absent', []):
                covers[(core.fold(n), c.get('period'))] = c

    saved = st.get('rows', {})
    out = []
    for name in sorted(absent, key=lambda n: core.fold(n)):
        a = absent[name]
        t = by_fold.get(core.fold(name))
        sx = sT.get((t or {}).get('oro_id')) or sT.get(core.fold(name))
        les = {}
        day_les = (sx or {}).get('lessons') or []
        for x in (day_les[wd] if wd < len(day_les) else []):
            les.setdefault(x['period'], x)
        rows = []
        for per in main:
            j = per['index']
            off = a['periods'] is not None and j not in a['periods']
            x = les.get(j) if not off else None
            c = covers.get((core.fold(name), j))
            s = saved.get(f'{name}|{j}') or {}
            auto_cover = (c or {}).get('cover', '') or (('συνδιδασκαλία: ' + ', '.join(x['with'])) if x and x.get('with') else '')
            rows.append({'period': j, 'label': _label(per),
                         'classes': s.get('classes', ', '.join(x['classes']) if x else ''),
                         'subject': s.get('subject', x['subject'] if x else ''),
                         'cover': s['cover'] if 'cover' in s else auto_cover,
                         'teaches': bool(x) or bool(s.get('classes')), 'from_oro': bool(x)})
        out.append({'name': name, 'reason': a['reason'], 'sources': a['sources'],
                    'periods': a['periods'], 'manual': a['sources'] == ['manual'], 'rows': rows, 'matched': bool(sx)})
    need = sum(1 for x in out for r in x['rows'] if r['teaches'])
    open_ = sum(1 for x in out for r in x['rows'] if r['teaches'] and not r['cover'].strip())
    return {'date': date, 'weekday': d.weekday(), 'absent': out, 'periods': [_label(p) for p in main],
            'orologio': bool(snap), 'orologio_updated': (snap or {}).get('updated', ''), 'need': need, 'open': open_,
            'names': [t['name'] for t in T]}


def save(req):
    date = req.get('date'); _date(date)

    def fn(d):
        days = d.setdefault('days', {})
        cur = days.setdefault(date, {'extra': [], 'hidden': [], 'rows': {}})
        for k in ('extra', 'hidden'):
            if k in req:
                cur[k] = sorted({' '.join(str(x).split())[:120] for x in req[k] if str(x).strip()})
        for r in req.get('rows', []):
            name = ' '.join(str(r.get('name') or '').split()); j = r.get('period')
            if not name or type(j) is not int:
                continue
            cur['rows'][f'{name}|{j}'] = {k: ' '.join(str(r.get(k) or '').split())[:120] for k in ('classes', 'subject', 'cover')}
        # μόνο οι τελευταίες 400 ημέρες
        for k in sorted(days)[:-400]:
            days.pop(k)
    store.update(core.data_dir() / FILE, fn, {'days': {}})
    return day(date)


DAYS = ['Δευτέρα', 'Τρίτη', 'Τετάρτη', 'Πέμπτη', 'Παρασκευή', 'Σάββατο', 'Κυριακή']


def print_html(date):
    import anafores
    e = anafores._e
    D = day(date); d = _date(date)
    school = core.school()
    when = f"{DAYS[d.weekday()]} {d.strftime('%d/%m/%Y')}"
    blocks = []
    for a in D['absent']:
        rows = ''.join('<tr><td class="w">%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            e(r['label']), e(r['classes'] or '—'), e(r['subject'] or '—'), e(a['name'] if r['teaches'] else '—'),
            e(r['cover'] if r['teaches'] else '—')) for r in a['rows'])
        # ο λόγος (είδος άδειας) δεν τυπώνεται: το φύλλο κρεμιέται στο γραφείο εκπαιδευτικών
        blocks.append('<div class="blk"><div class="hd2"><b>Απουσιάζουν</b><span>%s</span></div><div class="nm">%s</div>'
                      '<table><thead><tr><th class="w">Ώρα</th><th>Τμήμα</th><th>Μάθημα</th><th>Απών/ούσα</th><th>Αναπληρώνει</th></tr></thead>'
                      '<tbody>%s</tbody></table></div>' % (e(when), e(a['name']), rows))
    body = ''.join(blocks) or '<p>Δεν απουσιάζει κανείς.</p>'
    css = ('@page{size:A4 portrait;margin:12mm}body{margin:0;font:13px/1.35 Arial,Helvetica,sans-serif;color:#000;background:#e9ecea}'
           '.page{background:#fff;margin:10px auto;padding:10mm;box-sizing:border-box;width:186mm}.sch{font-size:11px;color:#333;margin-bottom:6px}'
           '.blk{break-inside:avoid;margin:0 0 9mm}.hd2{display:flex;justify-content:space-between;border:1px solid #000;border-bottom:0;padding:5px 8px;font-size:14px;background:#eee}'
           '.nm{border:1px solid #000;border-bottom:0;padding:5px 8px;font-size:15px;font-weight:bold}.nm small{font-weight:normal;font-size:12px}'
           'table{border-collapse:collapse;width:100%}th,td{border:1px solid #000;padding:5px 7px;text-align:left}th{background:#f3f3f3;font-size:12px}td.w,th.w{width:86px;white-space:nowrap}'
           '.bar{position:sticky;top:0;background:#1F4A4D;color:#fff;padding:8px 14px;font:14px Arial;display:flex;gap:12px;align-items:center}.bar .grow{flex:1}.bar button{font:inherit;padding:4px 12px;cursor:pointer}'
           '@media print{body{background:#fff}.bar{display:none}.page{margin:0;width:auto;padding:0}}')
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>Αναπληρώσεις %s</title><style>%s</style><body>'
            '<div class="bar"><b>Αναπληρώσεις %s</b><span class="grow"></span><button onclick="print()">Εκτύπωση</button></div>'
            '<section class="page"><div class="sch">%s</div>%s</section></body></html>') % (e(when), css, e(when), e(school.get('name')), body)
