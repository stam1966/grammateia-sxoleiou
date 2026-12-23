"""Γραμματεία Σχολείου: έκδοση, φάκελοι, στοιχεία σχολείου, εκπαιδευτικοί, βοηθήματα ελληνικής γλώσσας."""
import re, shutil, time, unicodedata, zipfile, secrets
from pathlib import Path
import store, suite

VERSION = '0.3.10'
APP_NAME = 'Γραμματεία Σχολείου'
CREDIT = 'Ιδέα και σχεδιασμός: Σταμάτης Κοκολόγος, εκπαιδευτικός ΠΕ70, 22ο Δημοτικό Σχολείο Λαμίας'
ROOT = Path(__file__).resolve().parent.parent

SCHOOL_FILE = 'sxoleio.json'
TEACHERS_FILE = 'ekpaideftikoi.json'


def local_data_dir():
    """Ο φάκελος δεδομένων του υπολογιστή: της σουίτας (κοινός) ή ο τοπικός data\\ της εφαρμογής."""
    d = suite.data_dir(ROOT); d.mkdir(parents=True, exist_ok=True)
    return d


def cloud_dir():
    """Φάκελος συγχρονισμού (π.χ. grafis.sch.gr) μόνο για τη Γραμματεία, αν έχει οριστεί σε αυτόν τον υπολογιστή."""
    c = str((store.read(settings_path(), {}) or {}).get('cloud_dir') or '').strip()
    return Path(c) if c else None


def real_data_dir():
    """Ο πραγματικός φάκελος δεδομένων: ο φάκελος συγχρονισμού αν έχει οριστεί, αλλιώς του υπολογιστή."""
    c = cloud_dir()
    if c:
        if c.parent.is_dir():
            c.mkdir(exist_ok=True)
        return c
    return local_data_dir()


def machine_dir():
    """Ό,τι αφορά μόνο αυτόν τον υπολογιστή (Εισερχόμενα email, αιτήσεις σε επεξεργασία): ποτέ στο cloud."""
    return test_dir() if test_mode() else local_data_dir()


def test_dir():
    return ROOT / 'data' / 'dokimes'


def test_mode():
    """Δοκιμαστική λειτουργία: όλα γράφονται σε χωριστό τοπικό φάκελο· το πραγματικό πρωτόκολλο δεν αγγίζεται."""
    return bool((store.read(settings_path(), {}) or {}).get('test_mode'))


def data_dir():
    if test_mode():
        d = test_dir()
        if not d.exists():
            _seed_test()
        return d
    return real_data_dir()


def _seed_test():
    """Ο φάκελος δοκιμών ξεκινά με τα στοιχεία σχολείου και τους εκπαιδευτικούς (αντίγραφο), χωρίς πρωτόκολλο."""
    d = test_dir(); d.mkdir(parents=True, exist_ok=True)
    real = real_data_dir()
    for n in (SCHOOL_FILE, TEACHERS_FILE):
        if (real / n).exists() and not (d / n).exists():
            shutil.copy2(real / n, d / n)
    if (real / 'protypa').is_dir() and not (d / 'protypa').exists():     # τα υποδείγματα αδειών
        shutil.copytree(real / 'protypa', d / 'protypa')


def set_test_mode(on):
    save_settings(test_mode=bool(on))
    if on:
        _seed_test()
    return test_mode()


def clear_test():
    """Σβήνει όλες τις δοκιμές και ξεκινά καθαρά (με τα τρέχοντα στοιχεία σχολείου και εκπαιδευτικών)."""
    shutil.rmtree(test_dir(), ignore_errors=True)
    _seed_test()


def uid():
    return secrets.token_hex(5)


def now():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def today():
    return time.strftime('%Y-%m-%d')


# ---------------------------------------------------------------- ημερομηνίες
MONTHS_GEN = ['Ιανουαρίου', 'Φεβρουαρίου', 'Μαρτίου', 'Απριλίου', 'Μαΐου', 'Ιουνίου', 'Ιουλίου', 'Αυγούστου',
              'Σεπτεμβρίου', 'Οκτωβρίου', 'Νοεμβρίου', 'Δεκεμβρίου']
DAYS = ['Δευτέρα', 'Τρίτη', 'Τετάρτη', 'Πέμπτη', 'Παρασκευή', 'Σάββατο', 'Κυριακή']


