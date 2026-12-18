"""Εισερχόμενα προς έγκριση: αιτήσεις αδειών από το email του σχολείου (IMAP).

Η εφαρμογή διαβάζει το γραμματοκιβώτιο μόνο για ανάγνωση (EXAMINE + BODY.PEEK): δεν σβήνει, δεν μετακινεί
και δεν σημαδεύει μηνύματα ως αναγνωσμένα. Κρατά μόνο όσα μηνύματα έχουν συνημμένο PDF του School e-Forms
με αίτηση άδειας. Ο κωδικός φυλάγεται κρυπτογραφημένος με τον λογαριασμό των Windows (DPAPI), μόνο σε αυτόν
τον υπολογιστή (όχι στον κοινό φάκελο).
"""
import base64
import ctypes
import email
import email.policy
import hashlib
import imaplib
import os
import re
import socket
import threading
import time
from datetime import date, timedelta
from email.header import decode_header, make_header

import core, eforms, store

INBOX_FILE = 'eiserxomena.json'
DEFAULTS = {'mail_on': False, 'mail_host': 'mail.sch.gr', 'mail_port': 993, 'mail_user': '', 'mail_days': 30}
SUBJECT_MARK = '[e-Έντυπα]'
# Έντυπα γονέων που διαβάζει η Γραμματεία (e-Forms 0.9.21+) και τα πεδία που κρατιούνται (όχι ΑΔΤ, όχι στοιχεία υγείας)
PARENT_FORMS = {'allday': 'Εγγραφή στο Ολοήμερο', 'allday_update': 'Επικαιροποίηση Ολοημέρου',
                'participation': 'Δήλωση συμμετοχής σε δράση', 'trip_multi': 'Δήλωση συμμετοχής σε πολυήμερη εκδρομή'}
PARENT_FIELDS = {'student', 'student_gender', 'student_gender_label', 'class', 'class_label', 'section', 'section_label', 'surname', 'name',
                 'tel', 'date', 'leave_time', 'leave_time_label', 'street', 'no', 'city', 'tk', 'kids', 'p_name', 'drasi', 'drasi_label', 'activity',
                 'activity_date', 'activity_date_to', 'activity_place', 'consent'} | {'zone_%d%s' % (i, s) for i in range(6) for s in ('', '_label')} \
    | {'c%d_%s' % (i, k) for i in range(1, 5) for k in ('name', 'class', 'class_label', 'time', 'pick')}
# Ανάληψη υπηρεσίας εκπαιδευτικών (e-Forms 0.9.23+): μόνο όσα χρειάζονται (όχι ΑΔΤ, διεύθυνση, τηλέφωνα)
TAKEOVER_FORMS = {'takeover_perm': 'Ανάληψη υπηρεσίας (μόνιμος)', 'takeover_sub': 'Πράξη ανάληψης υπηρεσίας (αναπληρωτής)'}
TAKEOVER_FIELDS = {'surname', 'name', 'fullname', 'branch', 'organic', 'registry', 'role', 'role_label', 'date', 'act', 'act_date', 'ada'}
LOCK = threading.Lock()
STATUS = {'checking': False, 'last': '', 'error': '', 'found': 0}


# ---------------------------------------------------------------- κωδικός (DPAPI)
class _Blob(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect):
    if os.name != 'nt':
        if os.environ.get('GRAMMATEIA_TEST_PLAIN_KEY'):            # μόνο για τις δοκιμές εκτός Windows
            return data
        raise OSError('Η αποθήκευση του κωδικού γίνεται μόνο στα Windows.')
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x01, ctypes.byref(out)):   # 0x01: χωρίς παράθυρο
        raise OSError('Δεν ήταν δυνατή η κρυπτογράφηση του κωδικού στα Windows.')
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def key_path():
    return core.ROOT / 'data' / 'mail.key'                         # τοπικά, όχι στον κοινό φάκελο


def save_password(pw):
    p = key_path(); p.parent.mkdir(parents=True, exist_ok=True)
    if not pw:
        try:
            p.unlink()
        except OSError:
            pass
        return
    p.write_bytes(base64.b64encode(_dpapi(pw.encode('utf-8'), True)))


def password():
    try:
        return _dpapi(base64.b64decode(key_path().read_bytes()), False).decode('utf-8')
    except (OSError, ValueError):
        return ''


def has_password():
    return key_path().exists()


# ---------------------------------------------------------------- ρυθμίσεις
def config():
    s = store.read(core.settings_path(), {}) or {}
    c = {k: s.get(k, v) for k, v in DEFAULTS.items()}
    c['mail_port'] = int(c['mail_port'] or 993)
    return c


