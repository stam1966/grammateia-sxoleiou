"""Συμπλήρωση των υποδειγμάτων Word (αποφάσεις αδειών) χωρίς βιβλιοθήκες τρίτων.

Το υπόδειγμα μένει όπως είναι (κεφαλίδα, έμβλημα, σχετικά, υπογραφή, ΚΟΙΝ). Αλλάζουν μόνο:
  • η ημερομηνία και ο «Αριθμ. Πρωτ.» της κεφαλίδας,
  • οι παράγραφοι που έχουν κενά («……», πεδία ημερομηνίας του Word): ξαναγράφονται ολόκληρες
    με το κείμενο του είδους άδειας, με τη μορφοποίηση της παραγράφου.
Οι παράγραφοι αναγνωρίζονται από το κείμενό τους (π.χ. «Χορηγούμε», «αίτηση», «ιατρική γνωμάτευση»)."""
import html, io, re, zipfile
import core, leaves

DOC = 'word/document.xml'
PLACEHOLDER_DATE = 'Κάντε κλικ ή πατήστε για να εισαγάγετε ημερομηνία.'
P_RE = re.compile(r'<w:p(?=[ >])(?:(?!<w:p[ >]).)*?</w:p>', re.S)
T_RE = re.compile(r'<w:t(?: [^>]*)?>([^<]*)</w:t>')
GAP = re.compile(r'…|\.{3,}|\[…\]|\[\.\.\]|' + re.escape(PLACEHOLDER_DATE) + r'|πρωτ\.\s{4,}')

ROLES = [  # (ρόλος, λέξεις-κλειδιά): η σειρά μετράει
    ('grant', ('Χορηγούμε',)), ('medical', ('ιατρική γνωμάτευση',)), ('death_cert', ('ληξιαρχική πράξη θανάτου',)),
    ('decl', ('υπεύθυνη δήλωση (εφόσον',)), ('blood_cert', ('αιμοδοσίας του',)), ('kepa', ('Κ.ΕΠ.Α', 'ΚΕΠΑ', 'Κ.Ε.Π.Α')),
    ('approval', ('έγκριση της',)), ('school_cert', ('βεβαίωση του',)), ('child_cert', ('ιατρική βεβαίωση',)), ('request', ('αίτηση',)),
]


def text_of(p):
    return html.unescape(''.join(T_RE.findall(p)))


def role_of(text):
    s = text.strip()
    if 'αίτηση' in s and 'γνωμάτευση' in s and s.find('αίτηση') < s.find('γνωμάτευση') and GAP.search(s):
        return 'request'                                    # «Την … αίτηση … και την ιατρική γνωμάτευση …» (αναπληρωτές)
    for role, keys in ROLES:
        if any(k in s for k in keys) and (role != 'grant' or s.startswith('Χορηγούμε') or s[:4].strip('0123456789. ').startswith('Χορ')):
            return role
    return None


def _first_rpr(p):
    """Η μορφοποίηση της πρώτης «κανονικής» λέξης της παραγράφου (όχι κενό, όχι πεδίο υποδείγματος)."""
    body = p[p.find('</w:pPr>') + 8:] if '</w:pPr>' in p else p
    for m in re.finditer(r'<w:r(?=[ >])(?:(?!</w:r>).)*</w:r>', body, re.S):
        run = m.group(0)
        t = html.unescape(''.join(T_RE.findall(run)))
        if t.strip() and not GAP.search(t) and 'rStyle' not in run:
            rp = re.search(r'<w:rPr>.*?</w:rPr>', run, re.S)
            return rp.group(0) if rp else ''
    rp = re.search(r'<w:r(?=[ >])[^>]*>\s*(<w:rPr>.*?</w:rPr>)', body, re.S)
    return re.sub(r'<w:rStyle [^>]*/>', '', rp.group(1)) if rp else ''


MARK_COLOR = re.compile(r'<w:color w:val="(?:FF0000|C00000|E00000|FF0000FF|red)"[^>]*/>|<w:highlight [^>]*/>', re.I)


def _plain(rpr):
    """Χωρίς το κόκκινο χρώμα/επισήμανση που βάζουν τα υποδείγματα στα σημεία προς συμπλήρωση."""
    return MARK_COLOR.sub('', rpr)


