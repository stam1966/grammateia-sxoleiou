"""Στοιχεία εκπαιδευτικών από τις αναφορές του myschool (.xlsx).

Δέχεται τις αναφορές προσωπικού του myschool, όπως η «Γενικά στοιχεία εργαζόμενων» (rptList) ή η
«Εργαζόμενοι στον φορέα μου». Οι στήλες αναγνωρίζονται από την επικεφαλίδα τους, οπότε μπορούν να
έρθουν από περισσότερες αναφορές, η μία μετά την άλλη.

Ταίριασμα με τους εκπαιδευτικούς της εφαρμογής: πρώτα ΑΦΜ, μετά Αριθμός μητρώου, μετά ονοματεπώνυμο.
Τα στοιχεία του myschool μπαίνουν στο πεδίο «ms» του εκπαιδευτικού και μένουν μόνο στον υπολογιστή.
"""
import re
import time

import core, store, students

# κλειδί → (ετικέτα, ομάδα)
FIELDS = {
    'am': ('Αριθμός μητρώου', 'Υπηρεσία'),
    'afm': ('Α.Φ.Μ.', 'Υπηρεσία'),
    'surname': ('Επώνυμο', 'Στοιχεία'),
    'name': ('Όνομα', 'Στοιχεία'),
    'father': ('Όνομα πατέρα', 'Στοιχεία'),
    'mother': ('Όνομα μητέρας', 'Στοιχεία'),
    'klados': ('Ειδικότητα (κωδικός)', 'Υπηρεσία'),
    'klados_name': ('Ειδικότητα', 'Υπηρεσία'),
    'relation': ('Σχέση εργασίας', 'Υπηρεσία'),
    'placement': ('Σχέση τοποθέτησης', 'Υπηρεσία'),
    'years': ('Έτη υπηρεσίας', 'Υπηρεσία'),
    'hours': ('Υποχρεωτικό ωράριο', 'Υπηρεσία'),
    'hours_a': ("Ώρες Α' ανάθεσης", 'Υπηρεσία'),
    'hours_b': ("Ώρες Β' ανάθεσης", 'Υπηρεσία'),
    'phone': ('Σταθερό τηλέφωνο', 'Επικοινωνία'),
    'mobile': ('Κινητό τηλέφωνο', 'Επικοινωνία'),
    'email': ('Email', 'Επικοινωνία'),
    'email2': ('Δεύτερο email', 'Επικοινωνία'),
    'eclass': ('Σύνδεσμος ηλεκτρονικής τάξης', 'Επικοινωνία'),
}
GROUPS = ['Στοιχεία', 'Υπηρεσία', 'Επικοινωνία']


def _norm(h):
    return ' '.join(core.strip_accents(str(h or '')).lower().replace('\xa0', ' ').replace('.', ' ').split())


def field_of(header):
    h = _norm(header).rstrip(':')
    if not h:
        return None
    rules = [
        (r'^(αριθμος μητρωου|α μ)$', 'am'),
        (r'^α φ μ$|^αφμ$', 'afm'),
        (r'^επωνυμο$', 'surname'),
        (r'^ονομα$', 'name'),
        (r'^(ονομα )?πατερα$|^πατρωνυμο$', 'father'),
        (r'^(ονομα )?μητερας$|^μητρωνυμο$', 'mother'),
        (r'ειδικοτητα.*κωδικ|^κυρια ειδικ|^κλαδος$', 'klados'),
        (r'^ειδικοτητα( εργαζομενου)?$', 'klados_name'),
        (r'^σχεση εργασιας$', 'relation'),
        (r'^σχεση τοποθετησης$', 'placement'),
        (r'^ετη', 'years'),
        (r'υποχρεωτικο( διδακτικο)? ωραριο|^υποχρ ωραριο$', 'hours'),
        (r"^ωρες α' αναθεσης$|^ωρες α αναθεσης$", 'hours_a'),
        (r"^ωρες β' αναθεσης$|^ωρες β αναθεσης$", 'hours_b'),
        (r'^σταθερο τηλεφωνο$|^τηλεφωνο$', 'phone'),
        (r'^κινητο( τηλεφωνο)?$', 'mobile'),
        (r'^(πρωτο )?e-?mail$', 'email'),
        (r'^δευτερο e-?mail$', 'email2'),
        (r'ηλεκτρονικης ταξης', 'eclass'),
    ]
    for rx, key in rules:
        if re.search(rx, h):
            return key
    return None


