"""Μαθητές από τις αναφορές του myschool (.xlsx).

Δέχεται οποιαδήποτε αναφορά «Κατάσταση μαθητών» του myschool, και τις αναφορές που φτιάχνει ο χρήστης: οι
στήλες αναγνωρίζονται από την επικεφαλίδα τους. Η συγχώνευση γίνεται με τον Αριθμό μητρώου· όπου δεν
υπάρχει (π.χ. λίστα τηλεφώνων χωρίς Α.Μ.), με επώνυμο, όνομα και πατρώνυμο. Ο χρήστης διαλέγει ποιες
στήλες θα κρατηθούν (ελαχιστοποίηση δεδομένων).
Τα στοιχεία μένουν μόνο στον υπολογιστή του σχολείου. Χωρίς εξωτερικές βιβλιοθήκες: το .xlsx διαβάζεται ως zip.
"""
import io
import re
import time
import zipfile
import xml.etree.ElementTree as ET

import core, store

FILE = 'mathites.json'
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RNS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
PNS = '{http://schemas.openxmlformats.org/package/2006/relationships}'


def path():
    return core.data_dir() / FILE


def load():
    return store.read(path(), {'students': [], 'imported': '', 'year': ''})


def count():
    return len(load()['students'])


def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _sheets(raw):
    """→ [(όνομα φύλλου, [[τιμές γραμμής]])] με τιμές ως κείμενο."""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError('Το αρχείο δεν είναι Excel (.xlsx). Από το myschool κατεβάστε την κατάσταση σε μορφή Excel.')
    names = set(z.namelist())
    shared = []
    if 'xl/sharedStrings.xml' in names:
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(NS + 'si'):
            shared.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    rels = {r.get('Id'): r.get('Target') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels')).findall(PNS + 'Relationship')}
    out = []
    for sh in ET.fromstring(z.read('xl/workbook.xml')).iter(NS + 'sheet'):
        target = rels.get(sh.get(RNS + 'id'), '')
        target = target.lstrip('/')
        p = target if target.startswith('xl/') else 'xl/' + target
        if p not in names:
            continue
        rows = []
        for row in ET.fromstring(z.read(p)).iter(NS + 'row'):
            vals = {}
            for c in row.findall(NS + 'c'):
                t, v = c.get('t'), c.find(NS + 'v')
                if t == 's' and v is not None:
                    val = shared[int(v.text)] if (v.text or '').isdigit() and int(v.text) < len(shared) else ''
                elif t == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter(NS + 't'))
                else:
                    val = v.text if v is not None and v.text else ''
                    if re.fullmatch(r'-?\d+\.0', val):
                        val = val[:-2]
                vals[_col(c.get('r') or 'A1')] = ' '.join(str(val).split())
            rows.append([vals.get(i, '') for i in range(max(vals) + 1)] if vals else [])
        out.append((sh.get('name') or '', rows))
    return out


# ---------------------------------------------------------------- πεδία
GROUPS = [
    ('Βασικά', [('am', 'Αριθμός μητρώου'), ('surname', 'Επώνυμο'), ('name', 'Όνομα'), ('father', 'Όνομα πατέρα'),
                ('mother', 'Όνομα μητέρας'), ('grade', 'Τάξη'), ('section', 'Τμήμα'), ('birth', 'Ημ/νία γέννησης'),
                ('birth_year', 'Έτος γέννησης'), ('gender', 'Φύλο')]),
    ('Στη γενική πτώση', [('surname_gen', 'Επώνυμο (γενική)'), ('name_gen', 'Όνομα (γενική)'), ('father_gen', 'Όνομα πατέρα (γενική)')]),
    ('Γονείς', [('father_surname', 'Επώνυμο πατέρα'), ('mother_surname', 'Επώνυμο μητέρας')]),
    ('Διεύθυνση', [('street', 'Οδός - αριθμός'), ('area', 'Περιοχή'), ('tk', 'Τ.Κ.')]),
    ('Επικοινωνία μαθητή', [('phone1', 'Τηλέφωνο 1 μαθητή'), ('phone2', 'Τηλέφωνο 2 μαθητή'), ('mobile', 'Κινητό μαθητή'), ('email', 'Email μαθητή')]),
] + [('%dος κηδεμόνας' % n, [('g%d_surname' % n, 'Επώνυμο %dου κηδεμόνα' % n), ('g%d_name' % n, 'Όνομα %dου κηδεμόνα' % n),
                             ('g%d_mobile' % n, 'Κινητό %dου κηδεμόνα' % n), ('g%d_phone1' % n, 'Τηλέφωνο %dου κηδεμόνα 1' % n),
                             ('g%d_phone2' % n, 'Τηλέφωνο %dου κηδεμόνα 2' % n), ('g%d_fax' % n, 'Φαξ %dου κηδεμόνα' % n),
                             ('g%d_email' % n, 'Email %dου κηδεμόνα' % n)]) for n in (1, 2)]
