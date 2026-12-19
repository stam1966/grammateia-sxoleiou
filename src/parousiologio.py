"""Μηνιαία παρουσιολόγια αναπληρωτών ΕΣΠΑ (Παράλληλη στήριξη, ΖΕΠ/Τάξεις υποδοχής, ΕΔΥ).

Η μορφή ακολουθεί τα υποδείγματα των οδηγών ΕΣΠΑ: κεφαλίδα με την πράξη και τα στοιχεία του σχολείου,
μία γραμμή για κάθε ημέρα του μήνα (ημέρα, ημερομηνία, ώρες, αιτιολογία, διευκρινίσεις), υπογραφές, λογότυπο.
Οι ώρες ανά ημέρα της εβδομάδας ορίζονται μία φορά στην αρχή της χρονιάς (απόφαση τοποθέτησης) και ΔΕΝ
παίρνονται από το Ωρολόγιο. Κάθε μήνα προστίθενται μόνο οι άδειες του Βιβλίου αδειών, οι αργίες και
όσα σημειώνει ο χρήστης (απεργία, στάση εργασίας, απουσία)."""
import datetime as dt, re

import core, store, leaves, compose

KINDS = {
    'parallili': {'label': 'Παράλληλη στήριξη', 'hours': 'ΩΡΟΛΟΓΙΟ ΠΡΟΓΡΑΜΜΑ', 'foreas': 'Δ/νση Εκπ/σης',
                  'praxi': '«Υποστήριξη φοίτησης μαθητών/τριών με αναπηρία ή ειδικές εκπαιδευτικές ανάγκες, σχολικό έτος {sy}» '
                           'με κωδικό ΟΠΣ: … του Τομεακού Προγράμματος «Ανθρώπινο Δυναμικό και Κοινωνική Συνοχή», ΕΣΠΑ 2021-2027'},
    'zep': {'label': 'ΖΕΠ / Τάξεις υποδοχής', 'hours': 'ΩΡΟΛΟΓΙΟ ΠΡΟΓΡΑΜΜΑ', 'foreas': 'Δ/νση Εκπ/σης',
            'praxi': '«Αναδιαμόρφωση και υποστήριξη των Τάξεων Υποδοχής (ΤΥ-ΖΕΠ) και Δομών Υποδοχής και Εκπαίδευσης Προσφύγων (ΔΥΕΠ), '
                     'σχολικό έτος {sy}» (κωδικός ΟΠΣ: …), του Τομεακού Προγράμματος «Ανθρώπινο Δυναμικό και Κοινωνική Συνοχή», του ΕΣΠΑ 2021-2027'},
    'edy': {'label': 'ΕΔΥ (ΕΕΠ / ΕΒΠ)', 'hours': 'ΩΡΕΣ ΥΠΟΣΤΗΡΙΚΤΙΚΟΥ ΕΡΓΟΥ', 'foreas': 'ΚΕΔΑΣΥ',
            'praxi': '«Υποστήριξη φοίτησης μαθητών/τριών με αναπηρία ή ειδικές εκπαιδευτικές ανάγκες», με κωδικό ΟΠΣ: … '
                     'του Τομεακού Προγράμματος «Ανθρώπινο Δυναμικό και Κοινωνική Συνοχή», ΕΣΠΑ 2021-2027'},
}
MONTHS = ['ΙΑΝΟΥΑΡΙΟΣ', 'ΦΕΒΡΟΥΑΡΙΟΣ', 'ΜΑΡΤΙΟΣ', 'ΑΠΡΙΛΙΟΣ', 'ΜΑΙΟΣ', 'ΙΟΥΝΙΟΣ', 'ΙΟΥΛΙΟΣ', 'ΑΥΓΟΥΣΤΟΣ',
          'ΣΕΠΤΕΜΒΡΙΟΣ', 'ΟΚΤΩΒΡΙΟΣ', 'ΝΟΕΜΒΡΙΟΣ', 'ΔΕΚΕΜΒΡΙΟΣ']