def check_date(s, label='Ημερομηνία', required=True):
    """ΕΕΕΕ-ΜΜ-ΗΗ (όπως τη στέλνει το πεδίο ημερομηνίας). Κενό επιτρέπεται αν δεν είναι υποχρεωτικό."""
    s = str(s or '').strip()
    if not s:
        if required:
            raise ValueError(label + ': λείπει.')
        return ''
    try:
        time.strptime(s, '%Y-%m-%d')
    except ValueError:
        raise ValueError(label + ': μη έγκυρη ημερομηνία.')
    return s


def dmy(s):
    """«2026-12-11» → (11, 12, 2026)· κενό → ('', '', '')."""
    if not s:
        return ('', '', '')
    y, m, d = s.split('-')
    return (int(d), int(m), int(y))


def date_gr(s):
    d = dmy(s)
    return '%d/%d/%d' % d if s else ''


def date_long(s):
    """«2026-08-31» → «31 Αυγούστου 2026»."""
    if not s:
        return ''
    d, m, y = dmy(s)
    return '%d %s %d' % (d, MONTHS_GEN[m - 1], y)


def weekday(s):
    return DAYS[time.strptime(s, '%Y-%m-%d').tm_wday] if s else ''


def school_year_of(s):
    """Σχολικό έτος μιας ημερομηνίας: 1/9–31/8 → «2026-2027»."""
    d, m, y = dmy(s)
    return '%d-%d' % ((y, y + 1) if m >= 9 else (y - 1, y))


# ---------------------------------------------------------------- ελληνικά: πτώσεις ονομάτων
def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


_LOOK = str.maketrans('ABEHIKMNOPTXYZabeikmnoptxyz', 'ΑΒΕΗΙΚΜΝΟΡΤΧΥΖαβεικμνορτχυζ')


def greek_fix(s):
    """Λατινικά γράμματα που μοιάζουν με ελληνικά, μέσα σε ελληνικές λέξεις (π.χ. «ΓΑΜΟY» με λατινικό Y) → ελληνικά."""
    return re.sub(r'\w+', lambda m: m.group(0).translate(_LOOK) if re.search('[\u0370-\u03ff\u1f00-\u1fff]', m.group(0)) else m.group(0), str(s or ''))


def fold(s):
    """Για αναζήτηση: χωρίς τόνους, πεζά, ς→σ."""
    return strip_accents(str(s or '')).lower().replace('ς', 'σ')


def _word_case(w, gender, case):
    if gender == 'f':
        if case == 'gen':
            if w.endswith(('α', 'ά', 'η', 'ή')):
                return w + 'ς'
        return w                                  # Παπαδοπούλου, Ελένη(ς) κ.λπ.· η αιτιατική δεν αλλάζει
    # αρσενικά
    if w.endswith('ιος') and len(w) > 4 and not w.endswith(('ίος', 'ιός')):   # Σταμάτιος → Σταματίου
        return strip_accents(w[:-3]) + 'ίου' if case == 'gen' else w[:-1]
    table = {'ος': ('ου', 'ο'), 'ός': ('ού', 'ό'), 'ης': ('η', 'η'), 'ής': ('ή', 'ή'), 'ας': ('α', 'α'), 'άς': ('ά', 'ά'),
             'ούς': ('ού', 'ού'), 'ές': ('έ', 'έ')}
    for end in sorted(table, key=len, reverse=True):
        if w.endswith(end):
            return w[:-len(end)] + table[end][0 if case == 'gen' else 1]
    return w


def guess_gender(name):
    """Από το μικρό όνομα (τελευταία λέξη στο «Επώνυμο Όνομα»): -ος/-ης/-ας → άνδρας, αλλιώς γυναίκα."""
    w = str(name or '').split()
    return 'm' if w and w[-1].endswith(('ος', 'ός', 'ης', 'ής', 'ας', 'άς', 'ούς')) else 'f'


def name_cases(name, gender):
    """Πρόταση για γενική και αιτιατική ενός ονοματεπωνύμου («Επώνυμο Όνομα»). Ο χρήστης τις διορθώνει αν χρειάζεται."""
    words = str(name or '').split()
    gen = ' '.join(_word_case(w, gender, 'gen') if re.search('[α-ωά-ώ]', w) else w for w in words)
    acc = ' '.join(_word_case(w, gender, 'acc') if re.search('[α-ωά-ώ]', w) else w for w in words)
    return gen, acc


