"""Εισαγωγή αίτησης άδειας από το School e-Forms.

Το PDF που φτιάχνει το e-Forms (από 0.9.19) έχει μέσα του, μηχαναγνώσιμα, τα στοιχεία της αίτησης:
«SEFDATA1:<base64 JSON>:SEFEND», στο Info του αρχείου και στη 1η σελίδα. Το διαβάζουμε και από το
αρχικό PDF και από αυτό που κατεβαίνει μετά τη βεβαίωση του gov.gr (ακόμη κι αν τα αντικείμενα
έχουν συμπιεστεί σε object streams). Χωρίς βιβλιοθήκες τρίτων.
"""
import base64, binascii, hashlib, json, re, time, zlib

import core, leaves

MARK = re.compile(rb'SEFDATA1:([A-Za-z0-9+/=\s\\]+?):SEFEND')
HEX_MARK = re.compile(rb'<\s*(?:FEFF)?([0-9A-Fa-f\s]{40,})>')
STREAM = re.compile(rb'stream\r?\n(.*?)\r?\nendstream', re.S)

# Είδη του e-Forms → είδη της Γραμματείας
TYPE_MAP = {
    'regular': 'regular', 'sick': 'sick', 'sick_decl': 'sick_short', 'child_sick': 'child_sick',
    'child_school': 'school_perf', 'blood': 'blood', 'marriage': 'marriage', 'bereavement': 'death',
    'trial': 'trial', 'disability': 'disability', 'serious_illness': 'illness', 'gyn': 'gyn',
    'election': 'election', 'union': 'union', 'paternity': 'paternity', 'parental': 'parental', 'prenatal': 'prenatal',
}
DOC_KIND = {'sick': 'ιατρική γνωμάτευση', 'sick_decl': 'υπεύθυνη δήλωση'}


def _decode(b):
    b = re.sub(rb'[\s\\]', b'', b)
    return json.loads(base64.b64decode(b + b'=' * (-len(b) % 4)).decode('utf-8'))


OCT = re.compile(rb'\\([0-7]{1,3})')


def _scan(chunk):
    m = MARK.search(chunk)
    if not m and b'SEFDATA1' in chunk:                          # literal string με διαφυγές (π.χ. «:» ως \072)
        m = MARK.search(OCT.sub(lambda o: bytes([int(o.group(1), 8) & 255]), chunk))
    if m:
        return _decode(m.group(1))
    for h in HEX_MARK.finditer(chunk):                       # αν ξαναγράφτηκε ως δεκαεξαδικό string
        try:
            raw = binascii.unhexlify(re.sub(rb'\s', b'', h.group(1)))
        except (binascii.Error, ValueError):
            continue
        for txt in (raw, raw.decode('utf-16-be', 'ignore').encode('latin-1', 'ignore')):
            m = MARK.search(txt)
            if m:
                return _decode(m.group(1))
    return None


def extract(raw):
    """Τα στοιχεία της αίτησης από το PDF του e-Forms, ή None."""
    if not raw.startswith(b'%PDF'):
        raise ValueError('Το αρχείο δεν είναι PDF.')
    found = _scan(raw)
    if found is None:                                          # συμπιεσμένα αντικείμενα (π.χ. μετά το gov.gr)
        for m in STREAM.finditer(raw):
            data = m.group(1)
            for wbits in (15, -15):
                try:
                    found = _scan(zlib.decompressobj(wbits).decompress(data, 20_000_000))
                except zlib.error:
                    continue
                break
            if found is not None:
                break
    if found is not None and (not isinstance(found, dict) or found.get('app') != 'school-eforms' or not isinstance(found.get('fields'), dict)):
        return None
    return found


def signed(raw):
    """Έχει ψηφιακή υπογραφή (π.χ. βεβαίωση gov.gr);"""
    return b'/ByteRange' in raw and (b'/Sig' in raw or b'adbe.pkcs7' in raw or b'ETSI.CAdES' in raw)


def map_type(f):
    tid = TYPE_MAP.get(str(f.get('leave_type') or ''))
    if tid:
        return tid
    lab = core.fold(f.get('leave_type_label'))
    if 'εκλογικ' in lab:
        return 'election'
    if 'πενθ' in lab or 'θανατ' in lab:
        return 'death'
    return leaves.guess_type(f.get('leave_type_label') or '')


