"""Άδειες εκπαιδευτικών: είδη, μέτρηση ημερών, βιβλίο αδειών.

Οι αποφάσεις βγαίνουν από τα υποδείγματα Word του σχολείου (της Δ/νσης Π.Ε.), που ο χρήστης φορτώνει μία φορά
στον φάκελο <δεδομένα>/protypa/adeies/<είδος>.dotx (ή .docx). Τα υποδείγματα ΔΕΝ μπαίνουν στο αποθετήριο.
Βιβλίο: <δεδομένα>/adeies/<σχολικό έτος>.json. Αποφάσεις: <δεδομένα>/eggrafa/adeies/<σχολικό έτος>/.
Χωρίς διάγνωση ή άλλα δεδομένα υγείας: μόνο είδος, διάστημα και ημερομηνίες δικαιολογητικών."""
import base64, datetime as dt, re
from pathlib import Path
import core, store

# Είδη άδειας. count: 'work' = εργάσιμες ημέρες σχολείου, 'cal' = ημερολογιακές. single: πάντα μία ημέρα.
# keys: λέξεις στο όνομα αρχείου του υποδείγματος για αυτόματη αναγνώριση.
# extras: (κλειδί, ετικέτα, είδος πεδίου, υποχρεωτικό)
TYPES = [
    {'id': 'regular', 'label': 'Κανονική άδεια', 'count': 'work', 'keys': ['κανονικ'],
     'grant': 'κανονική άδεια {DAYS} με αποδοχές {RANGE}, για τους λόγους που αναφέρει στην αίτησή {TOU}.'},
    {'id': 'sick', 'label': 'Αναρρωτική άδεια', 'count': 'cal', 'keys': ['αναρρωτικ'], 'not': ['βραχυχρον', 'βραχ'],
     'req_suffix': ', για χορήγηση αναρρωτικής άδειας',
     'extras': [('doc_date', 'Ημερομηνία ιατρικής γνωμάτευσης ή υπεύθυνης δήλωσης', 'date', True),
                ('doc_kind', 'Δικαιολογητικό', ['ιατρική γνωμάτευση', 'υπεύθυνη δήλωση'], True)],
     'grant': 'αναρρωτική άδεια {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'sick_short', 'label': 'Βραχυχρόνια αναρρωτική άδεια', 'count': 'cal', 'keys': ['βραχυχρον', 'βραχ'],
     'req_suffix': ', για χορήγηση αναρρωτικής άδειας',
     'extras': [('doc_date', 'Ημερομηνία ιατρικής γνωμάτευσης ή υπεύθυνης δήλωσης', 'date', True),
                ('doc_kind', 'Δικαιολογητικό', ['ιατρική γνωμάτευση', 'υπεύθυνη δήλωση'], True)],
     'grant': 'αναρρωτική άδεια {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'child_sick', 'label': 'Ειδική άδεια ασθένειας τέκνου', 'count': 'work', 'keys': ['τέκνου', 'τεκνου'], 'pending': True,
     'extras': [('cert_date', 'Ημερομηνία ιατρικής βεβαίωσης', 'date', True),
                ('cert_no', 'Αριθμός ιατρικής βεβαίωσης (αν έχει)', 'text', False)],
     'grant': 'ειδική άδεια λόγω ασθένειας τέκνου {DAYS} με αποδοχές {RANGE}.'},
    {'id': 'school_perf', 'label': 'Ειδική άδεια σχολικής επίδοσης', 'count': 'work', 'single': True, 'keys': ['επίδοση', 'επιδοση'],
     'extras': [('cert_date', 'Ημερομηνία βεβαίωσης του σχολείου του παιδιού', 'date', True),
                ('child_school', 'Σχολείο του παιδιού (σε γενική, π.χ. «5ου Δημοτικού Σχολείου Λαμίας»)', 'text', True)],
     'grant': 'ειδική άδεια {DAYS} με αποδοχές {RANGE} για παρακολούθηση σχολικής επίδοσης του παιδιού {TOU} στο σχολείο.'},
    {'id': 'blood', 'label': 'Ειδική άδεια αιμοδοσίας', 'count': 'work', 'keys': ['αιμοδοσ'],
     'extras': [('cert_date', 'Ημερομηνία βεβαίωσης αιμοδοσίας', 'date', True),
                ('hospital', 'Νοσηλευτικό ίδρυμα (σε γενική, π.χ. «Γενικού Νοσοκομείου Λαμίας»)', 'text', True)],
     'grant': 'ειδική άδεια αιμοδοσίας {DAYS} με αποδοχές {RANGE}.'},
    {'id': 'marriage', 'label': 'Ειδική άδεια γάμου', 'count': 'work', 'keys': ['γάμου', 'γαμου'],
     'grant': 'ειδική άδεια γάμου {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'death', 'label': 'Ειδική άδεια λόγω θανάτου', 'count': 'work', 'keys': ['θανάτου', 'θανατου'],
     'extras': [('deceased', 'Ο/η θανών/ούσα (σε γενική, π.χ. «του κ. Ιωάννη Παπαδόπουλου»)', 'text', True),
                ('decl_date', 'Ημερομηνία υπεύθυνης δήλωσης (μόνο αν δεν προκύπτει ο βαθμός συγγένειας)', 'date', False)],
     'grant': 'ειδική άδεια λόγω θανάτου συζύγου ή συγγενούς {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'trial', 'label': 'Ειδική άδεια συμμετοχής σε δίκη', 'count': 'work', 'keys': ['δίκη', 'δικη'],
     'grant': 'ειδική άδεια συμμετοχής δίκης {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'disability', 'label': 'Ειδική άδεια αναπηρίας', 'count': 'work', 'keys': ['αναπηρ'],
     'extras': [('kepa_no', 'Αριθμός πιστοποιητικού ΚΕ.Π.Α.', 'text', True)],
     'grant': 'ειδική άδεια αναπηρίας {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'illness', 'label': 'Ειδική άδεια νοσήματος', 'count': 'work', 'single': True, 'keys': ['νοσήματος', 'νοσηματος'],
     'extras': [('appr_date', 'Ημερομηνία έγκρισης', 'date', True), ('appr_no', 'Αριθμ. πρωτ. έγκρισης', 'text', False),
                ('appr_body', 'Φορέας που την εξέδωσε (σε γενική, π.χ. «Υγειονομικής Επιτροπής»)', 'text', True),
                ('patient', 'Ποιος χρήζει νοσηλείας (π.χ. «η κ. Ελένη Π., θυγατέρα»)', 'text', True)],
     'grant': 'ειδική άδεια νοσήματος {DAYS} με αποδοχές {RANGE}.'},
    {'id': 'prenatal', 'label': 'Άδεια προγεννητικού ελέγχου', 'count': 'work', 'keys': ['προγεννητ'],
     'grant': 'άδεια προγεννητικών εξετάσεων {DAYS} με αποδοχές {RANGE}.'},
    {'id': 'exams', 'label': 'Ειδική άδεια εξετάσεων', 'count': 'work', 'keys': ['εξετάσεων', 'εξετασεων'], 'not': ['προγεννητ'],
     'grant': 'ειδική άδεια εξετάσεων {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'gyn', 'label': 'Άδεια για ετήσιο γυναικολογικό έλεγχο', 'count': 'work', 'single': True, 'keys': ['γυναικολογ'],
     'req_suffix': ', για χορήγηση άδειας για τον ετήσιο γυναικολογικό έλεγχο',
     'grant': 'άδεια για ετήσιο γυναικολογικό έλεγχο {DAYS} {RANGE}.'},
    {'id': 'union', 'label': 'Ειδική συνδικαλιστική άδεια', 'count': 'work', 'keys': ['συνδικαλ'],
     'grant': 'ειδική συνδικαλιστική άδεια {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'election', 'label': 'Ειδική άδεια για άσκηση εκλογικού δικαιώματος', 'count': 'work', 'keys': ['εκλογ'],
     'grant': 'ειδική άδεια {DAYS} με αποδοχές {RANGE} (για άσκηση εκλογικού δικαιώματος).'},
    {'id': 'paternity', 'label': 'Ειδική άδεια πατρότητας', 'count': 'work', 'keys': ['πατρότητ', 'πατροτητ'],
     'extras': [('birth_date', 'Ημερομηνία γέννησης του παιδιού', 'date', False)],
     'grant': 'ειδική άδεια πατρότητας {DAYS} με αποδοχές, {RANGE}.'},
    {'id': 'ivf', 'label': 'Ειδική άδεια ιατρικώς υποβοηθούμενης αναπαραγωγής', 'count': 'work', 'keys': ['υποβοηθ'],
     'grant': 'ειδική άδεια {DAYS} με αποδοχές {RANGE}, λόγω υποβολής σε μεθόδους ιατρικώς υποβοηθούμενης αναπαραγωγής.'},
    {'id': 'parental', 'label': 'Γονική άδεια', 'count': 'work', 'keys': ['γονικ'],
     'grant': 'γονική άδεια διευκόλυνσης {DAYS} με αποδοχές {RANGE}, για λόγους που αναφέρονται στην αίτησή {TOU}.'},
]
BY_ID = {t['id']: t for t in TYPES}