def rewrite(p, text):
    """Ίδια παράγραφος (ίδια μορφή), νέο κείμενο."""
    head = re.match(r'<w:p(?: [^>]*)?>', p).group(0)
    ppr = re.search(r'<w:pPr>.*?</w:pPr>|<w:pPr/>', p, re.S)
    return (head + (ppr.group(0) if ppr else '') + '<w:r>' + _plain(_first_rpr(p)) + '<w:t xml:space="preserve">'
            + html.escape(text, quote=False) + '</w:t></w:r></w:p>')


def fmt(d):
    """Μορφή των πεδίων ημερομηνίας των υποδειγμάτων: d/M/yyyy."""
    return core.date_gr(d)


def fmt_dash(d):
    return '%d-%d-%d' % core.dmy(d) if d else ''


def gen_f(n):
    """Γενική θηλυκού αριθμητικού: 3 → «τριών», 1 → «μίας», 24 → «είκοσι τεσσάρων»."""
    w = core.number_words(n, 'f').split()
    m = {'μία': 'μίας', 'τρεις': 'τριών', 'τέσσερις': 'τεσσάρων', 'δεκατρείς': 'δεκατριών', 'δεκατέσσερις': 'δεκατεσσάρων', 'χίλιες': 'χιλίων'}
    return ' '.join(m.get(x, x[:-2] + 'ων' if x.endswith('ιες') or x.endswith('ες') else x) for x in w)


def days_text(n, kind):
    unit = ('εργάσιμης ημέρας' if n == 1 else 'εργάσιμων ημερών') if kind == 'work' else ('ημέρας' if n == 1 else 'ημερών')
    return '%s (%d) %s' % (gen_f(n), n, unit)


def range_text(e):
    return 'στις ' + fmt(e['from']) if e['from'] == e['to'] else 'από ' + fmt(e['from']) + ' έως και ' + fmt(e['to'])


def texts(e, school):
    """Το κείμενο κάθε ρόλου παραγράφου για τη συγκεκριμένη άδεια."""
    t = leaves.BY_ID[e['type']]; tc = e['teacher']; x = e.get('extra') or {}
    male = tc.get('gender') == 'm'
    TOU, STON = ('του', 'στον') if male else ('της', 'στην')
    grant = t['grant'].format(DAYS=days_text(e['days'], t['count']), RANGE=range_text(e), TOU=TOU)
    am = (' με Α.Μ. ' + tc['am']) if tc.get('am') else ''
    klados = (' κλάδου ' + tc['klados']) if tc.get('klados') else ''
    school_name = school.get('name') or 'σχολείο'
    if e['req_no'] and e['req_date']:
        ref = 'αριθμ. πρωτ. %s/%s' % (e['req_no'], fmt_dash(e['req_date'])) if '/' not in e['req_no'] else 'αριθμ. πρωτ. ' + e['req_no']
    elif e['req_no']:
        ref = 'αριθμ. πρωτ. ' + e['req_no']
    else:
        ref = 'από ' + fmt(e['req_date'])
    out = {
        'grant': 'Χορηγούμε %s κ. %s, εκπαιδευτικό%s%s, που υπηρετεί στο %s, %s' % (STON, tc['acc'], klados, am, school_name, grant),
        'request': 'Την %s αίτηση %s εκπαιδευτικού κ. %s%s.' % (ref, TOU, tc['gen'], t.get('req_suffix', '')),
    }
    if 'doc_date' in x:
        out['medical'] = 'Την από %s %s.' % (fmt(x['doc_date']), x.get('doc_kind') or 'ιατρική γνωμάτευση')
    if 'deceased' in x:
        out['death_cert'] = 'Τη ληξιαρχική πράξη θανάτου %s.' % x['deceased']
        out['decl'] = ('Την από %s υπεύθυνη δήλωση (εφόσον δεν προκύπτει ο βαθμός συγγένειας).' % fmt(x['decl_date'])) if x.get('decl_date') else None
    if 'hospital' in x:
        out['blood_cert'] = 'Την από %s βεβαίωση του τμήματος αιμοδοσίας του %s.' % (fmt(x['cert_date']), x['hospital'])
    if 'kepa_no' in x:
        out['kepa'] = 'Το υπ΄ αριθμ. %s πιστοποιητικό από Κ.ΕΠ.Α.' % x['kepa_no']
    if e['type'] == 'child_sick' and x.get('cert_date'):
        no = (x.get('cert_no') or '').strip()
        out['child_cert'] = ('Την αριθμ. %s ιατρική βεβαίωση.' % (no if '/' in no else '%s/%s' % (no, fmt_dash(x['cert_date'])))) if no \
            else 'Την από %s ιατρική βεβαίωση.' % fmt(x['cert_date'])
    if 'child_school' in x:
        out['school_cert'] = 'Την από %s βεβαίωση του %s.' % (fmt(x['cert_date']), x['child_school'])
    if 'appr_body' in x:
        out['approval'] = 'Την από %s%s, έγκριση της %s, με την οποία πιστοποιείται ότι %s %s εκπ/κού κ. %s, χρήζει περιοδικής νοσηλείας.' % (
            fmt(x['appr_date']), (' με αριθμ. πρωτ.: ' + x['appr_no']) if x.get('appr_no') else '', x['appr_body'], x['patient'], TOU, tc['gen'])
    return out