LABELS = {k: v for _, fs in GROUPS for k, v in fs}
IDENTITY = ('am', 'surname', 'name', 'father', 'section', 'grade')          # κρατιούνται πάντα: χωρίς αυτά δεν βρίσκεται ο μαθητής
# Υπολογιζόμενες στήλες για τις αναφορές
COMPUTED = {'fullname': 'Ονοματεπώνυμο', 'g1_full': '1ος κηδεμόνας', 'g2_full': '2ος κηδεμόνας', 'address': 'Διεύθυνση κατοικίας',
            # τηλέφωνα χωρίς ονόματα γονέων: 1ος κηδεμόνας = πατέρας/κηδεμόνας, 2ος = μητέρα/κηδεμόνας (όπως στο myschool)
            'g1_tel': 'Τηλ. πατέρα/κηδεμόνα (σταθερό - κινητό)', 'g2_tel': 'Τηλ. μητέρας/κηδεμόνα (σταθερό - κινητό)',
            'tel_other1': 'Άλλο τηλ. 1', 'tel_other2': 'Άλλο τηλ. 2', 'tel_other3': 'Άλλο τηλ. 3'}


def _norm(h):
    return ' '.join(core.strip_accents(str(h or '')).lower().replace('\xa0', ' ').split())


def field_of(header):
    """Επικεφαλίδα στήλης του myschool → κλειδί πεδίου, ή None."""
    h = _norm(header).rstrip(':')
    if not h:
        return None
    if 'γενικη' in h:
        return 'father_gen' if 'πατερα' in h else 'surname_gen' if 'επωνυμο' in h else 'name_gen' if 'ονομα' in h else None
    m = re.search(r'([12])ου κηδεμονα', h)
    if m:
        g = 'g' + m.group(1)
        if 'email' in h or 'e-mail' in h:
            return g + '_email'
        if 'κινητο' in h:
            return g + '_mobile'
        if 'φαξ' in h or 'fax' in h:
            return g + '_fax'
        if 'τηλεφωνο' in h:
            return g + ('_phone2' if h.endswith('2') else '_phone1')
        if 'επωνυμο' in h:
            return g + '_surname'
        if 'ονομα' in h:
            return g + '_name'
        return None
    table = [('διευθυνση, οδος', 'street'), ('διευθυνση, τ.κ', 'tk'), ('διευθυνση, περιοχη', 'area'), ('αριθμος μητρωου', 'am'), ('α.μ.', 'am'), ('επωνυμο μαθητη', 'surname'), ('ονομα μαθητη', 'name'),
             ('ονομα πατερα', 'father'), ('πατρωνυμο', 'father'), ('επωνυμο πατερα', 'father_surname'), ('ονομα μητερας', 'mother'),
             ('επωνυμο μητερας', 'mother_surname'), ('ημ/νια γεννησης', 'birth'), ('ημερομηνια γεννησης', 'birth'),
             ('ετος γεννησης', 'birth_year'), ('ταξη', 'grade'), ('τμημα', 'section'), ('φυλο', 'gender'),
             ('οδος', 'street'), ('περιοχη', 'area'), ('τ.κ', 'tk'), ('ταχυδρομικος κωδικας', 'tk'),
             ('κινητο τηλεφωνο μαθητη', 'mobile'), ('κινητο μαθητη', 'mobile'), ('τηλεφωνο 1 μαθητη', 'phone1'),
             ('τηλεφωνο 2 μαθητη', 'phone2'), ('email μαθητη', 'email'), ('e-mail μαθητη', 'email')]
    for key, f in table:
        if h.startswith(key) or (len(key) > 6 and key in h):
            return f
    if h in ('επωνυμο',):
        return 'surname'
    if h in ('ονομα',):
        return 'name'
    return None