def parse(raw):
    """→ λίστα γραμμών {κλειδί: τιμή}. Κάθε φύλλο έχει τη δική του επικεφαλίδα (το myschool την επαναλαμβάνει)."""
    out = []
    for _name, rows in students._sheets(raw):
        head = None
        for r in rows:
            keys = {i: field_of(v) for i, v in enumerate(r)}
            found = {k for k in keys.values() if k}
            if {'surname', 'name'} <= found and len(found) >= 3:
                head = {i: k for i, k in keys.items() if k}
                continue
            if not head:
                continue
            rec = {}
            for i, k in head.items():
                v = r[i] if i < len(r) else ''
                if v and k not in rec:
                    rec[k] = str(v).strip()
            if rec.get('surname') and rec.get('name'):
                out.append(rec)
    if not out:
        raise ValueError('Δεν βρέθηκε πίνακας εκπαιδευτικών. Χρειάζεται αναφορά προσωπικού του myschool σε Excel, '
                         'με στήλες «Επώνυμο» και «Όνομα» (π.χ. «Γενικά στοιχεία εργαζόμενων»).')
    for rec in out:
        if rec.get('afm'):
            rec['afm'] = re.sub(r'\D', '', rec['afm']).zfill(9)[-9:]
        if rec.get('am'):
            rec['am'] = re.sub(r'\s', '', rec['am'])
        for k in ('hours', 'hours_a', 'hours_b', 'years'):
            if rec.get(k) and re.fullmatch(r'\d+(\.0+)?', rec[k]):
                rec[k] = str(int(float(rec[k])))
    return out


def _fullname(rec):
    """ΕΠΩΝΥΜΟ ΟΝΟΜΑ → «Επώνυμο Όνομα» όπως γράφονται στην εφαρμογή."""
    def cap(w):
        return '-'.join(p[:1].upper() + p[1:].lower() for p in w.split('-'))
    s = ' '.join(cap(w) for w in f"{rec.get('surname', '')} {rec.get('name', '')}".split())
    return re.sub(r'σ\b', 'ς', s)


def _key(name):
    return ' '.join(core.fold(name).replace('-', ' ').split())


def _match(teachers, rec):
    if rec.get('afm'):
        t = next((t for t in teachers if (t.get('ms') or {}).get('afm') == rec['afm']), None)
        if t:
            return t, 'afm'
    if rec.get('am'):
        t = next((t for t in teachers if t.get('am') and t['am'] == rec['am']), None)
        if t:
            return t, 'am'
    k = _key(f"{rec.get('surname', '')} {rec.get('name', '')}")
    t = next((t for t in teachers if _key(t.get('name')) == k), None)
    if t:
        return t, 'name'
    # το όνομα στην εφαρμογή μπορεί να είναι συντομευμένο (π.χ. «Γαλάνη Εύη»): επώνυμο + πρώτα γράμματα
    sur = _key(rec.get('surname', ''))
    cands = [t for t in teachers if _key(t.get('name')).split(' ')[:1] == [sur]]
    if len(cands) == 1:
        first = _key(rec.get('name', ''))[:2]
        rest = _key(cands[0]['name']).split(' ')[1:]
        if rest and rest[0][:2] == first:
            return cands[0], 'name'
    return None, ''