# ---------------------------------------------------------------- αργίες σχολείου
def orthodox_easter(y):
    """Ορθόδοξο Πάσχα (Meeus, ιουλιανό + 13 ημέρες για 1900–2099)."""
    a, b, c = y % 4, y % 7, y % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    return dt.date(y, month, day + 1) + dt.timedelta(days=13)


def holidays(year, local=()):
    """Μη εργάσιμες ημέρες σχολείου (εκτός Σαββατοκύριακων): ίδια λίστα με το School e-Forms.
    Χριστούγεννα 24/12–7/1, Καθαρά Δευτέρα, 25/3, Μεγάλη Δευτέρα – Κυριακή του Θωμά, 1/5, Αγίου Πνεύματος, 28/10 + τοπικές."""
    out = {}
    D = dt.date
    for d in range(24, 32):
        out[D(year, 12, d)] = 'Χριστούγεννα'
    for d in range(1, 8):
        out[D(year, 1, d)] = 'Χριστούγεννα'
    e = orthodox_easter(year)
    out[e - dt.timedelta(days=48)] = 'Καθαρά Δευτέρα'
    for k in range(-6, 8):
        out[e + dt.timedelta(days=k)] = 'Πάσχα'
    out[e + dt.timedelta(days=50)] = 'Αγίου Πνεύματος'
    # Η 30ή Ιανουαρίου (Τριών Ιεραρχών) είναι εργάσιμη (απόφαση χρήστη 12-11-2026, όπως και στο e-Forms).
    out[D(year, 3, 25)] = '25η Μαρτίου'; out[D(year, 5, 1)] = 'Πρωτομαγιά'; out[D(year, 10, 28)] = '28η Οκτωβρίου'
    for x in local:
        m = re.match(r'\s*(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\s*(.*)', str(x))
        if m and (not m.group(3) or int(m.group(3)) == year):
            try:
                out[D(year, int(m.group(2)), int(m.group(1)))] = m.group(4).strip() or 'Τοπική αργία'
            except ValueError:
                pass
    return out