# ---------------------------------------------------------------- ελληνικά: αριθμοί ολογράφως
_UNITS = {
    'm': ['', 'ένας', 'δύο', 'τρεις', 'τέσσερις', 'πέντε', 'έξι', 'επτά', 'οκτώ', 'εννέα'],
    'f': ['', 'μία', 'δύο', 'τρεις', 'τέσσερις', 'πέντε', 'έξι', 'επτά', 'οκτώ', 'εννέα'],
    'n': ['', 'ένα', 'δύο', 'τρία', 'τέσσερα', 'πέντε', 'έξι', 'επτά', 'οκτώ', 'εννέα'],
}
_TEENS = ['δέκα', 'έντεκα', 'δώδεκα']
_TENS = ['', 'δέκα', 'είκοσι', 'τριάντα', 'σαράντα', 'πενήντα', 'εξήντα', 'εβδομήντα', 'ογδόντα', 'ενενήντα']
_HUND = {'m': ['', 'εκατό', 'διακόσιοι', 'τριακόσιοι', 'τετρακόσιοι', 'πεντακόσιοι', 'εξακόσιοι', 'επτακόσιοι', 'οκτακόσιοι', 'εννιακόσιοι'],
         'f': ['', 'εκατό', 'διακόσιες', 'τριακόσιες', 'τετρακόσιες', 'πεντακόσιες', 'εξακόσιες', 'επτακόσιες', 'οκτακόσιες', 'εννιακόσιες'],
         'n': ['', 'εκατό', 'διακόσια', 'τριακόσια', 'τετρακόσια', 'πεντακόσια', 'εξακόσια', 'επτακόσια', 'οκτακόσια', 'εννιακόσια']}


def _below_100(n, g):
    if n < 10:
        return _UNITS[g][n]
    if n < 13:
        return _TEENS[n - 10]
    if n < 20:
        u = _UNITS[g][n - 10]
        return {'τρεις': 'δεκατρείς', 'τέσσερις': 'δεκατέσσερις', 'τρία': 'δεκατρία', 'τέσσερα': 'δεκατέσσερα'}.get(u, 'δεκα' + u)
    t, u = divmod(n, 10)
    return _TENS[t] + (' ' + _UNITS[g][u] if u else '')


def number_words(n, gender='f'):
    """Αριθμός ολογράφως, με γένος (m/f/n): 33 θηλ. → «τριάντα τρεις», 1 θηλ. → «μία», 21 ουδ. → «είκοσι ένα»."""
    n = int(n)
    if n == 0:
        return 'μηδέν'
    if not 0 < n < 10000:
        return str(n)
    parts = []
    th, rest = divmod(n, 1000)
    if th:
        parts.append('χίλιες' if th == 1 else _below_100(th, 'f') + ' χιλιάδες')
    h, rest = divmod(rest, 100)
    if h:
        parts.append('εκατόν' if h == 1 and rest else _HUND[gender][h])
    if rest:
        parts.append(_below_100(rest, gender))
    return ' '.join(parts)


# ---------------------------------------------------------------- στοιχεία σχολείου
SCHOOL_FIELDS = {
    'name': 'Επωνυμία (ονομαστική)', 'name_gen': 'Επωνυμία σε γενική', 'place': 'Τόπος έκδοσης εγγράφων', 'address': 'Ταχ. διεύθυνση',
    'tk_city': 'Τ.Κ. – Πόλη', 'phone': 'Τηλέφωνο', 'email': 'Ηλεκτρ. ταχυδρομείο', 'info': 'Πληροφορίες',
    'directorate': 'Διεύθυνση Εκπαίδευσης (σύντομα)', 'director': 'Διευθυντής/ντρια', 'director_formal': 'Όνομα Διευθυντή σε επίσημα έγγραφα',
    'deputy': 'Υποδιευθυντής/ντρια', 'code': 'Κωδικός σχολείου (ΥΠΑΙΘ)', 'fax': 'FAX', 'thesio': 'Λειτουργικότητα (π.χ. 7/θέσιο)',
}
HEADER_FIELDS = {'ministry': 'Υπουργείο', 'region': 'Περιφερειακή Διεύθυνση', 'directorate_head': 'Διεύθυνση Εκπαίδευσης (όπως στην κεφαλίδα)'}
SCHOOL_DEFAULTS = {k: '' for k in (*SCHOOL_FIELDS, *HEADER_FIELDS)}
SCHOOL_DEFAULTS.update(ministry='ΥΠΟΥΡΓΕΙΟ ΠΑΙΔΕΙΑΣ, ΘΡΗΣΚΕΥΜΑΤΩΝ ΚΑΙ ΑΘΛΗΤΙΣΜΟΥ', protocol_year='calendar', copy_rows=9, copy_alert_days=7, protocol_on=False, local_holidays='', level='dimotiko')
# Βαθμίδα: το Ολοήμερο υπάρχει μόνο σε Δημοτικό και Νηπιαγωγείο
LEVELS = {'dimotiko': 'Δημοτικό', 'nipiagogeio': 'Νηπιαγωγείο', 'gymnasio': 'Γυμνάσιο', 'lykeio': 'Λύκειο'}