def _relation(rec):
    r = _norm(rec.get('relation'))
    if 'ωρομισθ' in r:
        return 'ωρομίσθιος'
    if 'αναπληρωτ' in r:
        return 'αναπληρωτής'
    if 'μονιμ' in r:
        return 'μόνιμος'
    return ''


def preview(raw):
    recs = parse(raw)
    T = core.teachers()
    rows, cols = [], set()
    seen = set()
    for rec in recs:
        t, how = _match(T, rec)
        cols.update(rec)
        if _fullname(rec) in seen:
            continue
        seen.add(_fullname(rec))
        rows.append({'name': _fullname(rec), 'klados': rec.get('klados', ''), 'match': t['name'] if t else '', 'how': how})
    return {'rows': rows, 'total': len(rows), 'matched': sum(1 for r in rows if r['match']),
            'new': sum(1 for r in rows if not r['match']),
            'columns': [{'key': k, 'label': FIELDS[k][0]} for k in FIELDS if k in cols]}


def apply(raw, add=None, keep_afm=True):
    """add: ονόματα (όπως στην προεπισκόπηση) που προστίθενται ως νέοι· οι υπόλοιποι νέοι παραλείπονται."""
    add = set(add or [])
    recs = parse(raw)
    today = time.strftime('%Y-%m-%d')
    rep = {'updated': set(), 'added': 0, 'skipped': []}

    new_ids = set()

    def fn(d):
        lst = d.setdefault('teachers', [])
        for rec in recs:
            t, _how = _match(lst, rec)
            ms = {k: v for k, v in rec.items() if k in FIELDS and k not in ('surname', 'name')}
            if not keep_afm:
                ms.pop('afm', None)
            ms['updated'] = today
            rel = _relation(rec)
            if t is None:
                if _fullname(rec) not in add:
                    if _fullname(rec) not in rep['skipped']:
                        rep['skipped'].append(_fullname(rec))
                    continue
                base = {'name': _fullname(rec), 'klados': rec.get('klados', ''), 'am': rec.get('am', ''),
                        'relation': rel or 'μόνιμος', 'active': True}
                t = core._clean_teacher(base)
                t.update(id=core.uid(), source='myschool')
                lst.append(t); rep['added'] += 1; new_ids.add(t['id'])
            else:
                rep['updated'].add(t['id'])
                if rel and t.get('relation') != rel and not (rel == 'αναπληρωτής' and t.get('relation') == 'ωρομίσθιος'):
                    t['relation'] = rel
                    if rel == 'μόνιμος':
                        t['program'] = ''
                if rec.get('klados') and not t.get('klados'):
                    t['klados'] = rec['klados'].upper().replace(' ', '')[:20]
                if rec.get('am') and t.get('relation') == 'μόνιμος' and not t.get('am'):
                    t['am'] = rec['am'][:20]
            old = t.get('ms') or {}
            t['ms'] = {**old, **ms}
    store.update(core.data_dir() / core.TEACHERS_FILE, fn, {'teachers': []})
    rep['updated'] = len(rep['updated'] - new_ids)
    return rep


def card_fields(t):
    """Τα στοιχεία myschool ενός εκπαιδευτικού σε ομάδες, για την καρτέλα."""
    ms = t.get('ms') or {}
    out = []
    for g in GROUPS:
        fs = [{'key': k, 'label': lab, 'value': ms[k]} for k, (lab, gg) in FIELDS.items() if gg == g and ms.get(k)]
        if fs:
            out.append({'group': g, 'fields': fs})
    return out