def save_config(req):
    c = config()
    host = ' '.join(str(req.get('host', c['mail_host']) or '').split())[:120]
    user = ' '.join(str(req.get('user', c['mail_user']) or '').split())[:120]
    if not re.fullmatch(r'[A-Za-z0-9.-]+', host or ''):
        raise ValueError('Γράψτε τον διακομιστή, π.χ. mail.sch.gr.')
    try:
        port = int(req.get('port', c['mail_port']) or 993)
    except (TypeError, ValueError):
        raise ValueError('Η θύρα είναι αριθμός, π.χ. 993.')
    if not 1 <= port <= 65535:
        raise ValueError('Η θύρα είναι αριθμός, π.χ. 993.')
    if req.get('on') and not user:
        raise ValueError('Γράψτε το όνομα χρήστη του email (π.χ. 22dimrodi).')
    if 'password' in req and req['password'] is not None:
        save_password(str(req['password']))
    if req.get('on') and not has_password():
        raise ValueError('Γράψτε τον κωδικό του email.')
    core.save_settings(mail_on=bool(req.get('on')), mail_host=host, mail_port=port, mail_user=user)
    return config()


# ---------------------------------------------------------------- αποθήκη εισερχομένων
def path():
    return core.machine_dir() / INBOX_FILE


def pdf_dir():
    return core.machine_dir() / 'eiserxomena'


def items():
    """Όλες οι εγγραφές, μαζί με τα «σβησμένα» (μόνο κωδικός, για να μην ξαναφέρνει ο έλεγχος το ίδιο μήνυμα)."""
    return store.read(path(), {'items': []}).get('items', [])


def visible():
    return [x for x in items() if x.get('status') != 'deleted']


def counts():
    it = visible()
    return {'new': sum(1 for x in it if x.get('status') == 'new'), 'all': len(it)}


def _dec(v):
    try:
        return str(make_header(decode_header(v or '')))
    except Exception:
        return str(v or '')


def _body_line(text, label):
    m = re.search(r'^\s*' + re.escape(label) + r'\s*:\s*(.+)$', text or '', re.M)
    return m.group(1).strip() if m else ''


def klados_of(branch):
    """«ΠΕ70 – Δασκάλων» → «ΠΕ70»· αλλιώς ό,τι γράφτηκε, χωρίς κενά."""
    b = ' '.join(str(branch or '').split())
    m = re.search(r'\b(ΠΕ|ΤΕ|ΔΕ|ΥΕ|PE|TE|DE)\s*(\d{2,3}(?:\.\d{1,2})?)', b.upper())
    if m:
        return {'PE': 'ΠΕ', 'TE': 'ΤΕ', 'DE': 'ΔΕ'}.get(m.group(1), m.group(1)) + m.group(2)
    return b.split(' – ')[0].split(' - ')[0].replace(' ', '').upper()[:20]


