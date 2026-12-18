"""Αναφορές μαθητών: ο χρήστης διαλέγει στήλες (με τη σειρά που θέλει), αλλάζει επικεφαλίδες, βάζει κενές
στήλες (π.χ. «Συμμετοχή» σε εκδρομή) και τις αποθηκεύει. Εκτύπωση/PDF ή Excel (.xlsx χωρίς βιβλιοθήκες).

<δεδομένα>/anafores_mathiton.json  {reports: [{id, name, title, cols: [{key, label}], sections, per_section, numbered}]}
Οι αναφορές δεν περιέχουν στοιχεία μαθητών· μόνο ποιες στήλες θα τυπωθούν.
"""
import datetime as dt
import html
import io
import re
import zipfile

import core, store, students

FILE = 'anafores_mathiton.json'


def _c(key, label=None):
    return {'key': key, 'label': label if label is not None else (students.LABELS.get(key) or students.COMPUTED.get(key, key))}


PRESETS = [
    {'id': 'p1', 'name': 'Ονομαστική κατάσταση', 'cols': [_c('surname'), _c('name'), _c('father')]},
    {'id': 'p2', 'name': 'Συμμετοχή σε εκδρομή ή δράση', 'title': 'Κατάσταση συμμετοχής',
     'cols': [_c('surname'), _c('name'), _c('', 'Συμμετοχή'), _c('', 'Παρατηρήσεις')]},
    {'id': 'p3', 'name': 'Τηλέφωνα κηδεμόνων', 'cols': [_c('surname'), _c('name'), _c('g1_tel'), _c('g2_tel'),
                                                         _c('tel_other1'), _c('tel_other2')]},
    {'id': 'p4', 'name': 'Email κηδεμόνων', 'cols': [_c('surname'), _c('name'), _c('g1_email'), _c('g2_email')]},
    {'id': 'p5', 'name': 'Διευθύνσεις κατοικίας', 'cols': [_c('surname'), _c('name'), _c('address')]},
    {'id': 'p6', 'name': 'Ημερομηνίες γέννησης', 'cols': [_c('surname'), _c('name'), _c('father'), _c('birth')]},
    {'id': 'p7', 'name': 'Στοιχεία γονέων', 'cols': [_c('surname'), _c('name'), _c('father'), _c('father_surname'),
                                                     _c('mother'), _c('mother_surname')]},
    {'id': 'p8', 'name': 'Συμμετοχή σε αθλητική δραστηριότητα (π.χ. κολύμβηση)', 'title': 'Κατάσταση συμμετοχής στο μάθημα κολύμβησης',
     'cols': [_c('surname', 'Επώνυμο'), _c('name', 'Όνομα'), _c('father', 'Όνομα πατέρα'), _c('mother', 'Όνομα μητέρας'), _c('birth_year', 'Έτος γέννησης'),
              _c('am', 'Αρ. μητρ.'), _c('grade', 'Τάξη'), _c('', 'Α.Δ.Υ.Μ. *'), _c('', 'Υπεύθυνη δήλωση γονέα - κηδεμόνα **')],
     'header': True, 'sign': True, 'per_section': False,
     'note': '* Αναγράφεται ΝΑΙ, πιστοποιώντας την ύπαρξη έγκυρου Α.Δ.Υ.Μ., στο οποίο αναφέρεται ότι ο/η μαθητής/τρια μπορεί να λάβει μέρος '
             'σε όλες τις σχολικές αθλητικές δραστηριότητες.\n** Αναγράφεται ΝΑΙ, πιστοποιώντας την ύπαρξη Υπεύθυνης Δήλωσης του γονέα/κηδεμόνα '
             'για συμμετοχή του/της μαθητή/τριας σε όλες τις σχολικές αθλητικές δραστηριότητες.'},
]
HELP = {   # σύντομη οδηγία για κάθε έτοιμη αναφορά (εμφανίζεται στην κάρτα)
    'p1': 'Όλοι οι μαθητές ανά τμήμα. Για λίγους μαθητές: «Αντίγραφο» → «Επιλογή μαθητών».',
    'p2': 'Κενές στήλες «Συμμετοχή» και «Παρατηρήσεις» για συμπλήρωση με το χέρι. «Αντίγραφο» για να διαλέξετε μαθητές ή να πάρετε όσους δήλωσαν ΝΑΙ στο e-Forms.',
    'p3': 'Τηλέφωνα ανά γονέα, χωρίς ονόματα γονέων. Για ένα τμήμα: «Τμήμα» επάνω, πριν την Εκτύπωση.',
    'p4': 'Τα email των κηδεμόνων, π.χ. για ενημερώσεις.',
    'p5': 'Η διεύθυνση κατοικίας κάθε μαθητή.',
    'p6': 'Ημερομηνία γέννησης και πατρώνυμο.',
    'p7': 'Ονόματα και επώνυμα πατέρα και μητέρας.',
    'p8': 'Με κεφαλίδα, υπογραφή και επεξηγήσεις. «Αντίγραφο» → «Επιλογή μαθητών» για όσους συμμετέχουν· στις σημειώσεις προσθέστε τον συνοδό.',
}
for _p in PRESETS:
    _p['help'] = HELP.get(_p['id'], '')
    _p.update({'preset': True, 'sections': [], 'numbered': True, 'who': 'all', 'pick': [], 'act': {}, 'title': _p.get('title') or _p['name'],
               'per_section': _p.get('per_section', True), 'header': _p.get('header', False), 'sign': _p.get('sign', False), 'note': _p.get('note', '')})