DAYS = ['Δευ', 'Τρι', 'Τετ', 'Πεμ', 'Παρ', 'Σαβ', 'Κυρ']
REASONS = ['ΑΠΕΡΓΙΑ', 'ΣΤΑΣΗ ΕΡΓΑΣΙΑΣ', 'ΑΠΟΥΣΙΑ', 'ΑΔΕΙΑ']
UP = str.maketrans('ΆΈΉΊΌΎΏΪΫ', 'ΑΕΗΙΟΥΩΙΥ')


def upper(s):
    return str(s or '').upper().translate(UP)


def folder():
    return core.data_dir() / 'parousiologia'


def path():
    return folder() / 'stoixeia.json'


def month_path(ym):
    return folder() / ('%s.json' % ym)


def check_month(ym):
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', str(ym or '')):
        raise ValueError('Άγνωστος μήνας.')
    return ym


def data():
    d = store.read(path(), {}) or {}
    return {'programs': d.get('programs') or {}, 'teachers': d.get('teachers') or {}, 'notes': d.get('notes') or {}}


# Κείμενα της στήλης «ΔΙΕΥΚΡΙΝΙΣΕΙΣ» για τις μη εργάσιμες ημέρες (οδηγίες ΕΣΠΑ / Διεύθυνσης). Τα αλλάζει ο χρήστης.
NOTE_KEYS = [('Χριστούγεννα', 'Διακοπές Χριστουγέννων', 'ΔΙΑΚΟΠΕΣ ΧΡΙΣΤΟΥΓΕΝΝΩΝ'),
             ('Πάσχα', 'Διακοπές Πάσχα', 'ΔΙΑΚΟΠΕΣ ΠΑΣΧΑ'),
             ('Καθαρά Δευτέρα', 'Καθαρά Δευτέρα', 'ΚΑΘΑΡΑ ΔΕΥΤΕΡΑ'),
             ('25η Μαρτίου', '25η Μαρτίου', '25η ΜΑΡΤΙΟΥ'),
             ('Πρωτομαγιά', 'Πρωτομαγιά', 'ΠΡΩΤΟΜΑΓΙΑ'),
             ('Αγίου Πνεύματος', 'Αγίου Πνεύματος', 'ΑΓΙΟΥ ΠΝΕΥΜΑΤΟΣ'),
             ('28η Οκτωβρίου', '28η Οκτωβρίου', '28η ΟΚΤΩΒΡΙΟΥ'),
             ('local', 'Τοπική αργία', 'ΤΟΠΙΚΗ ΕΟΡΤΗ')]


def notes():
    """{κλειδί: κείμενο} για όλα τα είδη μη εργάσιμων ημερών, με τις προεπιλογές όπου δεν έχει γραφτεί κάτι."""
    own = data()['notes']
    return {k: (own.get(k) or default) for k, _, default in NOTE_KEYS}


def save_notes(req):
    keys = {k for k, _, _ in NOTE_KEYS}

    def fn(d):
        n = d.setdefault('notes', {})
        for k, v in (req.get('notes') or {}).items():
            if k in keys:
                v = ' '.join(str(v or '').split())[:160]
                if v:
                    n[k] = v
                else:
                    n.pop(k, None)
        return n
    store.update(path(), fn, {})
    return notes()


def save_program(req):
    pid = str(req.get('id') or '')
    if not any(p['id'] == pid for p in compose.programs()):
        raise ValueError('Το πρόγραμμα δεν βρέθηκε.')
    kind = req.get('kind') or ''
    if kind and kind not in KINDS:
        raise ValueError('Άγνωστο είδος παρουσιολογίου.')

    def fn(d):
        progs = d.setdefault('programs', {})
        if not kind:
            progs.pop(pid, None); return None
        progs[pid] = {'kind': kind, 'praxi': ' '.join(str(req.get('praxi') or '').split())[:900],
                      'foreas': ' '.join(str(req.get('foreas') or '').split())[:200]}
        return progs[pid]
    return store.update(path(), fn, {})[1]