# ---------------------------------------------------------------- συμπλήρωση κενών μέσα στο κείμενο του υποδείγματος
# Κρατά τη διατύπωση της Διεύθυνσης: γεμίζει μόνο τα κενά («……», «ΠΕ…», «στον/στην» κ.λπ.).
G = r'(?:\s*+(?:[.…]{2,}+|…|\[[^\]]{0,4}\]|' + re.escape(PLACEHOLDER_DATE) + r'))++'           # κτητικό: χωρίς εκθετική οπισθοδρόμηση σε μακριές τελείες (0.2.39)
GAP_ANY = re.compile(r'[.…]{3,}|…{2,}|…|\[(?:…|\.\.)\]|' + re.escape(PLACEHOLDER_DATE))


def _gender_words(t, male):
    pairs = [('στον/στην', 'στον', 'στην'), ('του/της', 'του', 'της'), ('τον/την', 'τον', 'την'), ('Ο/Η', 'Ο', 'Η'), ('ο/η', 'ο', 'η'),
             ('ενδιαφερόμενου/ης', 'ενδιαφερόμενου', 'ενδιαφερόμενης'), ('ενδιαφερόμενο/η', 'ενδιαφερόμενο', 'ενδιαφερόμενη')]
    for a, m, f in pairs:
        t = t.replace(a, m if male else f)
    t = re.sub(r'\bτ(?=[.…]*…)[.…]+(?=\s)', 'του' if male else 'της', t)               # «αίτηση τ… εκπαιδευτικού»
    t = re.sub(r'\b(του|της)(?:…|\.{2,})+', r'\1', t)                                  # «του/της…» → «της»
    t = re.sub(r'αναπληρ[.…]+(?=\s*εκπαιδευτικού)', 'αναπληρωτή' if male else 'αναπληρώτριας', t)
    t = re.sub(r'αναπληρ[.…]+(?=\s*εκπαιδευτικό)', 'αναπληρωτή' if male else 'αναπληρώτρια', t)
    return t