def path():
    return core.data_dir() / FILE


def mine():
    return list((store.read(path(), {}) or {}).get('reports') or [])


def listing():
    return {'presets': PRESETS, 'reports': mine()}


def get(rid):
    r = next((x for x in PRESETS + mine() if x['id'] == rid), None)
    if not r:
        raise ValueError('Η αναφορά δεν βρέθηκε.')
    return r


def clean(req):
    name = ' '.join(str(req.get('name') or '').split())[:80]
    if not name:
        raise ValueError('Δώστε όνομα στην αναφορά.')
    ok = set(students.LABELS) | set(students.COMPUTED) | {''}
    cols = []
    for c in req.get('cols') or []:
        k = str(c.get('key') or '')
        if k in ok or (k.startswith('x:') and len(k) < 70):
            cols.append({'key': k, 'label': ' '.join(str(c.get('label') or '').split())[:60]})
    if not cols:
        raise ValueError('Διαλέξτε τουλάχιστον μία στήλη.')
    if len(cols) > 20:
        raise ValueError('Μέχρι 20 στήλες.')
    return {'name': name, 'title': ' '.join(str(req.get('title') or name).split())[:120], 'cols': cols,
            'sections': [str(s)[:20] for s in req.get('sections') or []][:30], 'per_section': bool(req.get('per_section', True)),
            'numbered': bool(req.get('numbered', True)),
            'header': bool(req.get('header')), 'sign': bool(req.get('sign')),
            # ποιοι μαθητές: όλοι των τμημάτων, όσοι επιλέχθηκαν, ή όσοι δήλωσαν ΝΑΙ σε δράση (Δηλώσεις συμμετοχής)
            'who': req.get('who') if req.get('who') in ('all', 'pick', 'act') else 'all',
            'pick': [str(x)[:40] for x in (req.get('pick') or [])][:3000] if req.get('who') == 'pick' else [],
            'act': {'sy': str((req.get('act') or {}).get('sy') or '')[:9], 'key': str((req.get('act') or {}).get('key') or '')[:60]}
            if req.get('who') == 'act' else {},
            'note': '\n'.join(' '.join(x.split()) for x in str(req.get('note') or '').splitlines())[:1500].strip()}


def save(req):
    rec = clean(req)
    rid = str(req.get('id') or '')
    out = {}

    def fn(d):
        reps = d.setdefault('reports', [])
        cur = next((x for x in reps if x['id'] == rid), None) if rid and not rid.startswith('p') else None
        if cur:
            cur.update(rec); out.update(cur)
        else:
            n = {'id': core.uid(), **rec}; reps.append(n); out.update(n)
    store.update(path(), fn, {})
    return {**listing(), 'saved': out}


def delete(rid):
    def fn(d):
        n = len(d.get('reports') or [])
        d['reports'] = [x for x in d.get('reports') or [] if x['id'] != rid]
        if len(d['reports']) == n:
            raise ValueError('Η αναφορά δεν βρέθηκε.')
    store.update(path(), fn, {})
    return listing()


# ---------------------------------------------------------------- δεδομένα
def _digits(t):
    return re.sub(r'\D', '', str(t or ''))