def _clean_section(v):
    v = re.sub(r'\bΤΑΞΗ\b', '', str(v or ''), flags=re.I).replace('_', ' ')
    return ' '.join(v.split()).upper()[:20]


def _grade_of(sec):
    s = core.strip_accents(str(sec or '')).upper()
    return 'ΣΤ' if s.startswith('ΣΤ') else s[:1]


def _cell(v, key):
    v = ' '.join(str(v or '').split())[:120]
    if key == 'gender':
        u = core.strip_accents(v).upper()
        return 'Α' if u.startswith('Α') or u.startswith('M') else 'Κ' if u.startswith('Κ') or u.startswith('Θ') or u.startswith('F') else v[:10]
    if key == 'birth' and re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:[ T].*)?', v):
        return '%s/%s/%s' % (v[8:10], v[5:7], v[:4])
    if key == 'birth' and re.fullmatch(r'\d{5}(?:\.0)?', v):                 # ημερομηνία ως αριθμός του Excel
        import datetime as dt
        d = dt.date(1899, 12, 30) + dt.timedelta(days=int(float(v)))
        return d.strftime('%d/%m/%Y')
    return v


def parse(raw):
    """→ {year, rows: [{πεδίο: τιμή, 'extra': {επικεφαλίδα: τιμή}}], columns: [κλειδιά], extras: [επικεφαλίδες]}"""
    year, cols, extras, per_sheet = '', [], [], []
    for _, rows in _sheets(raw):
        out = []
        per_sheet.append(out)
        sec = grade = ''
        head = None
        for r in rows:
            cells = [c.strip() for c in r]
            if not any(cells):
                continue
            ne = [c for c in cells if c]
            if 'Σχολικό έτος' in ne and not year:
                i = ne.index('Σχολικό έτος')
                year = next((c for c in ne[i + 1:] if re.fullmatch(r'\d{4}-\d{4}', c)), '')
            first = ne[0]
            if head is None or first.endswith(':'):
                if first.startswith('Τμήμα') and first.endswith(':'):
                    sec = _clean_section(ne[1] if len(ne) > 1 else ''); head = None; continue
                if first.startswith('Τάξη Εγγραφής') and first.endswith(':'):
                    grade = (ne[1] if len(ne) > 1 else '')[:6]; continue
            mapped = {i: field_of(c) for i, c in enumerate(cells) if c}
            known = {f for f in mapped.values() if f}
            if len(known) >= 2 and (known & {'surname', 'name', 'am'}) and not any(re.fullmatch(r'\d+', c) for c in cells if c):
                head = {}
                for i, c in enumerate(cells):
                    if not c or _norm(c) in ('α/α', 'α/α.'):
                        continue
                    f = mapped.get(i)
                    head[i] = f or ('x:' + c[:60])
                    if f and f not in cols:
                        cols.append(f)
                    if not f and c[:60] not in extras:
                        extras.append(c[:60])
                continue
            if not head:
                continue
            rec = {'extra': {}}
            for i, f in head.items():
                v = cells[i] if i < len(cells) else ''
                if not v:
                    continue
                if f.startswith('x:'):
                    rec['extra'][f[2:]] = ' '.join(v.split())[:120]
                else:
                    rec[f] = _cell(v, f)
            if not (rec.get('surname') or rec.get('name') or rec.get('am')) or ':' in rec.get('surname', ''):
                continue
            rec['section'] = _clean_section(rec.get('section') or sec or grade)
            rec['grade'] = (rec.get('grade') or grade or _grade_of(rec['section']))[:6]
            out.append(rec)
    # Πλατιές αναφορές: το myschool σπάει τις στήλες σε δύο διαδοχικά φύλλα (το ένα χωρίς Α.Μ. και επώνυμο).
    # Ενώνονται γραμμή-γραμμή μόνο αν έχουν ίδιο πλήθος γραμμών και ίδιο τμήμα σε κάθε γραμμή.
    ident = lambda rs: any(r.get('am') or r.get('surname') for r in rs)
    out, i = [], 0
    while i < len(per_sheet):
        a = per_sheet[i]
        b = per_sheet[i + 1] if i + 1 < len(per_sheet) else None
        if b and a and len(a) == len(b) and ident(a) != ident(b) and all(x['section'] == y['section'] for x, y in zip(a, b)):
            main, other = (a, b) if ident(a) else (b, a)
            for x, y in zip(main, other):
                for k, v in y.items():
                    if k == 'extra':
                        x['extra'].update({e: ev for e, ev in v.items() if e not in x['extra']})
                    elif v and not x.get(k):
                        x[k] = v
            out += main; i += 2; continue
        out += a; i += 1
    if not out:
        raise ValueError('Δεν βρέθηκε πίνακας μαθητών στο αρχείο. Χρειάζεται αναφορά του myschool σε Excel με στήλες '
                         'όπως «Επώνυμο μαθητή» και «Όνομα μαθητή».')
    for k in ('section', 'grade'):
        if k not in cols and any(r.get(k) for r in out):
            cols.append(k)
    return {'year': year, 'rows': out, 'columns': cols, 'extras': extras}


