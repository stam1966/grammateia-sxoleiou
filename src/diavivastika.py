"""Διαβιβαστικά: φόρμα → Word από το υπόδειγμα του σχολείου, με έτοιμα κείμενα, συχνούς παραλήπτες και ιστορικό.

Υπόδειγμα: protypa/diavivastiko.docx (το ανεβάζει το σχολείο). Η εφαρμογή βρίσκει τα πεδία από τις ετικέτες τους
(«Αριθμ. Πρωτ.:», «ΠΡΟΣ:», «Κοιν:», «Θέμα:» και την ημερομηνία δίπλα στην πόλη ή στο πεδίο ημερομηνίας του Word)
και βάζει το κείμενο στην κενή παράγραφο κάτω από την κεφαλίδα.

Αποθήκευση: data/diavivastika.json = {'ready': [...], 'recipients': [...], 'history': [...]}
Μεταβλητές στα κείμενα: {σχολικό έτος}, {μήνας}, {μηνός}, {προηγούμενος μήνας}, {προηγούμενου μηνός}, {ημερομηνία}.
"""
import datetime as dt
import html
import re
import zipfile
import io

import core, store

FILE = 'diavivastika.json'
TEMPLATE = 'protypa/diavivastiko.docx'
MONTHS = ['Ιανουάριος', 'Φεβρουάριος', 'Μάρτιος', 'Απρίλιος', 'Μάιος', 'Ιούνιος', 'Ιούλιος', 'Αύγουστος',
          'Σεπτέμβριος', 'Οκτώβριος', 'Νοέμβριος', 'Δεκέμβριος']
MONTHS_ACC = ['Ιανουάριο', 'Φεβρουάριο', 'Μάρτιο', 'Απρίλιο', 'Μάιο', 'Ιούνιο', 'Ιούλιο', 'Αύγουστο',
              'Σεπτέμβριο', 'Οκτώβριο', 'Νοέμβριο', 'Δεκέμβριο']
FIELDS = ('name', 'to', 'cc', 'subject', 'body', 'attachments', 'cols', 'rows')

DIE = 'Διεύθυνση Π.Ε. Φθιώτιδας'
SEED_RECIPIENTS = [DIE, DIE + '\nΤμήμα Εκπαιδευτικών Θεμάτων', DIE + '\nΤμήμα Διοικητικών Θεμάτων',
                   'Σύμβουλο Εκπαίδευσης ΠΕ70\n2ης Εκπαιδευτικής Περιφέρειας', 'Περιφέρεια Στερεάς Ελλάδας\nΔ/νση Ανάπτυξης Π.Ε. Φθιώτιδας',
                   'Δήμο Λαμιέων', 'Σύλλογο Γονέων και Κηδεμόνων του Σχολείου']