def parse_message(raw):
    """Ένα μήνυμα (bytes) → στοιχεία αίτησης άδειας, ή None αν δεν είναι αίτηση άδειας του e-Forms."""
    m = email.message_from_bytes(raw, policy=email.policy.default)
    subject = _dec(m.get('Subject'))
    text = ''
    pdf = None
    for part in m.walk():
        if part.is_multipart():
            continue
        ct, fn = part.get_content_type(), part.get_filename() or ''
        if ct == 'text/plain' and not text:
            try:
                text = part.get_content()
            except Exception:
                text = ''
        elif (ct == 'application/pdf' or fn.lower().endswith('.pdf')) and pdf is None:
            data = part.get_payload(decode=True) or b''
            if data[:5] == b'%PDF-':
                pdf = (fn or 'aitisi.pdf', data)
    if not pdf:
        return None
    try:
        data = eforms.extract(pdf[1])
    except ValueError:
        return None
    if not data:
        return None
    f = data['fields']
    mid = (m.get('Message-ID') or '').strip() or hashlib.sha1(raw).hexdigest()
    code = _body_line(text, 'Κωδικός αποστολής') or (re.search(r'EF-[0-9]{4}-[A-Z0-9]{4}', subject) or [''])[0]
    base = {'id': hashlib.sha1(mid.encode('utf-8', 'replace')).hexdigest()[:16], 'code': code[:40], 'subject': subject[:300],
            'received': _body_line(text, 'Ημερομηνία παραλαβής')[:40] or _dec(m.get('Date'))[:60],
            'sender': (_body_line(text, 'Αποστολέας') or '')[:120], 'sender_email': (_body_line(text, 'Email αποστολέα') or '')[:200],
            'signed': eforms.signed(pdf[1]), 'pdf_name': pdf[0][:120], '_pdf': pdf[1]}
    base_form = str(data.get('base') or data.get('form') or '')
    if base_form.startswith('takeover_sub'):                      # και αντίγραφα του εντύπου (π.χ. takeover_sub_plain)
        base_form = 'takeover_sub'
    if base_form in TAKEOVER_FORMS:
        keep = {k: ' '.join(str(v).split())[:160] for k, v in f.items() if k in TAKEOVER_FIELDS and isinstance(v, (str, int, float))}
        who = keep.get('fullname') or ' '.join(x for x in (keep.get('surname'), keep.get('name')) if x)
        if not who:
            return None
        return {**base, 'form': base_form, 'type_label': TAKEOVER_FORMS[base_form], 'person': who[:160],
                'klados': klados_of(keep.get('branch'))[:40], 'from': keep.get('date', '')[:10], 'to': '', 'days': '', 'data': keep}
    if data.get('form') in PARENT_FORMS:
        keep = {k: ' '.join(str(v).split())[:160] for k, v in f.items() if k in PARENT_FIELDS and isinstance(v, (str, int, float))}
        if not (keep.get('student') or keep.get('c1_name')):
            return None
        who = keep.get('student') or ', '.join(keep.get('c%d_name' % i) for i in range(1, 5) if keep.get('c%d_name' % i))
        cls = ' '.join(x for x in (keep.get('class_label') or keep.get('class', ''), keep.get('section_label') or keep.get('section', '')) if x)
        return {**base, 'form': data['form'], 'type_label': PARENT_FORMS[data['form']], 'person': who[:160], 'klados': cls[:40],
                'from': '', 'to': '', 'days': '', 'data': keep}
    if data.get('form') not in ('teacher_leave', None) or not f.get('leave_type'):
        return None
    return {
        'id': hashlib.sha1(mid.encode('utf-8', 'replace')).hexdigest()[:16],
        'code': code[:40], 'subject': subject[:300],
        'received': _body_line(text, 'Ημερομηνία παραλαβής')[:40] or _dec(m.get('Date'))[:60],
        'sender': (_body_line(text, 'Αποστολέας') or '')[:120], 'sender_email': (_body_line(text, 'Email αποστολέα') or '')[:200],
        'person': ' '.join((str(f.get('surname') or '') + ' ' + str(f.get('name') or '')).split())[:120],
        'klados': ' '.join(str(f.get('branch') or '').split())[:40],
        'type_label': str(f.get('leave_type_label') or f.get('leave_type') or '')[:80],
        'from': str(f.get('from') or '')[:10], 'to': str(f.get('to') or '')[:10], 'days': str(f.get('days') or '')[:4],
        'signed': eforms.signed(pdf[1]), 'pdf_name': pdf[0][:120], '_pdf': pdf[1], 'form': 'teacher_leave',
    }


def add(parsed):
    """Προσθέτει ένα νέο εισερχόμενο (αν δεν υπάρχει ήδη). → True αν προστέθηκε."""
    raw = parsed.pop('_pdf')
    d = pdf_dir(); d.mkdir(parents=True, exist_ok=True)

    def fn(data):
        if any(x['id'] == parsed['id'] for x in data['items']):
            return False
        (d / (parsed['id'] + '.pdf')).write_bytes(raw)
        data['items'].insert(0, {**parsed, 'status': 'new', 'added': time.strftime('%Y-%m-%d %H:%M'), 'entry_id': ''})
        return True
    return store.update(path(), fn, {'items': []})[1]


def set_status(iid, status, entry_id=''):
    if status not in ('new', 'done', 'dismissed'):
        raise ValueError('Άγνωστη κατάσταση.')

    def fn(data):
        for x in data['items']:
            if x['id'] == iid:
                x['status'] = status
                if entry_id:
                    x['entry_id'] = entry_id
                return x
        raise ValueError('Δεν βρέθηκε το εισερχόμενο.')
    return store.update(path(), fn, {'items': []})[1]


def forget(iid):
    """Σβήνει από την εφαρμογή τα στοιχεία και το PDF μιας αίτησης. Το email μένει ανέγγιχτο.
    Κρατά μόνο τον κωδικό (χωρίς όνομα ή άλλο στοιχείο), ώστε ο επόμενος έλεγχος να μην τη φέρει ξανά."""
    if not re.fullmatch(r'[0-9a-f]{16}', str(iid or '')):
        raise ValueError('Δεν βρέθηκε το εισερχόμενο.')

    def fn(data):
        for i, x in enumerate(data['items']):
            if x['id'] == iid:
                data['items'][i] = {'id': iid, 'status': 'deleted'}
                return True
        raise ValueError('Δεν βρέθηκε το εισερχόμενο.')
    store.update(path(), fn, {'items': []})
    try:
        (pdf_dir() / (iid + '.pdf')).unlink()
    except OSError:
        pass


def tidy():
    """Αιτήσεις με απόφαση (από παλιότερες εκδόσεις) και ορφανά PDF φεύγουν· μένει μόνο ο κωδικός."""
    for x in items():
        if x.get('status') == 'done':
            forget(x['id'])
    keep = {x['id'] for x in items() if x.get('status') != 'deleted'}
    if pdf_dir().is_dir():
        for f in pdf_dir().glob('*.pdf'):
            if f.stem not in keep:
                try:
                    f.unlink()
                except OSError:
                    pass