def has_oloimero(s=None):
    return (s or school()).get('level', 'dimotiko') in ('dimotiko', 'nipiagogeio')


def school():
    d = store.read(data_dir() / SCHOOL_FILE, {}) or {}
    return {**SCHOOL_DEFAULTS, **{k: v for k, v in d.items() if k in SCHOOL_DEFAULTS}}


def save_school(req):
    out = school()
    for k in SCHOOL_FIELDS:
        if k in req:
            out[k] = str(req[k] or '').strip()[:300]
    for k in HEADER_FIELDS:                       # γραμμές της κεφαλίδας των αποφάσεων (μία ή περισσότερες)
        if k in req:
            out[k] = '\n'.join(' '.join(x.split()) for x in str(req[k] or '').splitlines() if x.strip())[:400]
    if 'protocol_year' in req:
        if req['protocol_year'] not in ('calendar', 'school'):
            raise ValueError('Άγνωστος τρόπος αρίθμησης πρωτοκόλλου.')
        out['protocol_year'] = req['protocol_year']
    if 'copy_rows' in req:
        out['copy_rows'] = max(4, min(30, int(req['copy_rows'] or 9)))
    if 'protocol_on' in req:
        out['protocol_on'] = bool(req['protocol_on'])
    if 'level' in req:
        if req['level'] not in LEVELS:
            raise ValueError('Άγνωστη βαθμίδα σχολείου.')
        out['level'] = req['level']
    if 'local_holidays' in req:
        out['local_holidays'] = '\n'.join(x.strip() for x in str(req['local_holidays'] or '').splitlines() if x.strip())[:2000]
    if 'copy_alert_days' in req:
        out['copy_alert_days'] = max(1, min(60, int(req['copy_alert_days'] or 7)))
    store.update(data_dir() / SCHOOL_FILE, lambda d: (d.clear(), d.update(out)), {})
    return out


# ---------------------------------------------------------------- εκπαιδευτικοί
RELATIONS = ('μόνιμος', 'αναπληρωτής', 'ωρομίσθιος')
TEACHER_FIELDS = ('name', 'gen', 'acc', 'gender', 'klados', 'am', 'relation', 'program', 'active', 'notes', 'start', 'off_years')


def teachers(year=None):
    """«active» λέει αν ο εκπαιδευτικός είναι ενεργός στο σχολικό έτος (προεπιλογή: το τρέχον).
    Αποθηκεύεται ως off_years: τα σχολικά έτη που ΔΕΝ είναι ενεργός."""
    d = store.read(data_dir() / TEACHERS_FILE, {}) or {}
    y = year or school_year_of(today())
    out = []
    for t in d.get('teachers') or []:
        t = dict(t)
        off = _off_years(t)
        t['off_years'] = off
        t['active'] = y not in off
        out.append(t)
    return sorted(out, key=lambda t: fold(t.get('name')))


YEAR_RE = re.compile(r'^\d{4}-\d{4}$')


def _off_years(t):
    off = t.get('off_years')
    if not isinstance(off, list):            # παλιά αποθήκευση: «ανενεργός» χωρίς έτος → ανενεργός φέτος
        off = [school_year_of(today())] if t.get('active') is False else []
    return sorted({str(y) for y in off if YEAR_RE.match(str(y))})


def set_active(ids, year, active):
    """Ενεργός/ανενεργός σε ένα σχολικό έτος, για έναν ή περισσότερους εκπαιδευτικούς."""
    if not YEAR_RE.match(str(year or '')):
        raise ValueError('Μη έγκυρο σχολικό έτος.')
    ids = set(ids or [])

    def fn(d):
        n = 0
        for t in d.get('teachers', []):
            if t['id'] in ids:
                off = set(_off_years(t))
                off.discard(year) if active else off.add(year)
                t['off_years'] = sorted(off); t['active'] = True; n += 1
        return n
    return store.update(data_dir() / TEACHERS_FILE, fn, {'teachers': []})[1]