SEED = [
    {'name': 'Ανάληψη υπηρεσίας εκπαιδευτικών (πολλοί)', 'to': DIE, 'subject': 'Διαβίβαση Πράξεων Ανάληψης Υπηρεσίας Εκπαιδευτικών',
     'body': 'Σας διαβιβάζουμε συνημμένα τις Πράξεις Ανάληψης Υπηρεσίας των εκπαιδευτικών που ανέλαβαν υπηρεσία στη σχολική μας μονάδα, όπως εμφανίζονται στον παρακάτω πίνακα:\n{πίνακας}\nΠαρακαλούμε για τις δικές σας ενέργειες.',
     'attachments': 'Αντίγραφα των αντίστοιχων Πράξεων Ανάληψης Υπηρεσίας από το Βιβλίο Πράξεων του Διευθυντή.',
     'cols': ['Ονοματεπώνυμο', 'Κλάδος', 'Αριθμός Μητρώου'], 'rows': []},
    {'name': 'Ανάληψη υπηρεσίας εκπαιδευτικού (ένας)', 'to': DIE, 'subject': 'Διαβίβαση Πράξης Ανάληψης Υπηρεσίας Εκπαιδευτικού',
     'body': 'Σας διαβιβάζουμε συνημμένα την Πράξη Ανάληψης Υπηρεσίας του/της εκπαιδευτικού [ονοματεπώνυμο], [κλάδος], που [τοποθετήθηκε / διατέθηκε] στο σχολείο μας [για τη συμπλήρωση του υποχρεωτικού του ωραρίου].\nΠαρακαλούμε για τις δικές σας ενέργειες.',
     'attachments': 'Αντίγραφο της Πράξης Ανάληψης Υπηρεσίας από το Βιβλίο Πράξεων του Διευθυντή.'},
    {'name': 'Δήλωση υπεραριθμίας', 'to': 'Τον κ. Διευθυντή Π.Ε. Φθιώτιδας', 'subject': 'Δήλωση Υπεραριθμίας εκπαιδευτικών',
     'body': 'Σας υποβάλλουμε δήλωση των εκπαιδευτικών του σχολείου μας που επιθυμούν / δεν επιθυμούν να κριθούν υπεράριθμοι.\n{πίνακας}',
     'cols': ['Επιθυμούν να κριθούν υπεράριθμοι', 'Δεν επιθυμούν να κριθούν υπεράριθμοι'], 'rows': []},
    {'name': 'Σχέδια δράσης Εργαστηρίων Δεξιοτήτων', 'to': DIE, 'subject': 'Σχέδια Δράσης Εργαστηρίων Δεξιοτήτων Σχ. Έτους {σχολικό έτος}',
     'body': 'Σας αποστέλλουμε αντίγραφο της πράξης του Συλλόγου Διδασκόντων με τον προγραμματισμό των ετήσιων σχεδίων δράσης για την εφαρμογή των Εργαστηρίων Δεξιοτήτων στους/στις μαθητές/τριες του Σχολείου.',
     'attachments': 'Αντίγραφο πράξης του Συλλόγου Διδασκόντων.'},
    {'name': 'Ε.Ω.Π. και πρόγραμμα Ολοήμερου', 'to': DIE + '\nΤμήμα Εκπαιδευτικών Θεμάτων',
     'subject': 'Ε.Ω.Π. και Πρόγραμμα Ολοήμερου τμήματος Σχολικού έτους {σχολικό έτος}',
     'body': 'Σας αποστέλλουμε το Εβδομαδιαίο Ωρολόγιο Πρόγραμμα (Ε.Ω.Π.) καθώς και το Πρόγραμμα του Ολοήμερου προγράμματος για το Σχολικό έτος {σχολικό έτος}.'},
    {'name': 'Εσωτερικός Κανονισμός Λειτουργίας', 'to': DIE, 'cc': 'Σύμβουλο Εκπαίδευσης ΠΕ70\n2ης Εκπαιδευτικής Περιφέρειας',
     'subject': 'Εσωτερικός Κανονισμός Λειτουργίας Σχολικής Μονάδας Σχ. Έτους {σχολικό έτος}',
     'body': 'Σας αποστέλλουμε προς έγκριση τον Εσωτερικό Κανονισμό Λειτουργίας Σχολικής Μονάδας Σχ. Έτους {σχολικό έτος}, όπως εγκρίθηκε και επικαιροποιήθηκε με την αριθμ. [αρ. πράξης / ημερομηνία] πράξη του Συλλόγου Διδασκόντων του Σχολείου μας.\nΣας παρακαλούμε για τις δικές σας ενέργειες.'},
    {'name': 'Κατάσταση μαθητών για κολύμβηση', 'to': DIE, 'subject': 'Αποστολή ονομαστικής κατάστασης συμμετεχόντων στο μάθημα της κολύμβησης',
     'body': 'Σας διαβιβάζουμε ονομαστική κατάσταση των μαθητών της Γ΄ τάξης του Σχολείου μας που δήλωσαν συμμετοχή στο μάθημα της κολύμβησης.',
     'attachments': 'Ονομαστική κατάσταση μαθητών.'},
    {'name': 'Πρωτόκολλα παραλαβής σχολικών γευμάτων', 'to': DIE, 'subject': 'Πρωτόκολλο Οριστικής Παραλαβής Σχολικών Γευμάτων',
     'body': 'Σας διαβιβάζουμε τα Πρωτόκολλα Οριστικής Παραλαβής Σχολικών Γευμάτων μαζί με τα Δελτία Αποστολής αυτών για το διάστημα [από] έως [έως].',
     'attachments': 'Πρωτόκολλα Οριστικής Παραλαβής και Δελτία Αποστολής.'},
    {'name': 'Πίνακας εγγραφέντων Ολοήμερου (μηνιαίος)', 'to': DIE,
     'subject': 'Πίνακας Εγγραφέντων Ολοήμερου μηνός {προηγούμενου μηνός}, Σχ. Έτους {σχολικό έτος}',
     'body': 'Σας διαβιβάζουμε πίνακα με τους μαθητές που είναι εγγεγραμμένοι και παρακολουθούν το Ολοήμερο Πρόγραμμα του Σχολείου μας για τον μήνα {προηγούμενος μήνας}, Σχ. Έτους {σχολικό έτος}.',
     'attachments': 'Πίνακας εγγραφέντων Ολοήμερου.'},
    {'name': 'Έγκριση εκπρόθεσμης εγγραφής Ολοήμερου (ένας)', 'to': DIE, 'subject': 'Έγκριση εκπρόθεσμης εγγραφής στο Ολοήμερο',
     'body': 'Σας παρακαλούμε να εγκρίνετε την εκπρόθεσμη εγγραφή στο Ολοήμερο Πρόγραμμα του/της μαθητή/τριας του σχολείου μας [ονοματεπώνυμο, τάξη].\nΣας διαβιβάζουμε και το αντίγραφο της αίτησης εγγραφής που κατατέθηκε στο σχολείο μας.',
     'attachments': 'Αντίγραφο αίτησης εγγραφής.'},
    {'name': 'Έγκριση εκπρόθεσμης εγγραφής Ολοήμερου (πολλοί)', 'to': DIE, 'subject': 'Έγκριση εκπρόθεσμης εγγραφής στο Ολοήμερο',
     'body': 'Σας παρακαλούμε να εγκρίνετε την εκπρόθεσμη εγγραφή στο Ολοήμερο Πρόγραμμα των μαθητών/τριών του σχολείου μας:\n{πίνακας}\nΣας διαβιβάζουμε και τα αντίγραφα των αιτήσεων εγγραφής που κατατέθηκαν στο σχολείο μας.',
     'attachments': 'Αντίγραφα αιτήσεων εγγραφής.', 'cols': ['Ονοματεπώνυμο μαθητή/τριας', 'Τάξη'], 'rows': []},
    {'name': 'Αίτημα έγκρισης μεταφοράς μαθητών', 'to': 'Περιφέρεια Στερεάς Ελλάδας\nΔ/νση Ανάπτυξης Π.Ε. Φθιώτιδας', 'cc': DIE,
     'subject': 'Αίτημα για έγκριση μεταφοράς μαθητών',
     'body': 'Σας αποστέλλουμε την κατάσταση με τα στοιχεία των εκτιμώμενων δικαιούχων μεταφοράς μαθητών, που θα φοιτήσουν στο σχολείο μας τη σχολική χρονιά {σχολικό έτος}.\n{πίνακας}',
     'cols': ['Ονοματεπώνυμο', 'Διεύθυνση κατοικίας', 'Τάξη', 'Χιλιομετρική απόσταση'], 'rows': []},
]