def count_days(start, end, kind='work', local=()):
    """(ημέρες, εξαιρέσεις): ημερολογιακές ή εργάσιμες ημέρες από–έως (και των δύο συμπεριλαμβανομένων)."""
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if b < a:
        raise ValueError('Η λήξη είναι πριν από την έναρξη.')
    if (b - a).days > 400:
        raise ValueError('Πολύ μεγάλο διάστημα.')
    if kind == 'cal':
        return (b - a).days + 1, []
    hol = {}
    for y in range(a.year, b.year + 1):
        hol.update(holidays(y, local))
    n, skipped, d = 0, [], a
    while d <= b:
        if d.weekday() >= 5:
            skipped.append((d.isoformat(), 'Σαββατοκύριακο'))
        elif d in hol:
            skipped.append((d.isoformat(), hol[d]))
        else:
            n += 1
        d += dt.timedelta(days=1)
    return n, skipped


# ---------------------------------------------------------------- υποδείγματα
def tpl_dir():
    return core.data_dir() / 'protypa' / 'adeies'


VARIANTS = ('', 'a')                 # '' μόνιμοι, 'a' αναπληρωτές (κοινό), 'p:<id>' αναπληρωτές ενός προγράμματος
BASE = '_base'


def check_variant(variant):
    v = str(variant or '')
    if v in VARIANTS:
        return v
    m = re.fullmatch(r'p:([0-9a-f]{6,20})', v)
    if m:
        import compose
        if any(p['id'] == m.group(1) for p in compose.programs()):
            return v
        raise ValueError('Το πρόγραμμα δεν βρέθηκε.')
    raise ValueError('Άγνωστη ομάδα υποδείγματος.')