def phones(s):
    """Τηλέφωνα ανά γονέα (σταθερό - κινητό) και τα υπόλοιπα, χωρίς διπλά."""
    seen, out = set(), {}
    for g in ('g1', 'g2'):
        nums = []
        for k in ('_phone1', '_mobile'):                         # το κοινό σταθερό φαίνεται και στους δύο γονείς
            v = ' '.join(str(s.get(g + k) or '').split())
            if v and v not in nums:
                seen.add(_digits(v)); nums.append(v)
        out[g + '_tel'] = ' - '.join(nums)
    rest = []
    for k in ('g1_phone2', 'g2_phone2', 'phone1', 'phone2', 'mobile'):
        v = ' '.join(str(s.get(k) or '').split())
        if v and _digits(v) not in seen:
            seen.add(_digits(v)); rest.append(v)
    for i in range(3):
        out['tel_other%d' % (i + 1)] = rest[i] if i < len(rest) else ''
    return out


def value(s, key):
    if not key:
        return ''
    if key in ('g1_tel', 'g2_tel', 'tel_other1', 'tel_other2', 'tel_other3'):
        return phones(s)[key]
    if key == 'fullname':
        return ' '.join(x for x in (s.get('surname'), s.get('name')) if x)
    if key in ('g1_full', 'g2_full'):
        g = key[:2]
        return ' '.join(x for x in (s.get(g + '_surname'), s.get(g + '_name')) if x)
    if key == 'address':
        tail = ' '.join(x for x in (s.get('tk'), s.get('area')) if x)
        return ', '.join(x for x in (s.get('street'), tail) if x)
    if key == 'gender':
        return {'Α': 'Αγόρι', 'Κ': 'Κορίτσι'}.get(s.get('gender'), s.get('gender', ''))
    if key == 'birth_year' and not s.get('birth_year'):          # από την ημερομηνία γέννησης, αν δεν ήρθε χωριστά
        m = re.search(r'(19|20)\d\d', str(s.get('birth') or ''))
        return m.group(0) if m else ''
    if key.startswith('x:'):
        return (s.get('extra') or {}).get(key[2:], '')
    return s.get(key, '')


def chosen(rep):
    """Τα id των μαθητών της αναφοράς, ή None για «όλοι»."""
    who = rep.get('who') or 'all'
    if who == 'pick':
        return set(rep.get('pick') or [])
    if who == 'act':
        import symmetoxes
        a = rep.get('act') or {}
        if not a.get('sy') or not a.get('key'):
            return set()
        decl = [x for x in symmetoxes.load(a['sy'])['decl'] if x['act'] == a['key'] and x.get('consent') == 'yes']
        symmetoxes._match_students(decl)
        return {x['sid'] for x in decl if x.get('sid')}
    return None


def groups(rep, only=''):
    st = students.state()
    ids = chosen(rep)
    secs = [x for x in st['sections'] if (not rep['sections'] or x in rep['sections']) and (not only or x == only)]
    rows = [x for x in st['students'] if x.get('section') in secs and (ids is None or x['id'] in ids)]
    if ids is not None:                                   # μόνο τα τμήματα που έχουν επιλεγμένους μαθητές
        secs = [s for s in secs if any(x['section'] == s for x in rows)]
    if rep.get('per_section', True):
        return [(sec, [x for x in rows if x['section'] == sec]) for sec in secs]
    return [('', rows)]


def preview(req):
    rep = clean(req)
    g = groups(rep)
    sec, rows = g[0] if g else ('', [])
    return {'section': sec, 'rows': [[value(s, c['key']) for c in rep['cols']] for s in rows[:6]], 'total': sum(len(r) for _, r in g)}


# ---------------------------------------------------------------- εκτύπωση
def _e(s):
    return html.escape(str(s or ''), quote=True)


_EMBLEM = []


def emblem_uri():
    """Το εθνόσημο της βάσης των αποφάσεων, ως data URI (κενό αν λείπει)."""
    if not _EMBLEM:
        try:
            import base64, compose
            with zipfile.ZipFile(compose.DEFAULT_BASE) as z:
                _EMBLEM.append('data:image/png;base64,' + base64.b64encode(z.read('word/media/image1.png')).decode())
        except Exception:
            _EMBLEM.append('')
    return _EMBLEM[0]


def header_html(school):
    """Κεφαλίδα όπως στις αποφάσεις: εθνόσημο, Ελληνική Δημοκρατία, Υπουργείο, Περιφερειακή Δ/νση, Δ/νση Εκπαίδευσης,
    σχολείο. Χωρίς διεύθυνση, τηλέφωνο, email και πληροφορίες."""
    lines = ['ΕΛΛΗΝΙΚΗ ΔΗΜΟΚΡΑΤΙΑ']
    for k in ('ministry', 'region', 'directorate_head'):
        lines += [x for x in str(school.get(k) or '').splitlines() if x.strip()]
    img = emblem_uri()
    return '<div class="hd">%s%s<div class="hs">%s</div></div>' % (
        '<img src="%s" alt="">' % img if img else '', ''.join('<div>%s</div>' % _e(x) for x in lines), _e(school.get('name')))