# ---------------------------------------------------------------- εκτυπώσεις
# στήλες που μπορεί να έχει μια εκτύπωση εκπαιδευτικών (Α/Α και ονοματεπώνυμο υπάρχουν πάντα)
PRINT_COLS = [('father', 'Πατρώνυμο'), ('mother', 'Μητρώνυμο'), ('klados', 'Κλάδος'), ('klados_name', 'Ειδικότητα'),
              ('relation', 'Σχέση εργασίας'), ('placement', 'Τοποθέτηση'), ('program', 'Πρόγραμμα'), ('am', 'Α.Μ.'),
              ('afm', 'Α.Φ.Μ.'), ('hours', 'Ωράριο'), ('hours_a', "Ώρες Α' ανάθεσης"), ('years', 'Έτη υπηρεσίας'),
              ('start', 'Ανάληψη υπηρεσίας'), ('phone', 'Τηλέφωνο'), ('mobile', 'Κινητό'), ('email', 'Email')]
LIST_COLS = ['father', 'klados', 'relation', 'placement', 'am', 'hours']
RELS = {'all': None, 'monimoi': ['μόνιμος'], 'anapl': ['αναπληρωτής', 'ωρομίσθιος']}


def _val(t, k, progs):
    ms = t.get('ms') or {}
    if k == 'klados':
        return t.get('klados') or ms.get('klados', '')
    if k == 'relation':
        return t.get('relation', '')
    if k == 'am':
        return t.get('am') or ms.get('am', '')
    if k == 'program':
        return progs.get(t.get('program'), '')
    if k == 'start':
        return '/'.join(reversed(t['start'].split('-'))) if t.get('start') else ''
    if k in ('father', 'mother'):
        return ms.get(k, '').title()
    return ms.get(k, '')