# ---------------------------------------------------------------- αποθήκευση
def _path():
    return core.data_dir() / FILE


def _clean(x):
    out = {}
    for k in FIELDS:
        v = x.get(k)
        if k == 'cols':
            out[k] = [' '.join(str(c).split())[:60] for c in (v or []) if str(c).strip()][:8]
        elif k == 'rows':
            n = len(out.get('cols') or [])
            out[k] = [[str(c)[:200] for c in (r or [])][:max(n, 1)] for r in (v or []) if any(str(c).strip() for c in (r or []))][:200]
        else:
            out[k] = str(v or '').replace('\r\n', '\n').strip()[:6000 if k == 'body' else 400]
    return out


def load():
    d = store.read(_path(), None)
    if not isinstance(d, dict):
        d = {'ready': [dict(_clean(x), id=core.uid()) for x in SEED], 'recipients': list(SEED_RECIPIENTS), 'history': []}
    d.setdefault('ready', []); d.setdefault('recipients', []); d.setdefault('history', [])
    return d


def state():
    d = load()
    return {'ready': sorted(d['ready'], key=lambda x: core.fold(x.get('name'))), 'recipients': d['recipients'],
            'history': d['history'][:60], 'template': (core.data_dir() / TEMPLATE).exists(), 'vars': variables()}