def sign_html(school, today):
    import docgen
    name = school.get('director_formal') or school.get('director') or ''
    return '<div class="sg"><div>%s, %s</div><div>%s</div><div class="sp"></div><div>%s</div></div>' % (
        _e(school.get('place') or 'Λαμία'), today.strftime('%d/%m/%Y'), _e(docgen.director_title(school)), _e(name))


def print_html(rid, only=''):
    rep = get(rid)
    school = core.school()
    hd, sg = header_html(school), sign_html(school, dt.date.today())
    land = len(rep['cols']) + rep.get('numbered', True) > 6
    pages = []
    today = dt.date.today()
    for sec, rows in groups(rep, only):
        head = ''.join('<th>%s</th>' % _e(c['label']) for c in rep['cols'])
        body = ''.join('<tr>%s%s</tr>' % ('<td class="n">%d</td>' % i if rep.get('numbered', True) else '',
                                          ''.join('<td>%s</td>' % _e(value(s, c['key'])) for c in rep['cols']))
                       for i, s in enumerate(rows, 1))
        pages.append('<section class="page">%s<div class="sch">%s</div><h1>%s</h1>%s<table><thead><tr>%s%s</tr></thead><tbody>%s</tbody></table>'
                     '<div class="ft">%d %s · %s</div>%s%s</section>' % (
                         hd, _e(school.get('name')), _e(rep['title']), ('<div class="sub">Τμήμα %s</div>' % _e(sec)) if sec else '',
                         '<th class="n">Α/Α</th>' if rep.get('numbered', True) else '', head,
                         body or '<tr><td colspan="30">Κανένας μαθητής.</td></tr>', len(rows), 'μαθητής' if len(rows) == 1 else 'μαθητές',
                         today.strftime('%d/%m/%Y'), ('<div class="nt">%s</div>' % _e(rep['note'])) if rep.get('note') else '', sg))
    css = ('@page{size:A4 %s;margin:12mm}body{margin:0;font:11.5px/1.35 Arial,Helvetica,sans-serif;color:#000;background:#e9ecea}'
           '.page{background:#fff;margin:10px auto;padding:10mm;box-sizing:border-box;break-after:page;width:%s}'
           '.sch{font-size:11px;color:#333}h1{font-size:15px;margin:6px 0 2px}.sub{font-weight:bold;margin-bottom:8px}'
           'table{border-collapse:collapse;width:100%%;margin-top:6px}th,td{border:1px solid #000;padding:4px 6px;text-align:left;vertical-align:top}'
           'th{background:#eee;font-size:10.5px}td.n,th.n{width:28px;text-align:center}tr{break-inside:avoid}.ft{margin-top:6px;font-size:10px;color:#444}'
           '.bar{position:sticky;top:0;background:#1F4A4D;color:#fff;padding:8px 14px;font:14px Arial;display:flex;gap:12px;align-items:center}'
           '.bar button{font:inherit;padding:4px 12px;cursor:pointer}.bar label{display:flex;gap:5px;align-items:center;cursor:pointer}.bar .grow{flex:1}'
           '.hd{width:100mm;text-align:center;font-size:10.5px;line-height:1.3;margin-bottom:10px}.hd img{width:15mm;height:auto;display:block;margin:0 auto 3px}'
           '.hd .hs{font-weight:bold;margin-top:1px}.sg{width:70mm;margin:14px 0 0 auto;text-align:center;font-size:12px;line-height:1.5;break-inside:avoid}'
           '.nt{margin-top:8px;font-size:10.5px;white-space:pre-line}.sg .sp{height:16mm}body:not(.h) .hd,body:not(.s) .sg,body.h .sch{display:none}'
           '@media print{body{background:#fff}.bar{display:none}.page{margin:0;width:auto;padding:0}}') % (
        ('landscape', '273mm') if land else ('portrait', '186mm'))
    js = ('<script>(function(){var k="rep_hs_%s",b=document.body,v={h:%s,s:%s};try{var o=JSON.parse(localStorage.getItem(k)||"null");if(o)v=o}catch(e){}'
          'function set(){b.classList.toggle("h",!!v.h);b.classList.toggle("s",!!v.s);document.getElementById("o-h").checked=!!v.h;document.getElementById("o-s").checked=!!v.s}'
          'set();["h","s"].forEach(function(n){document.getElementById("o-"+n).onchange=function(e){v[n]=e.target.checked;set();try{localStorage.setItem(k,JSON.stringify(v))}catch(x){}}})})()</script>') % (
        re.sub(r'\W', '', rid) + '_%d%d' % (bool(rep.get('header')), bool(rep.get('sign'))),     # αλλαγή στην αναφορά → ξανά οι ρυθμίσεις της
        'true' if rep.get('header') else 'false', 'true' if rep.get('sign') else 'false')
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>%s</title><style>%s</style><body><div class="bar"><b>%s</b>'
            '<label><input type="checkbox" id="o-h"> Κεφαλίδα (εθνόσημο, Υπουργείο, σχολείο)</label><label><input type="checkbox" id="o-s"> Υπογραφή Διευθυντή</label>'
            '<span class="grow"></span><button onclick="print()">Εκτύπωση</button></div>%s%s</body></html>') % (
        _e(rep['name']), css, _e(rep['name']), ''.join(pages), js)