def _nkey(r):
    k = lambda v: re.sub(r'[^Α-ΩA-Z0-9]', '', core.strip_accents(str(v or '')).upper())
    return (k(r.get('surname')), k(r.get('name')), k(r.get('father'))[:3])


def _same(a, b):
    k = lambda v: re.sub(r'[^Α-ΩA-Z0-9]', '', core.strip_accents(str(v or '')).upper())
    return k(a) == k(b)


def _match(cur, r):
    """Ο μαθητής του αρχείου στην αποθήκη: με Α.Μ., αλλιώς με επώνυμο, όνομα (και πατρώνυμο αν υπάρχει)."""
    if r.get('am'):
        m = next((x for x in cur if x.get('am') == r['am']), None)
        if m:
            return m, 'am'
    nk = _nkey(r)
    cands = [x for x in cur if _nkey(x)[:2] == nk[:2] and (not nk[2] or not _nkey(x)[2] or _nkey(x)[2] == nk[2])
             and not (r.get('am') and x.get('am'))]
    if len(cands) == 1:
        return cands[0], 'name'
    return None, 'ambiguous' if len(cands) > 1 else ''


def preview(raw):
    p = parse(raw)
    cur = load()['students']
    stats = {'am': 0, 'name': 0, 'new': 0, 'skip': 0}
    for r in p['rows']:
        m, how = _match(cur, r)
        if m:
            stats[how] += 1
        elif how == 'ambiguous' or (not r.get('am') and (cur or 'am' in p['columns'])):
            stats['skip'] += 1
        else:
            stats['new'] += 1
    secs = sorted({r['section'] for r in p['rows'] if r.get('section')})
    return {'rows': len(p['rows']), 'year': p['year'], 'sections': secs, 'has_am': 'am' in p['columns'],
            'columns': [{'key': k, 'label': LABELS.get(k, k), 'count': sum(1 for r in p['rows'] if r.get(k)),
                         'identity': k in IDENTITY} for k in p['columns']],
            'extras': [{'key': 'x:' + e, 'label': e, 'count': sum(1 for r in p['rows'] if r['extra'].get(e))} for e in p['extras']],
            'match': stats}