def slot(tid, variant=''):
    if variant == 'a':
        return tid + '@a'
    if str(variant).startswith('p:'):
        return tid + '@p_' + variant[2:]
    return tid


def template(tid, variant=''):
    for ext in ('.dotx', '.docx'):
        p = tpl_dir() / (slot(tid, variant) + ext)
        if p.exists():
            return p
    return None


def variant_of(teacher):
    return 'a' if (teacher or {}).get('relation') in ('αναπληρωτής', 'ωρομίσθιος') else ''


def pick_template(tid, teacher, program=None):
    """Το υπόδειγμα για τον εκπαιδευτικό: του προγράμματος πρόσληψής του, αλλιώς το κοινό των αναπληρωτών,
    αλλιώς του μόνιμου. → (path, χρησιμοποιήθηκε_του_μόνιμου)"""
    v = variant_of(teacher)
    if not v:
        return template(tid, ''), False
    prog = program if program is not None else (teacher or {}).get('program', '')
    if prog and re.fullmatch(r'[0-9a-f]{6,20}', str(prog)):
        p = template(tid, 'p:' + prog)
        if p:
            return p, False
    p = template(tid, 'a')
    if p:
        return p, False
    return template(tid, ''), True


def base_template():
    """Η βάση (κεφαλίδα/υπογραφή): όποια ανέβασε το σχολείο, αλλιώς η προεπιλεγμένη της εφαρμογής."""
    import compose
    return template(BASE) or (compose.DEFAULT_BASE if compose.DEFAULT_BASE.exists() else None)


def guess_type(filename):
    n = core.strip_accents(core.greek_fix(Path(filename).stem)).lower()
    has = lambda k: re.search(r'(?<![^\W_])' + re.escape(core.strip_accents(k).lower()), n)    # λέξη που ΑΡΧΙΖΕΙ έτσι
    for t in TYPES:
        if any(has(k) for k in t['keys']) and not any(has(k) for k in t.get('not', [])):
            return t['id']
    return None


def guess_variant(filename, raw=None):
    n = core.strip_accents(core.greek_fix(Path(filename).stem)).lower()
    if re.search(r'αναπλ|εσπα|πδε\b|espa|anapl', n):
        return 'a'
    if raw:
        try:
            import docgen, compose
            xml = compose.zipfile.ZipFile(compose.io.BytesIO(raw)).read(docgen.DOC).decode('utf-8')
            subj = next((docgen.text_of(p) for p in docgen.P_RE.findall(xml) if compose.SUBJECT.match(docgen.text_of(p))), '')
            if re.search(r'αναπληρ', subj, re.I):
                return 'a'
        except Exception:
            pass
    return ''


def read_word(name, b64):
    """Τα bytes ενός .dotx/.docx (ή .doc, που μετατρέπεται με το Word του υπολογιστή) και η κατάληξη αποθήκευσης."""
    import compose
    ext = Path(str(name)).suffix.lower()
    raw = base64.b64decode(b64)
    if len(raw) > 15_000_000:
        raise ValueError('Το αρχείο είναι πολύ μεγάλο.')
    if ext == '.doc' or raw.startswith(compose.OLE):
        raw, ext = compose.doc_to_docx(raw, Path(str(name)).name), '.docx'
    if ext not in ('.dotx', '.docx') or not raw.startswith(b'PK'):
        raise ValueError('Το υπόδειγμα πρέπει να είναι αρχείο Word (.dotx, .docx ή .doc).')
    return raw, ext