def clean_ada(s):
    """ΑΔΑ της Διαύγειας (π.χ. 9ΛΖΓ46ΜΤΛΗ-ΙΘΠ): κεφαλαία, χωρίς κενά."""
    s = re.sub(r'\s+', '', str(s or '')).upper()[:30]
    if s and not re.fullmatch(r'[0-9A-ZΑ-Ω]+(-[0-9A-ZΑ-Ω]+)*', s):
        raise ValueError('Ο ΑΔΑ έχει μόνο γράμματα, αριθμούς και παύλα (π.χ. 9ΛΖΓ46ΜΤΛΗ-ΙΘΠ).')
    return s


def split_act(act, act_date=''):
    """«45/12-09-2026» → ('45', '2026-09-12'), όταν η ημερομηνία δεν δόθηκε χωριστά."""
    act = ' '.join(str(act or '').split())
    if act_date:
        return act, act_date
    m = re.match(r'^(.*?)\s*/\s*(\d{1,2})[-./](\d{1,2})[-./](\d{2}|\d{4})$', act)
    if not m or not m.group(1):
        return act, ''
    y = m.group(4) if len(m.group(4)) == 4 else '20' + m.group(4)
    try:
        return m.group(1), dt.date(int(y), int(m.group(3)), int(m.group(2))).isoformat()
    except ValueError:
        return act, ''


def save_teacher(req):
    tid = str(req.get('id') or '')
    if not any(t['id'] == tid for t in core.teachers()):
        raise ValueError('Ο εκπαιδευτικός δεν βρέθηκε.')
    hours = []
    for h in (list(req.get('hours') or []) + [0] * 5)[:5]:
        try:
            h = float(str(h or 0).replace(',', '.'))
        except ValueError:
            raise ValueError('Οι ώρες είναι αριθμός (π.χ. 5).')
        if not 0 <= h <= 12:
            raise ValueError('Οι ώρες ανά ημέρα είναι από 0 έως 12.')
        hours.append(int(h) if h == int(h) else h)
    afm = re.sub(r'\D', '', str(req.get('afm') or ''))
    if afm and len(afm) != 9:
        raise ValueError('Ο ΑΦΜ έχει 9 ψηφία.')
    rec = {'afm': afm, 'hours': hours, 'decision': ' '.join(str(req.get('decision') or '').split())[:120],
           'decision_date': core.check_date(req.get('decision_date'), 'Ημερομηνία πράξης', False),
           'ada': clean_ada(req.get('ada')),
           'start': core.check_date(req['start'], 'Ανάληψη υπηρεσίας') if req.get('start') else '',
           'end': core.check_date(req['end'], 'Λήξη') if req.get('end') else ''}
    if rec['start'] and rec['end'] and rec['end'] < rec['start']:
        raise ValueError('Η λήξη είναι πριν από την ανάληψη υπηρεσίας.')

    def fn(d):
        d.setdefault('teachers', {})[tid] = rec
        return rec
    return store.update(path(), fn, {})[1]


def marks(ym):
    return (store.read(month_path(check_month(ym)), {}) or {}).get('marks') or {}


def set_mark(ym, tid, day, reason, hours=None, note=''):
    check_month(ym)
    day = core.check_date(day, 'Ημερομηνία')
    if not day.startswith(ym):
        raise ValueError('Η ημέρα δεν είναι του μήνα.')
    reason = upper(' '.join(str(reason or '').split()))[:80]
    note = ' '.join(str(note or '').split())[:160]

    def fn(d):
        m = d.setdefault('marks', {}).setdefault(tid, {})
        if not reason and not note and hours in (None, ''):
            m.pop(day, None)
        else:
            m[day] = {'reason': reason, 'note': note, 'hours': '' if hours in (None, '') else str(hours).strip()[:4]}
        return m
    return store.update(month_path(ym), fn, {})[1]