def save_ready(req):
    item = _clean(req)
    if not item['name']:
        raise ValueError('Δώστε όνομα στο έτοιμο διαβιβαστικό.')

    def fn(d):
        d.update({k: v for k, v in load().items() if k not in d})
        lst = d['ready']
        cur = next((x for x in lst if x['id'] == req.get('id')), None) or next((x for x in lst if x['name'] == item['name']), None)
        if cur:
            cur.update(item)
        else:
            lst.append(dict(item, id=core.uid()))
    store.update(_path(), fn, load())
    return state()


def delete_ready(rid):
    store.update(_path(), lambda d: d.update(ready=[x for x in d.get('ready', []) if x['id'] != rid]), load())
    return state()


def save_recipients(lst):
    lst = [str(x).replace('\r\n', '\n').strip()[:300] for x in (lst or []) if str(x).strip()]
    store.update(_path(), lambda d: d.update(recipients=list(dict.fromkeys(lst))[:60]), load())
    return state()


# ---------------------------------------------------------------- μεταβλητές
def variables(today=None):
    d = dt.date.fromisoformat(today or core.today())
    pm = (d.month - 2) % 12
    return {'σχολικό έτος': core.school_year_of(d.isoformat()), 'μήνας': MONTHS[d.month - 1], 'μήνα': MONTHS_ACC[d.month - 1],
            'μηνός': core.MONTHS_GEN[d.month - 1], 'προηγούμενος μήνας': MONTHS_ACC[pm], 'προηγούμενου μηνός': core.MONTHS_GEN[pm],
            'ημερομηνία': d.strftime('%d/%m/%Y').lstrip('0').replace('/0', '/')}


def fill_vars(s, V):
    return re.sub(r'\{([^{}]+)\}', lambda m: V.get(m.group(1).strip(), m.group(0)), s or '')


# ---------------------------------------------------------------- στοιχεία σχολείου από την εφαρμογή
CELL = re.compile(r'<w:tc>(?:(?!<w:tc>).)*?</w:tc>', re.S)


def _set_cell(c, lines, rpr=None):
    """Το κελί με νέο κείμενο (μία παράγραφος ανά γραμμή), με τη μορφή της πρώτης του παραγράφου."""
    import docgen
    ps = docgen.P_RE.findall(c)
    if not ps:
        return c
    p0 = ps[0]
    if rpr is None:
        rpr = docgen._first_rpr(p0) if re.search(r'<w:t[ >]', p0) else ''
    if not re.search(r'<w:t[ >]', p0):
        p0 = p0.replace('</w:p>', '<w:r>' + (rpr or '') + '<w:t>x</w:t></w:r></w:p>') if not p0.endswith('/>') else '<w:p><w:r>%s<w:t>x</w:t></w:r></w:p>' % (rpr or '')
    new = ''.join(docgen.rewrite(p0, ln) for ln in lines)
    a = c.find(ps[0]); b = c.rfind(ps[-1]) + len(ps[-1])
    return c[:a] + new + c[b:]