def _clean_teacher(t, old=None):
    req_active = t['active'] if 'active' in t else None
    t = {**(old or {}), **{k: t[k] for k in TEACHER_FIELDS if k in t}}
    t['name'] = ' '.join(str(t.get('name') or '').split())[:120]
    if not t['name']:
        raise ValueError('Γράψτε το ονοματεπώνυμο.')
    t['gender'] = t.get('gender') if t.get('gender') in ('m', 'f') else guess_gender(t['name'])
    g, a = name_cases(t['name'], t['gender'])
    t['gen'] = ' '.join(str(t.get('gen') or '').split())[:120] or g
    t['acc'] = ' '.join(str(t.get('acc') or '').split())[:120] or a
    t['klados'] = str(t.get('klados') or '').strip().upper().replace(' ', '')[:20]
    t['am'] = str(t.get('am') or '').strip()[:20]
    t['relation'] = t.get('relation') if t.get('relation') in RELATIONS else 'μόνιμος'
    # «active» από τη φόρμα αφορά το τρέχον σχολικό έτος· η αποθήκευση γίνεται στα off_years
    off = set(_off_years({'off_years': t.get('off_years'), 'active': (old or {}).get('active', True)}))
    if req_active is not None:
        sy = school_year_of(today())
        off.discard(sy) if req_active is not False else off.add(sy)
    t['off_years'] = sorted(off); t['active'] = True
    t['notes'] = str(t.get('notes') or '').strip()[:500]
    t['program'] = str(t.get('program') or '')[:40] if t['relation'] != 'μόνιμος' else ''
    # ανάληψη υπηρεσίας μονίμου (των αναπληρωτών είναι στα στοιχεία ΕΣΠΑ, parousiologio)
    t['start'] = check_date(t.get('start'), 'Ανάληψη υπηρεσίας', False) if t['relation'] == 'μόνιμος' else ''
    if t['relation'] != 'μόνιμος':
        t['am'] = ''                     # οι αναπληρωτές και οι ωρομίσθιοι δεν έχουν αριθμό μητρώου
    return t


def save_teacher(req):
    def fn(d):
        lst = d.setdefault('teachers', [])
        cur = next((x for x in lst if x['id'] == req.get('id')), None) if req.get('id') else None
        t = _clean_teacher(req, cur)
        if any(fold(x['name']) == fold(t['name']) and x['id'] != t.get('id') for x in lst):
            raise ValueError('Υπάρχει ήδη εκπαιδευτικός με αυτό το όνομα.')
        if cur:
            cur.clear(); cur.update(t)
        else:
            t.update(id=uid(), source='manual'); lst.append(t)
        return t
    return store.update(data_dir() / TEACHERS_FILE, fn, {'teachers': []})[1]


def delete_teachers(ids):
    """Σβήνει πολλούς εκπαιδευτικούς· οι άδειές τους στο Βιβλίο αδειών μένουν (κρατούν αντίγραφο του ονόματος)."""
    ids = set(ids or [])
    if not ids:
        raise ValueError('Δεν επιλέχθηκε εκπαιδευτικός.')

    def fn(d):
        n = len(d.get('teachers', []))
        d['teachers'] = [t for t in d.get('teachers', []) if t['id'] not in ids]
        return n - len(d['teachers'])
    return store.update(data_dir() / TEACHERS_FILE, fn, {'teachers': []})[1]


def delete_teacher(tid):
    def fn(d):
        n = len(d.get('teachers', []))
        d['teachers'] = [t for t in d.get('teachers', []) if t['id'] != tid]
        if len(d['teachers']) == n:
            raise ValueError('Ο εκπαιδευτικός δεν βρέθηκε.')
    store.update(data_dir() / TEACHERS_FILE, fn, {'teachers': []})


def orologio_snapshot():
    """Το στιγμιότυπο που γράφει το Ωρολόγιο στα Κοινά (εκπαιδευτικοί, κλάδοι)· None αν δεν υπάρχει."""
    for folder in (suite.common_dir(), suite.config_path().parent / suite.COMMON):
        d = store.read(folder / 'orologio.json', None) if (folder / 'orologio.json').exists() else None
        if isinstance(d, dict) and d.get('format') == 'orologio-snapshot':
            return d
    return None