def bulk_note(ym, start, end, note, no_hours=False, tids=None):
    """Ίδια διευκρίνιση σε πολλές ημέρες, για όλους (ή όσους δοθούν), μόνο στις ημέρες με δηλωμένες ώρες.
    no_hours: οι ημέρες βγαίνουν χωρίς ώρες (π.χ. κλειστό σχολείο). Κενό κείμενο σβήνει τις σημειώσεις του διαστήματος."""
    check_month(ym)
    a = dt.date.fromisoformat(core.check_date(start, 'Από')); b = dt.date.fromisoformat(core.check_date(end or start, 'Έως'))
    if b < a:
        raise ValueError('Το «έως» είναι πριν από το «από».')
    note = ' '.join(str(note or '').split())[:160]
    n = 0
    for p in people():
        if tids and p['teacher']['id'] not in tids:
            continue
        h, rec = p['rec'].get('hours') or [0] * 5, p['rec']
        st = dt.date.fromisoformat(rec['start']) if rec.get('start') else None
        en = dt.date.fromisoformat(rec['end']) if rec.get('end') else None
        d = a
        while d <= b:
            if d.isoformat().startswith(ym) and d.weekday() < 5 and float(h[d.weekday()] or 0) and \
                    not ((st and d < st) or (en and d > en)):
                set_mark(ym, p['teacher']['id'], d.isoformat(), '', '0' if (note and no_hours) else None, note)
                n += 1
            d += dt.timedelta(days=1)
    return n


def _leaves_in(tid, first, last):
    out = {}
    for sy in {core.school_year_of(first.isoformat()), core.school_year_of(last.isoformat())}:
        for e in leaves.load(sy)['entries']:
            if e.get('teacher_id') != tid:
                continue
            a, b = dt.date.fromisoformat(e['from']), dt.date.fromisoformat(e['to'])
            label = next((t['label'] for t in leaves.TYPES if t['id'] == e.get('type')), 'Άδεια')
            d = max(a, first)
            while d <= min(b, last):
                out[d] = upper(label); d += dt.timedelta(days=1)
    return out


def people():
    """Οι αναπληρωτές που χρειάζονται παρουσιολόγιο: έχουν πρόγραμμα με ρυθμισμένο είδος παρουσιολογίου."""
    d = data(); progs = {p['id']: p for p in compose.programs()}
    out = []
    for t in core.teachers():
        if t.get('active') is False or t.get('relation', 'μόνιμος') == 'μόνιμος':
            continue
        pid = t.get('program') or ''
        if pid in d['programs'] and pid in progs:
            out.append({'teacher': t, 'program': progs[pid], 'cfg': d['programs'][pid],
                        'rec': d['teachers'].get(t['id']) or {'afm': '', 'hours': [0] * 5, 'start': '', 'end': ''}})
    return sorted(out, key=lambda x: (x['cfg']['kind'], x['teacher']['name']))