def import_xlsx(raw, fields=None, remove_missing=False):
    """Συγχώνευση στους αποθηκευμένους μαθητές. fields: τα πεδία που θα κρατηθούν (τα βασικά κρατιούνται πάντα).
    Χωρίς Α.Μ. στο αρχείο, ενημερώνονται μόνο όσοι υπάρχουν ήδη (ή, αν δεν υπάρχει κανείς, προστίθενται).
    remove_missing: όσοι δεν υπάρχουν στο αρχείο αφαιρούνται από τα τμήματα του αρχείου (μόνο με Α.Μ.)."""
    p = parse(raw)
    keep = set(IDENTITY) | {f for f in (fields if fields is not None else p['columns'] + ['x:' + e for e in p['extras']])}
    has_am = 'am' in p['columns']
    rep = {'new': 0, 'updated': 0, 'skipped': [], 'removed': 0}

    def fn(d):
        cur = d['students']
        empty = not cur
        seen = set()
        for r in p['rows']:
            m, how = _match(cur, r)
            if not m and (r.get('am') or (empty and not has_am)) and how != 'ambiguous' and (r.get('surname') or r.get('name')):
                m = {'id': core.uid()}; cur.append(m); rep['new'] += 1; how = 'new'
            elif m:
                rep['updated'] += 1
            else:
                rep['skipped'].append(' '.join(x for x in (r.get('surname') or r.get('surname_gen'), r.get('name') or r.get('name_gen')) if x) or r.get('am', '')); continue
            seen.add(m['id'])
            for k, v in r.items():
                if k == 'extra':
                    for e, ev in v.items():
                        if 'x:' + e in keep:
                            m.setdefault('extra', {})[e] = ev
                elif k in keep and (v or k not in m):
                    if k in ('surname', 'name', 'father') and m.get(k) and (how == 'name' or _same(m[k], v)):
                        continue                                    # π.χ. λίστα με κεφαλαία: κρατιέται η γραφή που υπάρχει
                    if k in ('section', 'grade') and m.get(k) and how == 'name':
                        continue
                    m[k] = v
            for k in IDENTITY:
                m.setdefault(k, '')
        if remove_missing and has_am:
            secs = {r['section'] for r in p['rows']}
            before = len(cur)
            d['students'] = [x for x in cur if x['id'] in seen or x.get('section') not in secs]
            rep['removed'] = before - len(d['students'])
        d['imported'] = time.strftime('%Y-%m-%d %H:%M')
        if p['year']:
            d['year'] = p['year']
    store.update(path(), fn, {'students': [], 'imported': '', 'year': ''})
    return {**state(), 'report': rep}


def drop_field(key):
    """Αφαιρεί ένα πεδίο από όλους τους μαθητές (π.χ. στοιχεία που δεν χρειάζονται πια)."""
    if key in IDENTITY:
        raise ValueError('Τα βασικά στοιχεία δεν αφαιρούνται.')

    def fn(d):
        for x in d['students']:
            if key.startswith('x:'):
                (x.get('extra') or {}).pop(key[2:], None)
            else:
                x.pop(key, None)
    store.update(path(), fn, {'students': [], 'imported': '', 'year': ''})
    return state()


def delete(ids):
    """Σβήνει τους μαθητές με αυτά τα id· επιστρέφει πόσοι σβήστηκαν."""
    ids = set(ids or [])
    if not ids:
        raise ValueError('Δεν επιλέχθηκε μαθητής.')

    def fn(d):
        n = len(d['students'])
        d['students'] = [x for x in d['students'] if x.get('id') not in ids]
        return n - len(d['students'])
    return store.update(path(), fn, {'students': [], 'imported': '', 'year': ''})[1]


def clear(section=''):
    def fn(d):
        d['students'] = [x for x in d['students'] if section and x['section'] != section]
    store.update(path(), fn, {'students': [], 'imported': '', 'year': ''})


ORDER = ['Α', 'Β', 'Γ', 'Δ', 'Ε', 'ΣΤ']


def sec_key(s):
    g = _grade_of(s)
    return (ORDER.index(g) if g in ORDER else 9, s)


def fields_in_use(studs):
    have = set()
    extra = []
    for x in studs:
        have |= {k for k, v in x.items() if v and k in LABELS}
        for e in x.get('extra') or {}:
            if e not in extra:
                extra.append(e)
    groups = [{'group': g, 'fields': [{'key': k, 'label': l} for k, l in fs if k in have]} for g, fs in GROUPS]
    if extra:
        groups.append({'group': 'Άλλες στήλες', 'fields': [{'key': 'x:' + e, 'label': e} for e in extra]})
    return [g for g in groups if g['fields']]


def state():
    d = load()
    studs = d['students']
    secs = sorted({x['section'] for x in studs if x.get('section')}, key=sec_key)
    return {'students': sorted(studs, key=lambda x: (sec_key(x.get('section', '')), core.strip_accents(x.get('surname', '')), x.get('name', ''))),
            'sections': secs, 'imported': d.get('imported', ''), 'year': d.get('year', ''), 'fields': fields_in_use(studs),
            'computed': COMPUTED}