def save_template(tid, name, b64, variant=None):
    if tid != BASE and tid not in BY_ID:
        raise ValueError('Άγνωστο είδος άδειας.')
    raw, ext = read_word(name, b64)
    import docgen, compose, zipfile
    try:
        report = docgen.inspect(raw)             # ελέγχει ότι διαβάζεται, πριν το κρατήσουμε
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError):
        raise ValueError('Το αρχείο Word είναι κατεστραμμένο ή δεν διαβάζεται.')
    if tid == BASE:
        variant = ''
        xml = compose.zipfile.ZipFile(compose.io.BytesIO(raw)).read(docgen.DOC).decode('utf-8')
        if compose.middle_of(xml)[1] is None:
            raise ValueError('Στη βάση δεν βρέθηκε ο τίτλος «ΑΠΟΦΑΣΗ». Ανεβάστε ένα δικό σας υπόδειγμα απόφασης.')
        report['header'] = compose.header_values(raw)
    elif variant is None:
        variant = guess_variant(name, raw)
    else:
        variant = check_variant(variant)
    key = slot(tid, variant)
    d = tpl_dir(); d.mkdir(parents=True, exist_ok=True)
    meta = {'original': Path(str(name)).name, 'added': core.now(), 'variant': variant}
    old = template(tid, variant)
    if old and tid != BASE:                      # τι άλλαξε στα σχετικά σε σχέση με το προηγούμενο
        try:
            a, b = compose.related(old.read_bytes()), compose.related(raw)
            k = lambda x: re.sub(r'[^0-9α-ωa-z/]', '', core.fold(x))
            ka, kb = {k(x) for x in a}, {k(x) for x in b}
            meta['changes'] = {'added': [x for x in b if k(x) not in ka], 'removed': [x for x in a if k(x) not in kb],
                               'previous': (store.read(d / (key + '.json'), {}) or {}).get('original', '')}
        except Exception:
            pass
    if old:
        arch = d / 'palia'; arch.mkdir(exist_ok=True)
        old.replace(arch / ('%s_%s%s' % (core.now()[:10].replace('-', ''), key, old.suffix)))
    for o in (d / (key + '.dotx'), d / (key + '.docx')):
        if o.exists():
            o.unlink()
    (d / (key + ext)).write_bytes(raw)
    meta['directorate'] = compose.is_directorate(compose.zipfile.ZipFile(compose.io.BytesIO(raw)).read(docgen.DOC).decode('utf-8'))
    store.write(d / (key + '.json'), meta)
    report['variant'] = variant
    report['changes'] = meta.get('changes')
    return report


def delete_template(tid, variant=''):
    d = tpl_dir(); key = slot(tid, check_variant(variant))
    for o in (d / (key + '.dotx'), d / (key + '.docx'), d / (key + '.json')):
        if o.exists():
            o.unlink()


def _meta(tid, variant=''):
    p = template(tid, variant)
    m = (store.read(tpl_dir() / (slot(tid, variant) + '.json'), {}) or {}) if p else {}
    return {'has': bool(p), 'original': m.get('original', ''), 'added': m.get('added', ''), 'directorate': bool(m.get('directorate')),
            'changes': m.get('changes'), 'shared': m.get('source') == 'shared'}


def _child_ok(tid):
    """Το υπόδειγμα ασθένειας τέκνου είναι διορθωμένο (το παλιό έγραφε «κανονική άδεια»);"""
    p = template(tid)
    if not p:
        return False
    try:
        import docgen, zipfile
        xml = zipfile.ZipFile(p).read(docgen.DOC).decode('utf-8')
        grant = next((docgen.text_of(x) for x in docgen.P_RE.findall(xml) if docgen.text_of(x).strip().startswith('Χορηγούμε')), '')
        return 'τέκν' in grant or 'τεκν' in grant
    except Exception:
        return False