# ---------------------------------------------------------------- Excel
def _x(s):
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(s or ''))
    return html.escape(s, quote=False)


def _colname(i):
    s = ''
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _sheet_name(n, used):
    n = re.sub(r'[\[\]:*?/\\]', ' ', n).strip()[:28] or 'Μαθητές'
    base, k = n, 2
    while n in used:
        n = '%s %d' % (base, k); k += 1
    used.add(n)
    return n


def xlsx(rid, only=''):
    rep = get(rid)
    sheets, used = [], set()
    for sec, rows in groups(rep, only):
        head = (['Α/Α'] if rep.get('numbered', True) else []) + [c['label'] for c in rep['cols']]
        data = [([i] if rep.get('numbered', True) else []) + [value(s, c['key']) for c in rep['cols']] for i, s in enumerate(rows, 1)]
        if rep.get('note'):
            data += [[]] + [[ln] for ln in rep['note'].splitlines() if ln]
        sheets.append((_sheet_name(('Τμήμα ' + sec) if sec else rep['name'], used), [rep['title'] + ((' · Τμήμα ' + sec) if sec else '')], head, data))
    b = io.BytesIO()
    z = zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED)
    z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
               '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
               '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>%s</Types>' %
               ''.join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1) for i in range(len(sheets))))
    z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    z.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>%s</sheets></workbook>' %
               ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_x(s[0]), i + 1, i + 1) for i, s in enumerate(sheets)))
    z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s'
               '<Relationship Id="rIdS" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>' %
               ''.join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1) for i in range(len(sheets))))
    z.writestr('xl/styles.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
               '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="13"/><name val="Calibri"/></font></fonts>'
               '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
               '<fill><patternFill patternType="solid"><fgColor rgb="FFE8EFEE"/></patternFill></fill></fills>'
               '<borders count="2"><border/><border><left style="thin"/><right style="thin"/><top style="thin"/><bottom style="thin"/></border></borders>'
               '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf/><xf fontId="1" fillId="2" borderId="1" applyFont="1" applyFill="1" applyBorder="1"/>'
               '<xf borderId="1" applyBorder="1"/><xf fontId="2" applyFont="1"/></cellXfs></styleSheet>')
    for i, (name, title, head, data) in enumerate(sheets):
        widths = [max([len(str(h))] + [len(str(r[j])) for r in data if len(r) == len(head)]) for j, h in enumerate(head)]   # όχι οι σημειώσεις

        def row(n, vals, style):
            return '<row r="%d">%s</row>' % (n, ''.join(
                ('<c r="%s%d" s="%d"><v>%s</v></c>' % (_colname(j), n, style, v)) if isinstance(v, int) else
                ('<c r="%s%d" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (_colname(j), n, style, _x(v)))
                for j, v in enumerate(vals)))
        rows = row(1, title, 3) + row(3, head, 1) + ''.join(row(k + 4, r, 2) for k, r in enumerate(data))
        cols = ''.join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (j + 1, j + 1, min(max(w + 2, 6), 50)) for j, w in enumerate(widths))
        z.writestr('xl/worksheets/sheet%d.xml' % (i + 1),
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<sheetViews><sheetView workbookViewId="0"><pane ySplit="3" topLeftCell="A4" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                   '<cols>%s</cols><sheetData>%s</sheetData><pageSetup orientation="%s" paperSize="9"/></worksheet>' % (
                       cols, rows, 'landscape' if len(head) > 6 else 'portrait'))
    z.close()
    fname = re.sub(r'[^\w\- ]', '', rep['name']).strip() or 'Αναφορά'
    return fname + '.xlsx', b.getvalue()