def print_html(kind='list', title='', cols=None, blank=None, rel='all', year=None, landscape=False):
    """kind 'list': κατάσταση προσωπικού· 'custom': στήλες και κενές στήλες της επιλογής σας.
    Μόνο όσοι είναι ενεργοί στο σχολικό έτος (προεπιλογή: το τρέχον)."""
    import datetime as dt
    import anafores, compose
    e = anafores._e
    school = core.school()
    today = dt.date.today()
    year = year if year and re.fullmatch(r'\d{4}-\d{4}', str(year)) else core.school_year_of(core.today())
    T = [t for t in core.teachers(year) if t.get('active') is not False]
    if RELS.get(rel):
        T = [t for t in T if t.get('relation') in RELS[rel]]
    rank = {'μόνιμος': 0, 'αναπληρωτής': 1, 'ωρομίσθιος': 2}
    T.sort(key=lambda t: (rank.get(t.get('relation'), 3), core.fold(t.get('name'))))
    known = dict(PRINT_COLS)
    if kind == 'list':
        cols, blank, title = LIST_COLS, [], title.strip() or 'Κατάσταση προσωπικού'
    else:
        cols = [c for c in (cols or []) if c in known]
        blank = [' '.join(str(b).split())[:40] for b in (blank or []) if str(b).strip()][:4]
        title = title.strip() or 'Κατάσταση εκπαιδευτικών'
    progs = {p['id']: p['name'] for p in compose.programs()}
    head = '<th class="n">Α/Α</th><th>Ονοματεπώνυμο</th>' + ''.join('<th>%s</th>' % e(known[c]) for c in cols) + \
           ''.join('<th class="bl">%s</th>' % e(b) for b in blank)
    tall = ' class="tall"' if blank else ''
    body = ''.join('<tr%s><td class="n">%d</td><td>%s</td>%s%s</tr>' % (
        tall, i, e(t['name']), ''.join('<td>%s</td>' % e(_val(t, c, progs)) for c in cols), '<td></td>' * len(blank))
        for i, t in enumerate(T, 1))
    ncol = 2 + len(cols) + len(blank)
    page = ('<section class="page">%s<div class="sch">%s</div><h1>%s</h1><div class="sub">Σχολικό έτος %s</div>'
            '<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table><div class="ft">%d εκπαιδευτικοί · %s</div>%s</section>') % (
        anafores.header_html(school), e(school.get('name')), e(title), e(year), head,
        body or '<tr><td colspan="%d">Κανένας εκπαιδευτικός.</td></tr>' % ncol, len(T), today.strftime('%d/%m/%Y'),
        anafores.sign_html(school, today))
    land = landscape or ncol > 8
    css = ('@page{size:A4 %s;margin:12mm}body{margin:0;font:11.5px/1.35 Arial,Helvetica,sans-serif;color:#000;background:#e9ecea}'
           '.page{background:#fff;margin:10px auto;padding:10mm;box-sizing:border-box;width:%s}' % (('landscape', '273mm') if land else ('portrait', '186mm')) +
           '.sch{font-size:11px;color:#333}h1{font-size:15px;margin:6px 0 2px}.sub{margin-bottom:8px}'
           'table{border-collapse:collapse;width:100%}th,td{border:1px solid #000;padding:4px 6px;text-align:left;vertical-align:top}'
           'th{background:#eee;font-size:10.5px}td.n,th.n{width:28px;text-align:center}th.bl{min-width:30mm}tr{break-inside:avoid}tr.tall td{height:9mm;vertical-align:middle}'
           '.ft{margin-top:6px;font-size:10px;color:#444}'
           '.bar{position:sticky;top:0;background:#1F4A4D;color:#fff;padding:8px 14px;font:14px Arial;display:flex;gap:12px;align-items:center}'
           '.bar button{font:inherit;padding:4px 12px;cursor:pointer}.bar label{display:flex;gap:5px;align-items:center;cursor:pointer}.bar .grow{flex:1}'
           '.hd{width:100mm;text-align:center;font-size:10.5px;line-height:1.3;margin-bottom:10px}.hd img{width:15mm;height:auto;display:block;margin:0 auto 3px}'
           '.hd .hs{font-weight:bold;margin-top:1px}.sg{width:70mm;margin:14px 0 0 auto;text-align:center;font-size:12px;line-height:1.5;break-inside:avoid}'
           '.sg .sp{height:16mm}body:not(.h) .hd,body:not(.s) .sg,body.h .sch{display:none}'
           '@media print{body{background:#fff}.bar{display:none}.page{margin:0;width:auto;padding:0}}')
    js = ('<script>(function(){var b=document.body;["h","s"].forEach(function(n){var c=document.getElementById("o-"+n);'
          'c.onchange=function(){b.classList.toggle(n,c.checked)}})})()</script>')
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>%s</title><style>%s</style><body><div class="bar"><b>%s</b>'
            '<label><input type="checkbox" id="o-h"> Κεφαλίδα (εθνόσημο, Υπουργείο, σχολείο)</label><label><input type="checkbox" id="o-s"> Υπογραφή Διευθυντή</label>'
            '<span class="grow"></span><button onclick="print()">Εκτύπωση</button></div>%s%s</body></html>') % (e(title), css, e(title), page, js)


def save_print(req):
    """Αποθηκευμένες εκτυπώσεις (όνομα, στήλες, κενές στήλες, ποιοι, προσανατολισμός)."""
    name = ' '.join(str(req.get('name') or '').split())[:60]
    lst = [x for x in prints() if x.get('name') != name]
    if not req.get('delete'):
        if not name:
            raise ValueError('Δώστε όνομα στην εκτύπωση.')
        known = dict(PRINT_COLS)
        lst.append({'name': name, 'title': str(req.get('title') or '')[:120], 'cols': [c for c in req.get('cols', []) if c in known],
                    'blank': [str(b)[:40] for b in req.get('blank', []) if str(b).strip()][:4],
                    'rel': req.get('rel') if req.get('rel') in RELS else 'all', 'landscape': bool(req.get('landscape'))})
    store.write(core.data_dir() / PRINTS_FILE, {'prints': lst[:30]})
    return lst


PRINTS_FILE = 'ektyposeis_ekp.json'


def prints():
    return (store.read(core.data_dir() / PRINTS_FILE, None) or {}).get('prints') or []