def templates_info():
    out = []
    for t in TYPES:
        m, a = _meta(t['id']), _meta(t['id'], 'a')
        progs = {p['id']: _meta(t['id'], 'p:' + p['id']) for p in _programs()}
        out.append({'id': t['id'], 'label': t['label'], 'has': m['has'], 'original': m['original'], 'added': m['added'], 'm': m, 'a': a,
                    'p': {k: v for k, v in progs.items() if v['has']},
                    'pending': bool(t.get('pending')) and not _child_ok(t['id']), 'count': t['count'],
                    'single': bool(t.get('single')), 'extras': [{'key': k, 'label': l, 'kind': kd, 'req': rq} for k, l, kd, rq in t.get('extras', [])]})
    return out


def delete_program_templates(pid):
    """Όταν διαγράφεται ένα πρόγραμμα, φεύγουν και τα δικά του υποδείγματα (μένουν στο «palia»)."""
    if not re.fullmatch(r'[0-9a-f]{6,20}', str(pid or '')):
        return
    d = tpl_dir()
    for f in d.glob('*@p_%s.*' % pid) if d.exists() else []:
        if f.suffix == '.json':
            f.unlink()
        else:
            arch = d / 'palia'; arch.mkdir(exist_ok=True)
            f.replace(arch / ('%s_%s' % (core.now()[:10].replace('-', ''), f.name)))


def _programs():
    import compose
    try:
        return compose.programs()
    except Exception:
        return []


def base_info():
    m = _meta(BASE)
    m['default'] = not m['has']
    return m


# ---------------------------------------------------------------- βιβλίο αδειών
def book_path(sy):
    if not re.fullmatch(r'\d{4}-\d{4}', str(sy)):
        raise ValueError('Μη έγκυρο σχολικό έτος.')
    return core.data_dir() / 'adeies' / (sy + '.json')


def load(sy):
    return store.read(book_path(sy), None) or {'format': 'grammateia-adeies', 'year': sy, 'entries': []}


def years():
    f = core.data_dir() / 'adeies'
    return sorted((p.stem for p in f.glob('*.json') if re.fullmatch(r'\d{4}-\d{4}', p.stem)), reverse=True) if f.exists() else []


def clean(req, school):
    t = BY_ID.get(req.get('type'))
    if not t:
        raise ValueError('Διαλέξτε είδος άδειας.')
    teacher = next((x for x in core.teachers() if x['id'] == req.get('teacher_id')), None)
    if not teacher:
        raise ValueError('Διαλέξτε εκπαιδευτικό.')
    start = core.check_date(req.get('from'), 'Ημερομηνία έναρξης')
    end = start if t.get('single') else core.check_date(req.get('to') or start, 'Ημερομηνία λήξης')
    local = [x for x in str(school.get('local_holidays') or '').splitlines() if x.strip()]
    auto, skipped = count_days(start, end, t['count'], local)
    days = int(req.get('days') or auto)
    if days < 1:
        raise ValueError('Το διάστημα δεν έχει ' + ('εργάσιμες ' if t['count'] == 'work' else '') + 'ημέρες.')
    extra = {}
    for k, label, kind, required in t.get('extras', []):
        v = str((req.get('extra') or {}).get(k) or '').strip()
        if kind == 'date':
            v = core.check_date(v, label, required)
        elif isinstance(kind, list):
            v = v if v in kind else (kind[0] if required else '')
        elif required and not v:
            raise ValueError('Συμπληρώστε: ' + label + '.')
        extra[k] = ' '.join(v.split())[:300]
    req_no, req_date = ' '.join(str(req.get('req_no') or '').split())[:60], core.check_date(req.get('req_date'), 'Ημερομηνία αίτησης', False)
    if not req_no and not req_date:
        raise ValueError('Γράψτε τον αριθμό πρωτοκόλλου ή την ημερομηνία της αίτησης.')
    return {'type': t['id'], 'teacher_id': teacher['id'],
            'teacher': {k: teacher.get(k, '') for k in ('name', 'gen', 'acc', 'gender', 'klados', 'am', 'relation')},
            'program': teacher.get('program', '') if variant_of(teacher) else '',
            'from': start, 'to': end, 'days': days, 'auto_days': auto, 'skipped': skipped[:40],
            'req_no': req_no, 'req_date': req_date,
            'dec_no': ' '.join(str(req.get('dec_no') or '').split())[:60], 'dec_date': core.check_date(req.get('dec_date') or core.today(), 'Ημερομηνία απόφασης'),
            'extra': extra, 'notes': ' '.join(str(req.get('notes') or '').split())[:500]}


