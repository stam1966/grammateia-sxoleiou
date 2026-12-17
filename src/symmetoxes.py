"""Δηλώσεις συμμετοχής σε δράσεις και εκδρομές (από το School e-Forms).

<δεδομένα>/symmetoxes/<σχολικό έτος>.json
  {acts: {key: {title, place, from, to, kind}}, decl: [{id, act, student, cls, section, consent, parent, tel, date, code, received}]}
Κρατιούνται μόνο όσα χρειάζονται για την κατάσταση συμμετοχής· όχι ΑΔΤ, όχι στοιχεία υγείας. Το email μένει
στο γραμματοκιβώτιο του σχολείου ως το επίσημο αρχείο.
"""
import datetime as dt
import html
import re

import core, store

KINDS = {'participation': 'Δράση', 'trip_multi': 'Πολυήμερη εκδρομή'}


def _k(v):
    return re.sub(r'[^Α-ΩA-Z0-9]', '', core.strip_accents(str(v or '')).upper())


def _sy(date):
    try:
        d = dt.date.fromisoformat(str(date)[:10])
    except ValueError:
        d = dt.date.today()
    y = d.year if d.month >= 9 else d.year - 1
    return '%d-%d' % (y, y + 1)


def path(sy):
    if not re.fullmatch(r'\d{4}-\d{4}', str(sy or '')):
        raise ValueError('Άγνωστο σχολικό έτος.')
    return core.data_dir() / 'symmetoxes' / ('%s.json' % sy)


def load(sy):
    d = store.read(path(sy), {}) or {}
    return {'acts': dict(d.get('acts') or {}), 'decl': list(d.get('decl') or [])}


def register(item):
    """Ένα εισερχόμενο e-Forms (participation / trip_multi) → εγγραφή στο βιβλίο. Νεότερη δήλωση αντικαθιστά παλιότερη."""
    f = item.get('data') or {}
    title = f.get('activity') or f.get('drasi_label') or 'Δράση'
    when = f.get('activity_date', '')[:10]
    key = f.get('drasi') if f.get('drasi') and f.get('drasi') != 'other' else 'x' + _k(title)[:30] + when.replace('-', '')
    key = re.sub(r'[^\w-]', '', key)[:60] or 'drasi'
    sy = _sy(when or f.get('date') or '')
    rec = {'id': item['id'], 'act': key, 'student': f.get('student', '')[:120],
           'cls': (f.get('class_label') or f.get('class', ''))[:10], 'section': (f.get('section_label') or f.get('section', ''))[:20],
           'consent': 'yes' if f.get('consent') == 'yes' else 'no' if f.get('consent') == 'no' else '',
           'parent': ' '.join(x for x in (f.get('surname'), f.get('name')) if x)[:120], 'tel': f.get('tel', '')[:40],
           'date': f.get('date', '')[:10], 'code': item.get('code', ''), 'received': item.get('received', '')}

    def fn(d):
        acts = d.setdefault('acts', {})
        acts.setdefault(key, {'title': title[:150], 'place': f.get('activity_place', '')[:150], 'from': when,
                              'to': f.get('activity_date_to', '')[:10], 'kind': KINDS.get(item.get('form'), 'Δράση')})
        decl = d.setdefault('decl', [])
        decl[:] = [x for x in decl if not (x['act'] == key and _k(x['student']) == _k(rec['student']))]
        decl.append(rec)
    store.update(path(sy), fn, {})
    return sy, key


def years():
    p = core.data_dir() / 'symmetoxes'
    return sorted((f.stem for f in p.glob('*.json')), reverse=True) if p.is_dir() else []


def _match_students(rows):
    """Ποιοι μαθητές του σχολείου (από τους «Μαθητές») αντιστοιχούν στις δηλώσεις."""
    import students
    st = students.load()['students']
    by = {}
    for s in st:
        for full in (s.get('surname', '') + s.get('name', ''), s.get('name', '') + s.get('surname', '')):
            by.setdefault(_k(full), []).append(s)
    for r in rows:
        m = by.get(_k(r['student'].replace(' ', '')), [])
        r['known'] = len(m) == 1
        if len(m) == 1:
            r['sid'] = m[0]['id']
            r['section'] = r['section'] or m[0].get('section', '')
    return st