def fill_slots(t, role, e, school):
    """Γεμίζει τα κενά της παραγράφου «Χορηγούμε» ή «αίτηση». Επιστρέφει (κείμενο, αν έμειναν κενά)."""
    lt = leaves.BY_ID[e['type']]; tc = e['teacher']; male = tc.get('gender') == 'm'
    n, kind = e['days'], lt['count']
    t = _gender_words(t, male)
    name = tc['acc'] if role == 'grant' else tc['gen']
    school_name = school.get('name') or ''
    # αριθμός/ημερομηνία αίτησης: «Την αριθμ. πρωτ. …… αίτηση», «Την από [ημ.] αίτηση», «Την υπ’ αριθ. πρωτ. ……/……-…… αίτηση»
    if role == 'request':
        if e['req_no']:
            ref = 'αριθμ. πρωτ. %s/%s' % (e['req_no'], fmt_dash(e['req_date'])) if (e['req_date'] and '/' not in e['req_no']) else 'αριθμ. πρωτ. ' + e['req_no']
        else:
            ref = 'από ' + fmt(e['req_date'])
        t = re.sub(r'^(\s*(?:\d+\s*[.)]\s*)?Τη[ν]?\s+)(.*?)(\s*αίτηση\b)', lambda m: m.group(1) + ref + m.group(3)
                   if re.search(r'αριθ|πρωτ|από|' + G, m.group(2)) or not m.group(2).strip() else m.group(0), t, count=1)
    # όνομα
    t = re.sub(r'(κ\.)' + G, lambda m: m.group(1) + ' ' + name, t, count=1)
    t = re.sub(r'(Χορηγούμε\s+στ(?:ον|ην))' + G, lambda m: m.group(1) + ' ' + name, t, count=1)
    t = re.sub(r'(εκπαιδευτικό|εκπαιδευτικού|της|του)' + G, lambda m: m.group(1) + ' ' + name, t, count=1) if GAP_ANY.search(t.split('κλάδου')[0]) else t
    # κλάδος (και σταθερό «ΠΕ70» του υποδείγματος → ο κλάδος του εκπαιδευτικού)
    if tc.get('klados'):
        t = re.sub(r'(κλάδου\s+)ΠΕ\s*-?\s*(?:\d+(?:\.\d+)?)?(?:' + G + r')?', lambda m: m.group(1) + tc['klados'] + ' ', t, count=1)
        t = re.sub(r'ΠΕ\s*-?(?:' + G + r')', tc['klados'] + ' ', t, count=1)
    # Α.Μ.
    if tc.get('am'):
        t = re.sub(r'Α\.?\s*Μ\.?(?:' + G + r')', 'Α.Μ. ' + tc['am'], t, count=1)
    else:
        t = re.sub(r'\s*(?:με\s+)?Α\.?\s*Μ\.?(?:' + G + r')', '', t, count=1)
    # σχολείο
    if school_name:
        t = re.sub(r'(στο|του)\s+(?:' + G + r'\s*)?(?:ΔΣ\s*[-/]\s*Ν\s*/?\s*Γ|Δ\.\s*Σ\.)(?:' + G + r')\s*,*', lambda m: '%s %s, ' % (m.group(1), school_name if m.group(1) == 'στο' else (school.get('name_gen') or school_name)), t, count=1)
    # ημέρες ολογράφως και αριθμητικά: «……… (…)»
    words = days_text(n, kind).split(' (')[0]
    t = re.sub(r'(?:' + G + r')\s*\(\s*0?(?:' + G + r'|\s*)\s*\)', ' %s (%d) ' % (words, n), t, count=1)
    if n == 1:
        t = re.sub(r'εργάσιμων(\s+)ημερών', r'εργάσιμης\1ημέρας', t).replace('εργάσιμων με', 'εργάσιμης ημέρας με').replace(' ημερών', ' ημέρας')
    else:
        t = t.replace('εργάσιμων με', 'εργάσιμων ημερών με')
    t = re.sub(r'ημερ(?:[.…]+)', 'ημέρας' if n == 1 else 'ημερών', t)
    # ημερομηνίες
    one = e['from'] == e['to']
    t = re.sub(r'από' + G + r'\s*\.?\s*έως\s+και\s+(?:στις\s+)?(?:' + G + r')', 'στις %s' % fmt(e['from']) if one else 'από %s έως και %s' % (fmt(e['from']), fmt(e['to'])), t, count=1)
    t = re.sub(r'από' + G + r'(?!\s*έως)', 'στις %s' % fmt(e['from']) if one else 'από %s έως και %s' % (fmt(e['from']), fmt(e['to'])), t, count=1)
    t = re.sub(r'στις' + G, 'στις ' + fmt(e['from']), t)
    t = re.sub(r'\s{2,}', ' ', t)
    t = re.sub(r'\s+([,.])', r'\1', t)
    t = re.sub(r',(?:\s*,)+', ',', t)
    return t, bool(GAP_ANY.search(t))