def apply_school(xml, school):
    """Η κεφαλίδα και η υπογραφή από τα «Στοιχεία σχολείου» της εφαρμογής, όπως στις αποφάσεις αδειών.
    Ό,τι δεν έχει συμπληρωθεί στην εφαρμογή μένει όπως είναι στο υπόδειγμα. → (xml, πεδία που λείπουν)"""
    import docgen, compose
    missing = []
    xml = compose.apply_header(xml, school)                # Υπουργείο / Περιφερειακή / Διεύθυνση Εκπαίδευσης
    for k in ('ministry', 'region', 'directorate_head'):
        if not str(school.get(k) or '').strip():
            missing.append(k)
    vals = {k: str(school.get(k) or '').strip() for k in ('address', 'tk_city', 'info', 'phone', 'email')}
    vals['info'] = vals['info'] or str(school.get('director_formal') or school.get('director') or '').strip()
    place = str(school.get('place') or '').strip()

    # ετικέτα σε κελί → το διπλανό κελί παίρνει την τιμή της εφαρμογής
    def row(m):
        r = m.group(0)
        cells = list(CELL.finditer(r))
        out, last = [], 0
        for i, c in enumerate(cells[:-1]):
            t = docgen.text_of(c.group(0)).strip()
            key = docgen._label(t)
            nxt = cells[i + 1]
            if key in vals:
                if not vals[key]:
                    missing.append(key); continue
                out.append(r[last:nxt.start()] + _set_cell(nxt.group(0), vals[key].splitlines())); last = nxt.end()
        out.append(r[last:])
        return ''.join(out)
    xml = re.sub(r'<w:tr(?=[ >])(?:(?!<w:tr[ >]).)*?</w:tr>', row, xml, flags=re.S)

    ps = list(docgen.P_RE.finditer(xml))
    texts = [docgen.text_of(m.group(0)) for m in ps]
    rep = {}
    # το όνομα του σχολείου: η γραμμή ανάμεσα στις δύο διακεκομμένες της κεφαλίδας
    name = str(school.get('name') or '').strip()
    nz = [i for i, t in enumerate(texts) if t.strip()]
    for a, b, c in zip(nz, nz[1:], nz[2:]):
        if re.fullmatch(r'-{3,}', texts[a].strip()) and re.fullmatch(r'-{3,}', texts[c].strip()):
            if name:
                rep[b] = name
            else:
                missing.append('name')
            break
    # ο τόπος: «Λαμία, » (στην ίδια παράγραφο συχνά είναι και το πεδίο ημερομηνίας: αλλάζει μόνο η λέξη)
    swap = {}
    for i in nz[:60]:
        m = re.match(r'\s*([Α-ΩΆ-Ώ][α-ωά-ώΐΰ\- ]{1,30}),', texts[i])
        if m and len(texts[i].strip()) <= len(m.group(0).strip()) + 60 and '<w:sdt' in ps[i].group(0) or (m and texts[i].strip() == m.group(0).strip()):
            if place and m.group(1) != place:
                swap[i] = (m.group(1), place)
            break
    # υπογραφή: «Ο Διευθυντής του Σχολείου» και το όνομα από κάτω
    director = str(school.get('director_formal') or school.get('director') or '').strip()
    for j, i in enumerate(nz):
        m = re.match(r'(\s*)(?:Ο\s+Διευθυντής|Η\s+Διευθύντρια|Ο/Η\s+Διευθυντ\S*)(\s+του\s+Σχολείου.*)?$', texts[i])
        if m and i > (nz[len(nz) // 3] if nz else 0):
            if director:
                rep[i] = m.group(1) + docgen.director_title(school) + (m.group(2) or '')
                if j + 1 < len(nz) and len(texts[nz[j + 1]].split()) <= 5:
                    rep[nz[j + 1]] = director
            else:
                missing.append('director')
            break
    for i in sorted(set(rep) | set(swap), reverse=True):
        m = ps[i]
        if i in swap:
            a, b = swap[i]
            p2 = re.sub(r'(<w:t[^>]*>)' + re.escape(a), lambda mm: mm.group(1) + html.escape(b, quote=False), m.group(0), count=1)
            xml = xml[:m.start()] + p2 + xml[m.end():]
            continue
        p = m.group(0)
        if not re.search(r'<w:t[ >]', p):
            continue
        xml = xml[:m.start()] + docgen.rewrite(p, rep[i]) + xml[m.end():]
    return xml, sorted(set(missing))


# ---------------------------------------------------------------- Word
def _x(s):
    return html.escape(s, quote=False)


def _rpr(xml_fragment):
    m = re.search(r'<w:rPr>.*?</w:rPr>', xml_fragment, re.S)
    return m.group(0) if m else ''


def _para(ppr, rpr, text, bold=False):
    if bold:
        rpr = rpr.replace('</w:rPr>', '<w:b/></w:rPr>') if rpr else '<w:rPr><w:b/></w:rPr>'
    runs = []
    for k, part in enumerate(text.split('\t')):
        if k:
            runs.append('<w:r>%s<w:tab/></w:r>' % rpr)
        if part:
            runs.append('<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (rpr, _x(part)))
    return '<w:p>%s%s</w:p>' % (ppr, ''.join(runs))


def _cell_after(xml, label):
    """Η θέση (αρχή, τέλος) του κελιού αμέσως μετά το κελί με την ετικέτα· None αν δεν βρεθεί."""
    for m in re.finditer(r'<w:tc>.*?</w:tc>', xml, re.S):
        text = ''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', m.group(0)))
        if core.fold(text).replace(' ', '').startswith(core.fold(label).replace(' ', '')) and len(text.strip()) <= len(label) + 3:
            n = re.compile(r'<w:tc>.*?</w:tc>', re.S).search(xml, m.end())
            if n and xml[m.end():n.start()].strip() == '':
                return m, n
    return None


def _fill_cell(xml, label, lines):
    found = _cell_after(xml, label)
    if not found or not lines:
        return xml, bool(found)
    lab, cell = found
    c = cell.group(0)
    pm = re.search(r'<w:p[ >].*?</w:p>|<w:p/>', c, re.S)
    ppr_m = re.search(r'<w:pPr>.*?</w:pPr>', pm.group(0), re.S) if pm else None
    ppr = ppr_m.group(0) if ppr_m else ''
    rpr = _rpr(lab.group(0)).replace('<w:b/>', '').replace('<w:bCs/>', '')
    new_ps = ''.join(_para(ppr, rpr, ln) for ln in lines)
    tcpr = re.search(r'<w:tcPr>.*?</w:tcPr>', c, re.S)
    newc = '<w:tc>%s%s</w:tc>' % (tcpr.group(0) if tcpr else '', new_ps)
    return xml[:cell.start()] + newc + xml[cell.end():], True


def _fill_date(xml, date_txt):
    m = re.search(r'<w:sdt>(?:(?!</w:sdt>).)*?<w:date[ >].*?</w:sdt>', xml, re.S)
    if m:
        sdt = m.group(0)
        sdt = sdt.replace('<w:showingPlcHdr/>', '')
        first = [True]

        def put(mm):
            if first[0]:
                first[0] = False
                return mm.group(1) + _x(date_txt) + mm.group(3)
            return mm.group(1) + mm.group(3)
        sdt = re.sub(r'(<w:t[^>]*>)([^<]*)(</w:t>)', put, sdt)
        sdt = re.sub(r'<w:rStyle w:val="[^"]*"/>', '', sdt)       # το γκρίζο στυλ του «Κάντε κλικ…»
        return xml[:m.start()] + sdt + xml[m.end():], True
    # χωρίς πεδίο ημερομηνίας: το κελί μετά την πόλη («Λαμία,»)
    for mm in re.finditer(r'<w:tc>.*?</w:tc>', xml, re.S):
        text = ''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', mm.group(0))).strip()
        if re.fullmatch(r'[Α-Ωα-ωΆ-Ώά-ώ\- ]{3,30},', text):
            return _fill_cell(xml, text, [date_txt])
    return xml, False


def build(data, template=None, school=None):
    return build_ex(data, template, school)[0]


def build_ex(data, template=None, school=None):
    """data: {'date','prot','to','cc','subject','body','attachments','cols','rows'} → bytes του .docx"""
    tpl = template or (core.data_dir() / TEMPLATE)
    if not tpl.exists():
        raise ValueError('Δεν έχει οριστεί υπόδειγμα διαβιβαστικού. Ανεβάστε το δικό σας Word στα «Διαβιβαστικά → Ρύθμιση».')
    V = variables(data.get('date') or None)
    f = {k: fill_vars(str(data.get(k) or ''), V) for k in ('to', 'cc', 'subject', 'body', 'attachments', 'prot')}
    date = data.get('date') or core.today()
    date_txt = '/'.join(str(int(x)) for x in reversed(date.split('-')))
    zin = zipfile.ZipFile(tpl)
    xml = zin.read('word/document.xml').decode('utf-8')
    xml, missing = apply_school(xml, school if school is not None else core.school())

    xml, _ = _fill_date(xml, date_txt)
    xml, _ = _fill_cell(xml, 'Αριθμ. Πρωτ.:', [f['prot']] if f['prot'] else [])
    xml, _ = _fill_cell(xml, 'ΠΡΟΣ:', f['to'].split('\n') if f['to'] else [])
    xml, _ = _fill_cell(xml, 'Κοιν:', f['cc'].split('\n') if f['cc'] else [])
    subj = f['subject'].strip().strip('«»')
    if '«»' in xml:
        xml = xml.replace('«»', '«%s»' % _x(subj), 1)
    else:
        xml, _ = _fill_cell(xml, 'Θέμα:', ['«%s»' % subj])

    # σώμα: η πρώτη κενή παράγραφος μετά τον πίνακα της κεφαλίδας
    end_tbl = xml.find('</w:tbl>')
    m = re.compile(r'<w:p(?: [^>]*)?>(?:(?!</w:p>).)*?</w:p>|<w:p(?: [^>]*)?/>', re.S)
    body_p = None
    for pm in m.finditer(xml, end_tbl if end_tbl > 0 else 0):
        if not re.search(r'<w:t[ >]', pm.group(0)):
            body_p = pm; break
    if body_p:
        ppr_m = re.search(r'<w:pPr>.*?</w:pPr>', body_p.group(0), re.S)
        ppr = ppr_m.group(0) if ppr_m else ''
        rpr_m = re.search(r'<w:rPr>(?:(?!</w:rPr>).)*</w:rPr>', ppr)
        rpr = rpr_m.group(0) if rpr_m else ''
        ppr_plain = ppr
        parts = []
        for ln in f['body'].split('\n'):
            if ln.strip() == '{πίνακας}':
                parts.append(_table(data.get('cols') or [], data.get('rows') or [], rpr))
            elif ln.strip():
                parts.append(_para(ppr_plain, rpr, ln.strip()))
        if '{πίνακας}' not in f['body'] and data.get('cols') and data.get('rows'):
            parts.append(_table(data['cols'], data['rows'], rpr))
        if f['attachments']:
            parts.append(_para(re.sub(r'<w:ind [^>]*/>', '<w:ind w:firstLine="0"/>', ppr_plain), rpr,
                               'Συνημμένα: ' + f['attachments'].replace('\n', '; ')))
        xml = xml[:body_p.start()] + ''.join(parts) + xml[body_p.end():]

    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for it in zin.infolist():
            z.writestr(it, xml.encode('utf-8') if it.filename == 'word/document.xml' else zin.read(it.filename))
    return out.getvalue(), missing


def _table(cols, rows, rpr):
    cols = [c for c in cols if str(c).strip()]
    if not cols:
        return ''
    n = len(cols)
    w = 10000 // n
    bd = ''.join('<w:%s w:val="single" w:sz="4" w:space="0" w:color="000000"/>' % s for s in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))

    def cell(t, head=False):
        return ('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/>%s</w:tcPr>%s</w:tc>' % (
            w, '<w:shd w:val="clear" w:color="auto" w:fill="EEEEEE"/>' if head else '',
            _para('<w:pPr><w:spacing w:before="40" w:after="40"/>%s</w:pPr>' % ('<w:jc w:val="center"/>' if head else ''), rpr, str(t), head)))
    head = '<w:tr><w:trPr><w:tblHeader/></w:trPr>%s</w:tr>' % ''.join(cell(c, True) for c in cols)
    body = ''.join('<w:tr>%s</w:tr>' % ''.join(cell((list(r) + [''] * n)[i]) for i in range(n)) for r in rows)
    return ('<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:jc w:val="center"/><w:tblBorders>%s</w:tblBorders>'
            '<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>%s</w:tblGrid>%s%s</w:tbl><w:p/>') % (
        bd, ''.join('<w:gridCol w:w="%d"/>' % w for _ in cols), head, body)


# ---------------------------------------------------------------- έκδοση
def make(req):
    """Φτιάχνει το Word, το γράφει στον φάκελο εγγράφων και το βάζει στο ιστορικό· → (σχετική διαδρομή, εγγραφή)."""
    import docgen
    item = _clean(req)
    item.update(date=req.get('date') or core.today(), prot=str(req.get('prot') or '').strip()[:40])
    if not item['subject']:
        raise ValueError('Γράψτε το θέμα του διαβιβαστικού.')
    if not item['to']:
        raise ValueError('Γράψτε σε ποιον πηγαίνει (ΠΡΟΣ).')
    raw, missing = build_ex(item)
    V = variables(item['date'])
    subj = fill_vars(item['subject'], V)
    sy = core.school_year_of(item['date'])
    folder = core.data_dir() / 'eggrafa' / 'diavivastika' / sy
    folder.mkdir(parents=True, exist_ok=True)
    name = '%s %s%s.docx' % (item['date'], ('αρ.%s ' % item['prot']) if item['prot'] else '', docgen.safe_name(subj)[:70])
    p = folder / name
    k = 2
    while p.exists():
        p = folder / name.replace('.docx', ' (%d).docx' % k); k += 1
    p.write_bytes(raw)
    rec = dict(item, id=core.uid(), subject_out=subj, file=str(p.relative_to(core.data_dir())).replace('\\', '/'),
               created=core.now())
    names = {**core.SCHOOL_FIELDS, **core.HEADER_FIELDS}
    warn = ('Λείπουν από τα «Στοιχεία σχολείου» (%s)· γράφτηκαν όπως είναι στο υπόδειγμα.' % ', '.join(names.get(k, k) for k in missing)) if missing else ''

    def fn(d):
        d.update({kk: v for kk, v in load().items() if kk not in d})
        d['history'] = [rec] + [h for h in d.get('history', []) if h.get('id') != rec['id']][:499]
        for who in (item['to'], item['cc']):
            if who and who not in d['recipients']:
                d['recipients'].append(who)
    store.update(_path(), fn, load())
    return dict(rec, warning=warn)


def template_info():
    p = core.data_dir() / TEMPLATE
    if not p.exists():
        return {'ok': False}
    xml = zipfile.ZipFile(p).read('word/document.xml').decode('utf-8')
    found = {lab: bool(_cell_after(xml, lab)) for lab in ('Αριθμ. Πρωτ.:', 'ΠΡΟΣ:', 'Κοιν:')}
    found['Θέμα:'] = '«»' in xml or bool(_cell_after(xml, 'Θέμα:'))
    found['Ημερομηνία'] = bool(re.search(r'<w:date[ >]', xml)) or bool(re.search(r'>[Α-Ωα-ωΆ-Ώά-ώ\- ]{3,30}, ?<', xml))
    return {'ok': True, 'fields': found}


def save_template(raw):
    try:
        zipfile.ZipFile(io.BytesIO(raw)).read('word/document.xml')
    except Exception:
        raise ValueError('Χρειάζεται αρχείο Word (.docx).')
    p = core.data_dir() / TEMPLATE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    return template_info()