def import_orologio():
    """Προσθέτει όσους εκπαιδευτικούς του Ωρολογίου λείπουν· στους υπάρχοντες συμπληρώνει μόνο τον κλάδο αν λείπει.
    Δεν σβήνει και δεν αλλάζει ό,τι έχει γραφτεί εδώ (Α.Μ., πτώσεις, σχέση εργασίας)."""
    snap = orologio_snapshot()
    if not snap:
        raise ValueError('Δεν βρέθηκαν δεδομένα του Ωρολογίου. Ανοίξτε μία φορά το «Ωρολόγιο Σχολείου» σε αυτόν τον υπολογιστή '
                         '(ή στον κοινό φάκελο της σουίτας) και ξαναδοκιμάστε.')

    def fn(d):
        lst = d.setdefault('teachers', []); added = updated = 0
        for x in snap.get('teachers', []):
            name = ' '.join(str(x.get('name') or '').split())
            if not name:
                continue
            cur = next((t for t in lst if t.get('oro_id') == x.get('id')), None) or next((t for t in lst if fold(t['name']) == fold(name)), None)
            if cur:
                if not cur.get('klados') and x.get('klados'):
                    cur['klados'] = str(x['klados']).upper(); updated += 1
                cur['oro_id'] = x.get('id')
                continue
            t = _clean_teacher({'name': name, 'klados': x.get('klados', ''), 'active': x.get('active', True)})
            t.update(id=uid(), source='orologio', oro_id=x.get('id')); lst.append(t); added += 1
        return {'added': added, 'updated': updated, 'school': snap.get('school', ''), 'year': snap.get('year', '')}
    return store.update(data_dir() / TEACHERS_FILE, fn, {'teachers': []})[1]


# ---------------------------------------------------------------- ρυθμίσεις του υπολογιστή και αντίγραφα ασφαλείας
def settings_path():
    return ROOT / 'data' / 'settings.json'


def settings():
    d = store.read(settings_path(), {}) or {}
    return {'check_updates': d.get('check_updates', True) is not False, 'last_update_check': d.get('last_update_check', ''),
            'last_backup': d.get('last_backup', ''), 'test_mode': bool(d.get('test_mode')),
            'law_root': str(d.get('law_root') or ''),
            'cloud_dir': str(d.get('cloud_dir') or ''),
            'shared_tpl': str(d.get('shared_tpl') or ''), 'shared_tpl_check': d.get('shared_tpl_check') or {},
            **{k: d[k] for k in ('mail_on', 'mail_host', 'mail_port', 'mail_user', 'mail_days') if k in d}}


def save_settings(**kw):
    s = {**settings(), **kw}
    store.write(settings_path(), s)
    return s


BACKUP_KEEP = 30


def backup_dir():
    if cloud_dir() and not test_mode():          # τα αντίγραφα των στοιχείων του cloud μένουν στον υπολογιστή
        return local_data_dir() / 'antigrafa_grafis'
    return data_dir() / 'antigrafa'


def daily_backup(force=False):
    """Ένα αντίγραφο ανά ημέρα: όλα τα αρχεία JSON της Γραμματείας και ο φάκελος «protypa»
    (υποδείγματα αποφάσεων, βάση, λογότυπα προγραμμάτων). Όχι έγγραφα, αιτήσεις ή ο κωδικός του email."""
    if test_mode():
        return None                       # οι δοκιμές δεν χρειάζονται αντίγραφα
    folder = backup_dir(); folder.mkdir(parents=True, exist_ok=True)
    path = folder / ('grammateia_' + time.strftime('%Y%m%d') + '.zip')
    if path.exists() and not force:
        return None
    src = data_dir(); files = [p for p in src.rglob('*.json') if folder not in p.parents]
    if (src / 'protypa').is_dir():
        files += [p for p in (src / 'protypa').rglob('*') if p.is_file() and p.suffix.lower() != '.json']
    if not files:
        return None
    tmp = path.with_suffix('.tmp')
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.relative_to(src).as_posix())
    tmp.replace(path)
    for old in sorted(folder.glob('grammateia_*.zip'))[:-BACKUP_KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return path


def backups():
    return [{'name': p.name, 'size': p.stat().st_size, 'date': time.strftime('%d/%m/%Y %H:%M', time.localtime(p.stat().st_mtime))}
            for p in sorted(backup_dir().glob('grammateia_*.zip'), reverse=True)] if backup_dir().exists() else []