# ---------------------------------------------------------------- κεφαλίδα: ημερομηνία και αριθμός πρωτοκόλλου
def fill_dates(xml, d):
    """Όλα τα πεδία ημερομηνίας του Word που έμειναν (κεφαλίδα) → η ημερομηνία της απόφασης."""
    def one(m):
        s = m.group(0)
        if '<w:date ' not in s and '<w:date>' not in s:
            return s
        s = s.replace('<w:showingPlcHdr/>', '')
        s = re.sub(r'(<w:date )w:fullDate="[^"]*"', r'\1', s)
        s = s.replace('<w:date ', '<w:date w:fullDate="%sT00:00:00Z" ' % d, 1).replace('<w:date  ', '<w:date ')
        content = s[s.find('<w:sdtContent>'):]
        content2 = re.sub(r'<w:rStyle w:val="[^"]*"/>', '', content).replace(PLACEHOLDER_DATE, fmt(d))
        return s[:s.find('<w:sdtContent>')] + content2
    return re.sub(r'<w:sdt>(?:(?!<w:sdt>).)*?</w:sdt>', one, xml, flags=re.S)


def fill_protocol(xml, number):
    """Το κελί δίπλα στο «Αριθμ. Πρωτ.:» της κεφαλίδας."""
    done = [False]

    def row(m):
        r = m.group(0)
        cells = list(re.finditer(r'<w:tc>(?:(?!<w:tc>).)*?</w:tc>', r, re.S))
        for i, c in enumerate(cells):
            if PROTO_LABEL.match(text_of(c.group(0))) and i + 1 < len(cells) and not done[0]:
                cell = cells[i + 1].group(0)
                ps = P_RE.findall(cell)
                if not ps:
                    continue
                label_rpr = _first_rpr(P_RE.findall(c.group(0))[0])
                p0 = ps[0]
                newp = rewrite(p0, number) if T_RE.search(p0) else rewrite(p0.replace('</w:p>', '<w:r>' + label_rpr + '<w:t>x</w:t></w:r></w:p>'), number)
                newcell = cell.replace(p0, newp, 1)
                for extra in ps[1:]:
                    newcell = newcell.replace(extra, rewrite(extra, ''), 1) if text_of(extra).strip() else newcell
                done[0] = True
                return r[:cells[i + 1].start()] + newcell + r[cells[i + 1].end():]
        return r
    xml = re.sub(r'<w:tr(?=[ >])(?:(?!<w:tr[ >]).)*?</w:tr>', row, xml, flags=re.S)
    return xml, done[0]


# ---------------------------------------------------------------- στοιχεία σχολείου (υποδείγματα της Διεύθυνσης με κενή κεφαλίδα)
LABELS = [  # (πεδίο Στοιχείων σχολείου, ετικέτα χωρίς την άνω-κάτω τελεία)
    ('address', re.compile(r'^(?:Ταχ\.?\s*)?(?:Δ/νση|Διεύθυνση|Διευθ\.?)$', re.I)),
    ('tk_city', re.compile(r'^Τ\.?\s*Κ\.?(?:\s*[–-]\s*Πόλη)?$', re.I)),
    ('info', re.compile(r'^Πληροφ(?:ορίες|\.)?$', re.I)),
    ('phone', re.compile(r'^Τηλ(?:έφωνο|\.)?$', re.I)),
    ('email', re.compile(r'^(?:E\s*-?\s*mail|Ηλεκτρ(?:ονικό|\.)?\s*Ταχυδρομείο)$', re.I)),
]
PROTO_LABEL = re.compile(r'^\s*Αρ(?:ιθ)?μ?\.?\s*Πρωτ\.?\s*:?\s*$')
SCHOOL_PH = re.compile(r'\(?\s*ΟΝΟΜΑ\s+ΣΧΟΛΕΙΟΥ\s*\)?\s*-*')
INTRO = re.compile(r'(?:Ο/Η|Η/Ο)\s*Διευθυντ\S*.*?έχοντας υπόψη\s*:?', re.S)
SIGN = re.compile(r'(?:Ο/Η|Η/Ο)\s*ΔΙΕΥΘΥΝΤ\S*(?:\s*ή\s*(?:Ο/Η|Η/Ο)\s*ΠΡΟΪΣΤ\S*)?', re.I)
KOIN_PH = re.compile(r'^\s*ΔΣ\s*[-/]\s*Ν\s*/?\s*Γ\s*[.…]+\s*$')
DATE_TXT = re.compile(r'\d{1,2}\s*[-/.]\s*\d{1,2}\s*[-/.]\s*\d{2,4}')