def save(entry, eid=None, by=''):
    sy = core.school_year_of(entry['from'])

    def fn(data):
        if eid:
            cur = next((e for e in data['entries'] if e['id'] == eid), None)
            if not cur:
                raise ValueError('Η άδεια δεν βρέθηκε (ίσως άλλαξε σχολικό έτος· διαγράψτε την και καταχωρίστε ξανά).')
            cur.update(entry); cur['updated'] = core.now()
            return cur
        e = {'id': core.uid(), **entry, 'created': core.now(), 'updated': core.now(), 'by': by, 'file': ''}
        data['entries'].append(e)
        return e
    return sy, store.update(book_path(sy), fn, lambda: load(sy))[1]


def set_file(sy, eid, rel, key='file'):
    def fn(data):
        e = next(x for x in data['entries'] if x['id'] == eid)
        e[key] = rel
    store.update(book_path(sy), fn, lambda: load(sy))


def delete(sy, eid):
    def fn(data):
        n = len(data['entries'])
        data['entries'] = [e for e in data['entries'] if e['id'] != eid]
        if len(data['entries']) == n:
            raise ValueError('Η άδεια δεν βρέθηκε.')
    store.update(book_path(sy), fn, lambda: load(sy))


def totals(entries, key='days'):
    """Σύνολα ημερών ανά εκπαιδευτικό και είδος (για το βιβλίο αδειών). key='days_in' για ημερολογιακό έτος."""
    out = {}
    for e in entries:
        if e.get('cancelled'):
            continue
        n = int(e.get(key, e['days']) or 0)
        t = out.setdefault(e['teacher_id'], {'name': e['teacher']['name'], 'by_type': {}, 'total': 0})
        t['by_type'][e['type']] = t['by_type'].get(e['type'], 0) + n
        t['total'] += n
    return sorted(out.values(), key=lambda x: core.fold(x['name']))


def is_calendar(year):
    return bool(re.fullmatch(r'\d{4}', str(year or '')))


def calendar(year, local=()):
    """Οι άδειες ενός ημερολογιακού έτους (1/1–31/12), από τα δύο σχολικά έτη που το καλύπτουν.
    Κάθε εγγραφή κρατά το σχολικό της έτος (sy) και τις ημέρες που πέφτουν μέσα στο έτος (days_in):
    μια άδεια που περνά από τις 31/12 στην 1/1 μοιράζεται στα δύο έτη."""
    y = int(year)
    a, b = '%d-01-01' % y, '%d-12-31' % y
    out = []
    for sy in ('%d-%d' % (y - 1, y), '%d-%d' % (y, y + 1)):
        try:
            book = load(sy)
        except ValueError:
            continue
        for e in book.get('entries', []):
            if e.get('to', '') < a or e.get('from', '') > b:
                continue
            e = dict(e, sy=sy)
            if e['from'] >= a and e['to'] <= b:
                e['days_in'] = int(e['days'])
            else:
                t = BY_ID.get(e['type']) or BY_ID['regular']
                n, _ = count_days(max(e['from'], a), min(e['to'], b), t['count'], local)
                e['days_in'] = min(int(e['days']), n); e['split'] = True
            out.append(e)
    return out


def out_dir(sy):
    return core.data_dir() / 'eggrafa' / 'adeies' / sy