def sheet(ym, person, school=None):
    """Οι γραμμές ενός παρουσιολογίου για τον μήνα."""
    check_month(ym)
    y, m = int(ym[:4]), int(ym[5:])
    first = dt.date(y, m, 1); last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))
    school = school or core.school()
    t, rec, cfg = person['teacher'], person['rec'], person['cfg']
    local = [x for x in str(school.get('local_holidays') or '').splitlines()]
    hol = leaves.holidays(y, local)
    official = leaves.holidays(y)
    texts = notes()
    lv = _leaves_in(t['id'], first, last)
    mk = marks(ym).get(t['id'], {})
    start = dt.date.fromisoformat(rec['start']) if rec.get('start') else None
    end = dt.date.fromisoformat(rec['end']) if rec.get('end') else None
    rows = []
    d = first
    while d <= last:
        wd = d.weekday(); iso = d.isoformat()
        r = {'date': iso, 'day': DAYS[wd], 'dmy': d.strftime('%d/%m/%Y'), 'hours': '', 'reason': '', 'note': '',
             'off': wd >= 5, 'holiday': '', 'mark': iso in mk}
        serving = wd < 5 and not ((start and d < start) or (end and d > end))
        h = (rec.get('hours') or [0] * 5)[wd] if wd < 5 else 0
        if wd < 5 and d in hol:
            # Οδηγίες ΕΣΠΑ: χωρίς ώρες· το κείμενο μόνο στις ημέρες που ο αναπληρωτής έχει δηλωμένες ώρες. Δεν γκριζάρεται.
            r['holiday'] = hol[d]
            key = hol[d] if d in official and official[d] == hol[d] else 'local'
            if serving and d in lv:
                r['reason'] = lv[d]                     # μακροχρόνιες άδειες Διεύθυνσης: συνεχίζονται και στις διακοπές
            elif serving and h:
                r['note'] = texts.get(key) or upper(hol[d])
        elif serving:
            if d in lv:
                r['reason'] = lv[d]
            elif h:
                r['hours'] = str(h)
        if iso in mk:                                   # σημειώσεις του χρήστη: υπερισχύουν
            x = mk[iso]
            if x.get('reason'):
                r['reason'] = x['reason']; r['hours'] = ''
            if x.get('hours') not in (None, ''):
                r['hours'] = '' if str(x['hours']).strip() in ('0', '-') else x['hours']
            if x.get('note'):
                r['note'] = x['note']
        rows.append(r); d += dt.timedelta(days=1)
    k = KINDS[cfg['kind']]
    total = sum(float(r['hours']) for r in rows if r['hours'] not in ('', None) and re.fullmatch(r'[\d.]+', str(r['hours'])))
    return {'ym': ym, 'year': y, 'month': MONTHS[m - 1], 'teacher': t['name'], 'gender': t.get('gender', ''),
            'klados': t.get('klados', ''), 'afm': rec.get('afm', ''), 'kind': cfg['kind'], 'hours_title': k['hours'],
            'praxi': cfg.get('praxi') or k['praxi'].format(sy=core.school_year_of(first.isoformat())),
            'foreas': cfg.get('foreas') or ('%s: %s' % (k['foreas'], school.get('directorate') or '')),
            'program_id': person['program']['id'], 'has_logo': bool(person['program'].get('logo')),
            'rows': rows, 'total': int(total) if total == int(total) else total,
            'missing': [x for x, ok in (('ΑΦΜ', rec.get('afm')), ('ώρες ανά ημέρα', any(rec.get('hours') or [])),
                                        ('κωδικός σχολείου', school.get('code'))) if not ok]}


def month_state(ym):
    school = core.school()
    d = data()
    return {'ym': check_month(ym), 'kinds': {k: v['label'] for k, v in KINDS.items()},
            'programs': [{'id': p['id'], 'name': p['name'], 'year': p.get('year', ''), **(d['programs'].get(p['id']) or {'kind': ''}),
                          'default_praxi': ''} for p in compose.programs() if p.get('active', True) is not False],
            'defaults': {k: {'praxi': v['praxi'].format(sy=core.school_year_of(ym + '-01')),
                             'foreas': '%s: %s' % (v['foreas'], school.get('directorate') or '')} for k, v in KINDS.items()},
            'people': [{'id': p['teacher']['id'], 'name': p['teacher']['name'], 'program': p['program']['name'],
                        'rec': p['rec'], 'sheet': sheet(ym, p, school)} for p in people()],
            'recs': d['teachers'], 'notes': notes(), 'note_keys': [{'key': k, 'label': l, 'default': df} for k, l, df in NOTE_KEYS]}


def _e(s):
    return str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def pdf_name(teacher, month):
    """Όνομα αρχείου που ζητά η Διεύθυνση: «ΠΑΠΑΔΟΠΟΥΛΟΣ Δ.- ΑΠΟΥΣΙΟΛΟΓΙΟ ΟΚΤΩΒΡΙΟΥ» (επώνυμο πρώτο στο όνομα)."""
    w = upper(teacher).split()
    if not w:
        return 'ΑΠΟΥΣΙΟΛΟΓΙΟ ' + re.sub('Σ$', 'Υ', month)
    return '%s%s- ΑΠΟΥΣΙΟΛΟΓΙΟ %s' % (w[0], (' ' + w[1][0] + '.') if len(w) > 1 else '', re.sub('Σ$', 'Υ', month))