def _label(t):
    """(πεδίο, ετικέτα) αν η παράγραφος είναι «Ετικέτα:» χωρίς τιμή."""
    m = re.match(r'^\s*(.+?)\s*:\s*$', t)
    if not m:
        return None
    lab = ' '.join(m.group(1).split())
    for key, rx in LABELS:
        if rx.match(lab):
            return key
    return None


def _lead(t):
    return re.match(r'\s*', t).group(0)


def director_title(school, upper=False):
    g = core.guess_gender((school.get('director') or school.get('director_formal') or '').split()[-1:] and
                          (school.get('director') or school.get('director_formal')).split()[-1] or '')
    t = 'Η Διευθύντρια' if g == 'f' else 'Ο Διευθυντής'
    return t.upper().replace('Ή', 'Η') if upper else t


def fill_school(xml, e, school):
    """Συμπληρώνει τα στοιχεία σχολείου, την ημερομηνία και τον αριθμό πρωτοκόλλου που λείπουν από την κεφαλίδα.
    Ό,τι είναι ήδη γραμμένο στο υπόδειγμα (π.χ. τα δικά σας υποδείγματα) δεν αλλάζει."""
    warn, filled = [], set()
    name = school.get('name') or ''
    name_gen = school.get('name_gen') or name
    director = school.get('director_formal') or school.get('director') or ''
    place = school.get('place') or 'Λαμία'
    handled = set()

    # 1) ετικέτα σε κελί πίνακα με άδειο το διπλανό κελί
    def row(m):
        r = m.group(0)
        cells = list(re.finditer(r'<w:tc>(?:(?!<w:tc>).)*?</w:tc>', r, re.S))
        out, last = [], 0
        for i, c in enumerate(cells[:-1]):
            key = _label(text_of(c.group(0)))
            if key:
                for lp in P_RE.findall(c.group(0)):
                    handled.add(lp)
            nxt = cells[i + 1]
            if key and not text_of(nxt.group(0)).strip() and key not in filled:
                filled.add(key)
                val = school.get(key) or ''
                ps = P_RE.findall(nxt.group(0))
                if not val or not ps:
                    if not val:
                        warn.append(key)
                    continue
                rpr = _first_rpr(P_RE.findall(c.group(0))[0])
                p0 = ps[0]
                newp = rewrite(p0.replace('</w:p>', '<w:r>' + rpr + '<w:t>x</w:t></w:r></w:p>'), val)
                out.append(r[last:nxt.start()] + nxt.group(0).replace(p0, newp, 1)); last = nxt.end()
        out.append(r[last:])
        return ''.join(out)
    xml = re.sub(r'<w:tr(?=[ >])(?:(?!<w:tr[ >]).)*?</w:tr>', row, xml, flags=re.S)

    # 2) παράγραφοι
    state = {'header': True, 'sign_at': None, 'proto': False}
    paras = P_RE.findall(xml)
    newp = {}
    for i, p in enumerate(paras):
        t = text_of(p); st = t.strip()
        if not st:
            continue
        if re.match(r'^(?:ΑΠΟΦΑΣΗ|Α Π Ο Φ Α Σ Η|ΘΕΜΑ|Θέμα)\b', st):
            state['header'] = False
        lead = _lead(t)
        if SCHOOL_PH.search(t) and 'ΟΝΟΜΑ' in t:
            if name:
                newp[i] = rewrite(p, lead + name)
            else:
                warn.append('name')
            continue
        key = _label(t)
        if key and p not in handled:
            if key not in filled:
                filled.add(key)
                val = school.get(key) or ''
                if val:
                    newp[i] = rewrite(p, t.rstrip() + ' ' + val)
                else:
                    warn.append(key)
            continue
        if state['header'] and e.get('dec_date'):
            if re.fullmatch(r'\s*' + DATE_TXT.pattern + r'\s*', t):            # σκέτη ημερομηνία (π.χ. μετά το «Λαμία,»)
                newp[i] = rewrite(p, lead + fmt(e['dec_date']))
                continue
            m = re.fullmatch(r'(\s*)(' + re.escape(place) + r'|Λαμία)\s*,?\s*(' + DATE_TXT.pattern + r')\s*', t)
            if m:
                newp[i] = rewrite(p, m.group(1) + m.group(2) + ', ' + fmt(e['dec_date']))
                continue
        if state['header'] and PROTO_LABEL.match(t) and e.get('dec_no') and not state['proto']:
            state['proto'] = True
            newp[i] = rewrite(p, t.rstrip() + (' ' if t.rstrip().endswith(':') else ': ') + e['dec_no'])
            continue
        m = INTRO.search(t)
        if m and name_gen:
            newp[i] = rewrite(p, t[:m.start()] + '%s του %s, έχοντας υπόψη:' % (director_title(school), name_gen) + t[m.end():].lstrip(':'))
            continue
        m = SIGN.search(t)
        if m:
            newp[i] = rewrite(p, t[:m.start()] + director_title(school, True) + t[m.end():].rstrip())
            state['sign_at'] = (i, t[:m.start()])
            continue
        if KOIN_PH.match(t) and name:
            newp[i] = rewrite(p, lead + name + ' (φάκελος εκπαιδευτικού)')
            continue
    # όνομα Διευθυντή κάτω από τον τίτλο, στην τελευταία κενή γραμμή πριν από το επόμενο κείμενο
    if state['sign_at'] and director:
        i0, lead = state['sign_at']
        empties = []
        for j in range(i0 + 1, len(paras)):
            if text_of(paras[j]).strip():
                break
            empties.append(j)
        if len(empties) >= 2:
            newp[empties[-1]] = rewrite(paras[i0], lead + director)      # ίδια στοίχιση/μορφή με τον τίτλο
    if newp:
        it = iter(range(len(paras)))
        xml = P_RE.sub(lambda m: newp.get(next(it), m.group(0)), xml)
    return xml, state['proto'], sorted(set(warn))