def find_teacher(surname, name):
    want = core.fold(' '.join((surname + ' ' + name).split()))
    alt = core.fold(' '.join((name + ' ' + surname).split()))
    sur = core.fold(surname)
    ts = core.teachers()
    for t in ts:
        if core.fold(t.get('name')) in (want, alt):
            return t, 'exact'
    first = core.fold(name)[:3]
    cands = [t for t in ts if core.fold(t.get('name')).split(' ')[:1] == [sur] and (not first or first in core.fold(t.get('name')))]
    if len(cands) == 1:
        return cands[0], 'likely'
    return None, ''


def _date(v):
    try:
        return core.check_date(v, 'ημερομηνία', False)
    except ValueError:
        return ''


def prepare(raw, name=''):
    """Από το PDF → προσυμπλήρωση της φόρμας «Νέα απόφαση άδειας»."""
    data = extract(raw)
    if data is None:
        raise ValueError('Το PDF δεν έχει στοιχεία του School e-Forms. Χρειάζεται αίτηση που φτιάχτηκε με το e-Forms 0.9.19 '
                         'ή νεότερο («Λήψη PDF»)· αλλιώς συμπληρώστε τη φόρμα με το χέρι.')
    f = data['fields']
    if data.get('form') not in ('teacher_leave', None) and not f.get('leave_type'):
        raise ValueError('Το PDF είναι από άλλο έντυπο του e-Forms, όχι αίτηση άδειας.')
    surname, first = ' '.join(str(f.get('surname') or '').split()), ' '.join(str(f.get('name') or '').split())
    if not surname:
        raise ValueError('Η αίτηση δεν έχει ονοματεπώνυμο.')
    teacher, how = find_teacher(surname, first)
    klados, am = ' '.join(str(f.get('branch') or '').split())[:40], ' '.join(str(f.get('registry') or '').split())[:20]
    updated = []
    if teacher and how == 'exact':                              # συμπλήρωση μόνο κενών στοιχείων
        ch = {}
        if klados and not teacher.get('klados'):
            ch['klados'] = klados
        if am and not teacher.get('am') and teacher.get('relation', 'μόνιμος') == 'μόνιμος':
            ch['am'] = am
        if ch:
            teacher = core.save_teacher({**teacher, **ch})
            updated = list(ch)
    tid = map_type(f)
    start, end = _date(f.get('from')), _date(f.get('to'))
    form = {'teacher_id': teacher['id'] if teacher else '', 'type': tid or '', 'from': start, 'to': end or start,
            'req_date': _date(f.get('date')), 'extra': {}}
    t = leaves.BY_ID.get(tid or '')
    if t and t.get('single'):
        form['to'] = start
    if tid in ('sick', 'sick_short') and f.get('leave_type') in DOC_KIND:
        form['extra']['doc_kind'] = DOC_KIND[f['leave_type']]
    try:
        days = int(str(f.get('days') or '0'))
    except ValueError:
        days = 0
    if days and start:
        auto = leaves.count_days(start, form['to'] or start, t['count'] if t else 'work',
                                 [x for x in str(core.school().get('local_holidays') or '').splitlines() if x.strip()])[0]
        if auto != days:
            form['days'] = days                                 # κρατάμε ό,τι ζήτησε· η φόρμα δείχνει τη διαφορά
    h = hashlib.sha1(raw).hexdigest()[:12]
    d = core.machine_dir() / 'adeies' / 'aitiseis'
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob('*.pdf'):                                 # αιτήσεις που φορτώθηκαν αλλά δεν αποθηκεύτηκαν
        try:
            if time.time() - old.stat().st_mtime > 2 * 86400:
                old.unlink()
        except OSError:
            pass
    (d / (h + '.pdf')).write_bytes(raw)
    return {'form': form, 'pdf': h, 'signed': signed(raw), 'made': data.get('made', ''), 'school': data.get('school', ''),
            'person': {'surname': surname, 'name': first, 'father': ' '.join(str(f.get('father') or '').split()), 'klados': klados, 'am': am},
            'teacher_match': how, 'teacher_updated': updated,
            'type_label': f.get('leave_type_label') or f.get('leave_type') or '', 'type_ok': bool(tid),
            'requested_days': days, 'attachments': [str(x)[:200] for x in (f.get('attachments') or [])][:12],
            'att_other': str(f.get('att_other') or '')[:300]}


def pdf_path(h):
    if not re.fullmatch(r'[0-9a-f]{12}', str(h or '')):
        return None
    p = core.machine_dir() / 'adeies' / 'aitiseis' / (h + '.pdf')
    return p if p.exists() else None