def print_html(ym, tid='', token=''):
    """Σελίδες A4 (μία ανά αναπληρωτή) για εκτύπωση ή αποθήκευση σε PDF από τον browser."""
    school = core.school()
    ps = [p for p in people() if not tid or p['teacher']['id'] == tid]
    if not ps:
        raise ValueError('Δεν υπάρχουν αναπληρωτές με παρουσιολόγιο ΕΣΠΑ.')
    director = school.get('director_formal') or school.get('director') or ''
    pages = []
    for p in ps:
        s = sheet(ym, p, school)
        f = s['gender'] == 'f'
        who = ('Η αναπληρώτρια ΕΕΠ/ΕΒΠ' if f else 'Ο αναπληρωτής ΕΕΠ/ΕΒΠ') if s['kind'] == 'edy' else \
              ('Η αναπληρώτρια εκπαιδευτικός' if f else 'Ο αναπληρωτής εκπαιδευτικός')
        cert = ('Βεβαιώνεται ότι οι ημέρες & οι ώρες απασχόλησης στη σχολική μονάδα είναι σύμφωνες με την Απόφαση Τοποθέτησης-Διάθεσης '
                'του/της αναπληρωτή/τριας ΕΕΠ. Επίσης, δηλώνεται υπεύθυνα ότι η στήλη ΩΡΕΣ ΥΠΟΣΤΗΡΙΚΤΙΚΟΥ ΕΡΓΟΥ είναι σύμφωνη με τη '
                'βεβαίωση υποχρεωτικού ωραρίου υποστηρικτικού έργου του ΕΕΠ.') if s['kind'] == 'edy' else \
               ('Βεβαιώνεται ότι οι ημέρες & οι ώρες απασχόλησης στη σχολική μονάδα είναι σύμφωνες με την Απόφαση Τοποθέτησης-Διάθεσης '
                'του/της αναπληρωτή/τριας εκπ/κού. Επίσης, δηλώνεται υπεύθυνα ότι η στήλη ΩΡΟΛΟΓΙΟ ΠΡΟΓΡΑΜΜΑ είναι σύμφωνη με το '
                'εγκεκριμένο ωρολόγιο πρόγραμμα του σχολείου.')
        rows = ''.join('<tr class="%s"><td>%s</td><td>%s</td><td class="c">%s</td><td>%s</td><td>%s</td></tr>' % (
            'off' if r['off'] else '', r['day'], r['dmy'], _e(r['hours']), _e(r['reason']), _e(r['note'])) for r in s['rows'])
        logo = ('<img class="logo" src="/api/programs/logo?t=%s&id=%s" alt="">' % (token, s['program_id'])) if s['has_logo'] else ''
        pages.append('''<section class="page">
<table class="head"><tr><td colspan="4" class="praxi">Πράξη: %(praxi)s</td></tr>
<tr><td colspan="2">%(foreas)s</td><td>Σχολείο: <b>%(school)s</b></td><td>Κωδικός Σχολείου: <b>%(code)s</b></td></tr>
<tr><td colspan="2">Ταχ. Δ/νση Σχολείου: <b>%(addr)s</b></td><td>Τηλ. Σχολείου: <b>%(tel)s</b>%(fax)s</td><td>e-mail: <b>%(mail)s</b></td></tr>
<tr><td colspan="4">Ονοματεπώνυμο Διευθυντή του Σχολείου: <b>%(dir)s</b></td></tr>
<tr><td colspan="2">Ονοματεπώνυμο αναπληρωτή/τριας: <b>%(name)s</b></td><td>Ειδικότητα: <b>%(klados)s</b></td><td>ΑΦΜ: <b>%(afm)s</b></td></tr>
<tr><td colspan="2"><b>ΕΤΟΣ : %(year)s</b></td><td colspan="2"><b>ΜΗΝΑΣ: %(month)s</b></td></tr></table>
<table class="days"><thead><tr><th class="y" style="width:9%%">ΗΜΕΡΑ</th><th class="y" style="width:15%%">ΗΜΕΡΟΜΗΝΙΑ</th><th class="y" style="width:15%%">%(htitle)s</th>
<th class="y" style="width:33%%">ΑΙΤΙΟΛΟΓΙΑ<br><small>(ΕΙΔΟΣ ΑΔΕΙΑΣ / ΑΠΕΡΓΙΑ / ΣΤΑΣΗ ΕΡΓΑΣΙΑΣ / ΑΠΟΥΣΙΑ)</small></th><th class="g">ΔΙΕΥΚΡΙΝΙΣΕΙΣ</th></tr></thead>
<tbody>%(rows)s</tbody></table>
<table class="sign"><tr><td>%(who)s<br><small>(Υπογραφή)</small><div class="nm"><b>%(name)s</b></div></td>
<td>%(cert)s<br><b>Ο ΔΙΕΥΘΥΝΤΗΣ</b><div class="sp"></div><div class="nm"><b>%(dir)s</b></div></td></tr></table>%(logo)s</section>''' % {
            'praxi': _e(s['praxi']), 'foreas': re.sub(r'^([^:]*:)(.*)$', r'\1<b>\2</b>', _e(s['foreas'])), 'school': _e(upper(school.get('name'))), 'code': _e(school.get('code')),
            'addr': _e(upper(school.get('address'))), 'tel': _e(school.get('phone')),
            'fax': (' · FAX: <b>' + _e(school.get('fax')) + '</b>') if school.get('fax') else '', 'mail': _e(school.get('email')),
            'dir': _e(upper(director)), 'name': _e(upper(s['teacher'])), 'klados': _e(s['klados']), 'afm': _e(s['afm']),
            'year': s['year'], 'month': s['month'], 'htitle': s['hours_title'], 'rows': rows, 'who': who, 'cert': cert, 'logo': logo})
    return '''<!doctype html><html lang="el"><meta charset="utf-8"><title>%s</title><style>
@page{size:A4 portrait;margin:0}
body{margin:0;font:10.5px/1.25 Arial,Helvetica,sans-serif;color:#000;background:#e9ecea;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.page{background:#fff;width:190mm;margin:10px auto;padding:6mm;box-sizing:border-box;break-after:page;position:relative}
table{border-collapse:collapse;width:100%%}td,th{border:1px solid #000;padding:2px 4px;vertical-align:middle}
.head td{font-size:10px}.praxi{text-align:center;font-weight:bold}
.days{margin-top:4px}.days th{font-size:9.5px;background:#f2f2f2}.days th.y{background:#ffff00}.days th.g{background:#98fb98}body.bw .days th.y,body.bw .days th.g{background:#f2f2f2}body.bw .logo{filter:grayscale(1)}.days td{height:15px}.days td.c{text-align:center}
.days td:nth-child(1),.days td:nth-child(2){text-align:center}
tr.off td{background:#d9d9d9}
.sign{margin-top:6px}.sign td{position:relative;padding-bottom:22px !important;width:50%%;vertical-align:top;text-align:center;font-size:10px;padding:6px}.sp{height:34px}.nm{position:absolute;left:0;right:0;bottom:6px;text-align:center}
.logo{display:block;max-width:100%%;max-height:22mm;margin:6px auto 0}
.bar{position:sticky;top:0;background:#1F4A4D;color:#fff;padding:8px 14px;font:14px Arial;display:flex;gap:12px;align-items:center}
.bar button{font:inherit;padding:4px 12px;cursor:pointer}
@media print{body{background:#fff}.bar{display:none}.page{margin:0;width:210mm;padding:10mm 10mm 8mm;height:296mm;overflow:hidden}}
</style><div class="bar"><b>Παρουσιολόγια ΕΣΠΑ · %s</b><span>Εκτύπωση ή «Αποθήκευση ως PDF» από το παράθυρο εκτύπωσης.</span>
<button id="bw" onclick="tog()">Ασπρόμαυρη</button><button onclick="print()">Εκτύπωση</button></div>%s<script>
function tog(){var b=document.body.classList.toggle('bw');document.getElementById('bw').textContent=b?'Έγχρωμη':'Ασπρόμαυρη';try{localStorage.setItem('espa_bw',b?'1':'')}catch(e){}}
try{if(localStorage.getItem('espa_bw'))tog()}catch(e){}</script></html>''' % (_e(pdf_name(ps[0]['teacher']['name'], MONTHS[int(ym[5:]) - 1]) if tid else 'Παρουσιολόγια ΕΣΠΑ ' + ym), ym, ''.join(pages))