def item_pdf(iid):
    if not re.fullmatch(r'[0-9a-f]{16}', str(iid or '')):
        return None
    p = pdf_dir() / (iid + '.pdf')
    return p if p.exists() else None


def take(iid):
    """Η αίτηση → προσυμπλήρωση της «Νέας απόφασης άδειας» (όπως όταν σύρεται το PDF)."""
    p = item_pdf(iid)
    if not p:
        raise ValueError('Δεν βρέθηκε το PDF της αίτησης.')
    r = eforms.prepare(p.read_bytes(), p.name)
    r['inbox_id'] = iid
    return r


# ---------------------------------------------------------------- έλεγχος του γραμματοκιβωτίου
def _imap(c, pw, timeout=30):
    conn = imaplib.IMAP4_SSL(c['mail_host'], c['mail_port'], timeout=timeout)
    conn.login(c['mail_user'], pw)
    return conn


def check(connect=None):
    """Κοιτάζει τα πρόσφατα μηνύματα και προσθέτει τις νέες αιτήσεις. → {'found': νέα, 'seen': ελεγμένα}."""
    c = config()
    if not c['mail_user'] or not has_password():
        raise ValueError('Ρυθμίστε πρώτα το email του σχολείου (διακομιστής, όνομα χρήστη, κωδικός).')
    if not LOCK.acquire(blocking=False):
        return {'found': 0, 'seen': 0, 'busy': True}
    STATUS['checking'] = True
    try:
        pw = password()
        if not pw:
            raise ValueError('Ο κωδικός του email δεν διαβάζεται σε αυτόν τον υπολογιστή· γράψτε τον ξανά.')
        try:
            conn = (connect or _imap)(c, pw)
        except imaplib.IMAP4.error:
            raise ValueError('Ο διακομιστής δεν δέχτηκε το όνομα χρήστη ή τον κωδικό.')
        except (OSError, socket.timeout) as ex:
            raise ValueError('Δεν ήταν δυνατή η σύνδεση με τον διακομιστή ' + c['mail_host'] + ' (' + str(ex)[:80] + ').')
        found = seen = 0
        known = {x['id'] for x in items()}
        try:
            conn.select('INBOX', readonly=True)                  # EXAMINE: τίποτα δεν αλλάζει στο γραμματοκιβώτιο
            months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            d = date.today() - timedelta(days=int(c['mail_days'] or 30))
            since = '%02d-%s-%d' % (d.day, months[d.month - 1], d.year)        # χωρίς locale
            typ, data = conn.search(None, 'SINCE', since)
            nums = (data[0] or b'').split() if typ == 'OK' else []
            for n in nums[-400:]:
                typ, hd = conn.fetch(n, '(BODY.PEEK[HEADER.FIELDS (SUBJECT MESSAGE-ID)])')
                if typ != 'OK' or not hd or not isinstance(hd[0], tuple):
                    continue
                h = email.message_from_bytes(hd[0][1], policy=email.policy.default)
                subject = _dec(h.get('Subject'))
                low = subject.lower()
                if SUBJECT_MARK not in subject or not any(w in low for w in ('άδει', 'ολοήμερ', 'συμμετοχ', 'εκδρομ', 'ανάληψ')):
                    continue
                mid = (h.get('Message-ID') or '').strip()
                if mid and hashlib.sha1(mid.encode('utf-8', 'replace')).hexdigest()[:16] in known:
                    continue
                seen += 1
                typ, body = conn.fetch(n, '(BODY.PEEK[])')
                if typ != 'OK' or not body or not isinstance(body[0], tuple):
                    continue
                p = parse_message(body[0][1])
                if p and add(p):
                    found += 1
                    if p.get('form') in ('participation', 'trip_multi'):           # δηλώσεις συμμετοχής: κατευθείαν στο βιβλίο
                        try:
                            import symmetoxes
                            symmetoxes.register(p)
                            set_status(p['id'], 'done')
                        except Exception:
                            pass
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        STATUS.update(last=time.strftime('%d/%m %H:%M'), error='', found=found)
        return {'found': found, 'seen': seen}
    except ValueError as ex:
        STATUS.update(last=time.strftime('%d/%m %H:%M'), error=str(ex))
        raise
    finally:
        STATUS['checking'] = False
        LOCK.release()


def poller(every=600, allowed=lambda: True):
    """Νήμα: έλεγχος κάθε 10 λεπτά, όταν είναι ενεργό και επιτρέπεται σε αυτόν τον υπολογιστή."""
    time.sleep(20)
    while True:
        try:
            if config()['mail_on'] and allowed() and not core.test_mode():
                check()
        except Exception:
            pass
        time.sleep(every)