# ---------------------------------------------------------------- κύριες συναρτήσεις
def _open(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    if DOC not in z.namelist():
        raise ValueError('Το αρχείο δεν είναι έγγραφο Word.')
    return z


def inspect(raw):
    """Τι αναγνωρίζεται σε ένα υπόδειγμα: ρόλοι παραγράφων με κενά, άγνωστες παράγραφοι, αριθμός πρωτοκόλλου."""
    xml = _open(raw).read(DOC).decode('utf-8')
    roles, unknown = [], []
    for p in P_RE.findall(xml):
        t = text_of(p)
        if not t.strip():
            continue
        r = role_of(t)
        if r == 'grant' or (GAP.search(t) and r):
            roles.append(r)
        elif (GAP.search(t) and not t.strip().startswith(('Λαμία', 'Αριθμ', 'Αρ.')) and PLACEHOLDER_DATE != t.strip()
              and not INTRO.search(t) and not KOIN_PH.match(t)):
            unknown.append(t.strip()[:160])
    return {'roles': roles, 'unknown': unknown, 'protocol': bool(re.search(r'Αρ(?:ιθ)?μ?\.?\s*Πρωτ', text_of(xml))), 'grant': 'grant' in roles}


def build(template_path, e, school, base_path=None, logo=None):
    """Επιστρέφει (bytes .docx, προειδοποιήσεις).
    base_path: η «βάση» του σχολείου (κεφαλίδα/υπογραφή)· από το υπόδειγμα παίρνεται μόνο το μεσαίο κομμάτι.
    logo: (bytes, 'png'|'jpeg') λογότυπο προγράμματος για το υποσέλιδο."""
    import compose
    raw = template_path.read_bytes()
    zin = _open(raw)
    xml = zin.read(DOC).decode('utf-8')
    warnings = []
    if base_path and base_path.exists() and base_path.resolve() != template_path.resolve():
        zb = _open(base_path.read_bytes())
        try:
            xml = compose.compose_koin(compose.compose(zb.read(DOC).decode('utf-8'), xml), xml)
            zin = zb
        except ValueError as ex:
            warnings.append('Χρησιμοποιήθηκε ολόκληρο το υπόδειγμα, χωρίς τη βάση: ' + str(ex))
    want = texts(e, school)
    seen = set()

    def para(m):
        p = m.group(0); t = text_of(p)
        if not t.strip():
            return p
        r = role_of(t)
        if r == 'grant' or (r and GAP.search(t)):
            if r in want:
                seen.add(r)
                if want[r] is None:
                    return ''                                  # προαιρετικό σχετικό που δεν ισχύει
                if r in ('grant', 'request'):                  # η διατύπωση του υποδείγματος, με τα κενά συμπληρωμένα
                    filled, left = fill_slots(t, r, e, school)
                    if not left:
                        return rewrite(p, filled.strip())
                    if r == 'grant':
                        warnings.append('Η παράγραφος «Χορηγούμε» γράφτηκε με το κείμενο της εφαρμογής (δεν αναγνωρίστηκαν όλα τα κενά του υποδείγματος)· ελέγξτε την.')
                pre = re.match(r'\s*(\d+\s*\.\s*)', t)
                return rewrite(p, (pre.group(1) if pre else '') + want[r])
            warnings.append('Δεν συμπληρώθηκε: «' + t.strip()[:90] + '…»')
        return p
    xml = P_RE.sub(para, xml)
    if 'grant' not in seen:
        raise ValueError('Στο υπόδειγμα δεν βρέθηκε η παράγραφος «Χορηγούμε…». Ελέγξτε ότι ανεβάσατε το σωστό αρχείο.')
    ok = False
    if e.get('dec_no'):
        xml, ok = fill_protocol(xml, e['dec_no'])
    xml, ok2, miss = fill_school(xml, e if not ok else {**e, 'dec_no': ''}, school)
    if e.get('dec_no') and not (ok or ok2):
        warnings.append('Δεν βρέθηκε θέση για τον αριθμό πρωτοκόλλου στην κεφαλίδα· γράψτε τον στο Word.')
    if miss:
        warnings.append('Το υπόδειγμα ζητά στοιχεία σχολείου που δεν έχετε συμπληρώσει (%s)· συμπληρώστε τα στα «Στοιχεία σχολείου» και ξαναφτιάξτε την απόφαση.'
                        % ', '.join(core.SCHOOL_FIELDS[k] for k in miss))
    tokens = '{{' in xml                                    # προεπιλεγμένη βάση: η κεφαλίδα μπαίνει από τα πεδία της
    xml, miss_t = compose.fill_tokens(xml, e, school)
    if miss_t:
        names = {**core.SCHOOL_FIELDS, **core.HEADER_FIELDS, 'director': 'Διευθυντής/ντρια'}
        warnings.append('Λείπουν από τα «Στοιχεία σχολείου»: %s· συμπληρώστε τα και ξαναφτιάξτε την απόφαση.' % ', '.join(names.get(k, k) for k in miss_t))
    xml = fill_dates(xml, e['dec_date'])
    if not tokens:
        xml = compose.apply_header(xml, school)
    left = text_of(xml)
    if PLACEHOLDER_DATE in left:
        warnings.append('Έμεινε κενό πεδίο ημερομηνίας· συμπληρώστε το στο Word.')
    if re.search(r'…|\.{4,}', left):
        warnings.append('Έμειναν «……» στο έγγραφο· ελέγξτε το στο Word.')
    files = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    files['[Content_Types].xml'] = files['[Content_Types].xml'].replace(b'template.main+xml', b'document.main+xml')
    files[DOC] = xml.encode('utf-8')
    if logo and logo[0]:
        files = compose.add_logo(files, logo[0], logo[1])
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue(), warnings


def safe_name(s):
    s = re.sub(r'[^\w .\-]', '', s, flags=re.U)
    return re.sub(r'\s+', ' ', s).strip()[:120] or 'apofasi'


def file_name(e):
    t = leaves.BY_ID[e['type']]
    return safe_name('Απόφαση %s - %s - %s' % (t['label'], e['teacher']['name'], fmt_dash(e['from']))) + '.docx'