def state(sy=''):
    ys = years()
    sy = sy or (ys[0] if ys else _sy(core.today()))
    d = load(sy)
    st = _match_students(d['decl'])
    acts = []
    for key, a in d['acts'].items():
        rows = sorted([x for x in d['decl'] if x['act'] == key], key=lambda x: (x['section'], core.strip_accents(x['student'])))
        secs = sorted({x['section'] for x in rows if x['section']})
        have = {x.get('sid') for x in rows}
        missing = [{'id': s['id'], 'name': ' '.join((s.get('surname', ''), s.get('name', ''))), 'section': s.get('section', '')}
                   for s in st if s.get('section') in secs and s['id'] not in have]
        acts.append({'key': key, **a, 'rows': rows, 'yes': sum(x['consent'] == 'yes' for x in rows), 'no': sum(x['consent'] == 'no' for x in rows),
                     'sections': secs, 'missing': missing})
    acts.sort(key=lambda a: a.get('from') or '', reverse=True)
    return {'sy': sy, 'years': ys or [sy], 'acts': acts}


def delete_act(sy, key):
    def fn(d):
        if key not in (d.get('acts') or {}):
            raise ValueError('Η δράση δεν βρέθηκε.')
        d['acts'].pop(key)
        d['decl'] = [x for x in d.get('decl') or [] if x['act'] != key]
    store.update(path(sy), fn, {})
    return state(sy)


def delete_decl(sy, did):
    def fn(d):
        n = len(d.get('decl') or [])
        d['decl'] = [x for x in d.get('decl') or [] if x['id'] != did]
        if len(d['decl']) == n:
            raise ValueError('Η δήλωση δεν βρέθηκε.')
    store.update(path(sy), fn, {})
    return state(sy)


def print_html(sy, key):
    S = state(sy)
    a = next((x for x in S['acts'] if x['key'] == key), None)
    if not a:
        raise ValueError('Η δράση δεν βρέθηκε.')
    e = lambda v: html.escape(str(v or ''), quote=True)
    fmt = lambda v: '%s/%s/%s' % (v[8:10], v[5:7], v[:4]) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', v or '') else (v or '')
    when = fmt(a['from']) + (' – ' + fmt(a['to']) if a.get('to') else '')
    body = ''.join('<tr><td class="n">%d</td><td>%s</td><td>%s</td><td class="c">%s</td><td>%s</td><td>%s</td></tr>' % (
        i, e(r['student']), e(r['section'] or r['cls']), {'yes': 'ΝΑΙ', 'no': 'ΟΧΙ'}.get(r['consent'], '—'), e(r['parent']), e(fmt(r['date'])))
        for i, r in enumerate(a['rows'], 1))
    miss = ''.join('<tr><td class="n">%d</td><td>%s</td><td>%s</td></tr>' % (i, e(m['name']), e(m['section'])) for i, m in enumerate(a['missing'], 1))
    school = core.school()
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>%s</title><style>@page{size:A4;margin:12mm}'
            'body{margin:0;font:11.5px/1.35 Arial,sans-serif;background:#e9ecea}.page{background:#fff;width:186mm;margin:10px auto;padding:8mm;box-sizing:border-box}'
            'h1{font-size:15px;margin:4px 0}h2{font-size:13px;margin:14px 0 4px}table{border-collapse:collapse;width:100%%}th,td{border:1px solid #000;padding:3px 6px;text-align:left}'
            'th{background:#eee}.n{width:26px;text-align:center}.c{text-align:center}.sum{margin:6px 0}'
            '.bar{position:sticky;top:0;background:#1F4A4D;color:#fff;padding:8px 14px;font:14px Arial;display:flex;gap:12px;align-items:center}.bar button{font:inherit;padding:4px 12px}'
            '@media print{body{background:#fff}.bar{display:none}.page{margin:0;width:auto;padding:0}}</style>'
            '<div class="bar"><b>%s</b><button onclick="print()">Εκτύπωση</button></div><section class="page"><div>%s</div><h1>Κατάσταση συμμετοχής: %s</h1>'
            '<div>%s%s</div><div class="sum">Δηλώσεις: <b>%d</b> · συναινούν: <b>%d</b> · δεν συναινούν: <b>%d</b>%s</div>'
            '<table><thead><tr><th class="n">Α/Α</th><th>Μαθητής/τρια</th><th>Τμήμα</th><th>Συναίνεση</th><th>Γονέας/κηδεμόνας</th><th>Ημ/νία δήλωσης</th></tr></thead><tbody>%s</tbody></table>'
            '%s</section></html>') % (
        e(a['title']), e(a['title']), e(school.get('name')), e(a['title']), e(when), (' · ' + e(a['place'])) if a.get('place') else '',
        len(a['rows']), a['yes'], a['no'], (' · χωρίς δήλωση: <b>%d</b>' % len(a['missing'])) if a['missing'] else '',
        body or '<tr><td colspan="6">Καμία δήλωση.</td></tr>',
        ('<h2>Χωρίς δήλωση (τμήματα %s)</h2><table><thead><tr><th class="n">Α/Α</th><th>Μαθητής/τρια</th><th>Τμήμα</th></tr></thead><tbody>%s</tbody></table>' % (
            e(', '.join(a['sections'])), miss)) if miss else '')
