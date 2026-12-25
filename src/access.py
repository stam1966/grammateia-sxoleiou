"""Λειτουργίες της εφαρμογής: ποιες χρησιμοποιεί το σχολείο και τι επιτρέπεται στον δεύτερο υπολογιστή.

Αποθηκεύονται στον φάκελο δεδομένων (leitourgies.json), άρα ισχύουν και στους δύο υπολογιστές.
Κλειστή λειτουργία = δεν εμφανίζεται και δεν απαντά· τα στοιχεία της μένουν όπως είναι.
Ο έλεγχος γίνεται εδώ, πριν από κάθε αίτημα (server.py), όχι μόνο στο μενού. Διεύθυνση που δεν
αντιστοιχεί σε λειτουργία απορρίπτεται, ώστε κάτι καινούργιο να μη μείνει κατά λάθος ανοιχτό."""
import re
import core, store

FILE = 'leitourgies.json'
LEVELS = {'off': 'Κλειστό', 'view': 'Βλέπει', 'edit': 'Αλλάζει'}

# κλειδί, ομάδα, όνομα, περιγραφή, προτεινόμενο για τον δεύτερο υπολογιστή, ό,τι ίσχυε έως την 0.3.10, ευαίσθητο
MODULES = [
    ('draseis', 'Δράσεις', 'Πρόγραμμα Δράσεων', 'Δράσεις του σχολείου, Οδηγός Ημερών, εκτυπώσεις και αρχείο για Excel.', 'edit', 'off', False),
    ('zoi', 'Δράσεις', 'Ημερολόγιο Σχολικής Ζωής', 'Καθημερινές καταγραφές, με δικό τους κωδικό. Γράφονται και από τις δράσεις.', 'off', 'off', True),
    ('site', 'Δράσεις', 'Ημερολόγιο στην ιστοσελίδα', 'Οι δράσεις στην ιστοσελίδα του σχολείου και στα κινητά των γονέων (πρόσθετο WordPress), με έλεγχο πριν από κάθε δημοσίευση.', 'off', 'off', False),
    ('leaves', 'Προσωπικό', 'Άδειες', 'Αποφάσεις από τα υποδείγματα της Διεύθυνσης και βιβλίο αδειών.', 'off', 'off', True),
    ('espa', 'Προσωπικό', 'Αναπληρωτές ΕΣΠΑ', 'Προγράμματα και μηνιαία παρουσιολόγια.', 'off', 'off', True),
    ('subs', 'Προσωπικό', 'Αναπληρώσεις', 'Ποιος λείπει και ποιος μπαίνει στην τάξη, με εκτύπωση.', 'edit', 'edit', False),
    ('students', 'Μαθητές', 'Μαθητές', 'Κατάλογος από το myschool, αναφορές και δηλώσεις συμμετοχής.', 'view', 'edit', True),
    ('oloimero', 'Μαθητές', 'Ολοήμερο', 'Εγγραφές, λίστες αποχώρησης και παρουσιολόγια.', 'edit', 'edit', True),
    ('dv', 'Έγγραφα', 'Διαβιβαστικά', 'Έτοιμα διαβιβαστικά σε Word.', 'view', 'edit', False),
    ('inbox', 'Έγγραφα', 'Εισερχόμενα από το email', 'Αιτήσεις και δηλώσεις που έρχονται από το School e-Forms.', 'off', 'off', True),
    ('law', 'Έγγραφα', 'Νομοθεσία', 'Αναζήτηση σε ΦΕΚ και εγκυκλίους.', 'view', 'edit', False),
    ('protocol', 'Έγγραφα', 'Βοηθητικό πρωτόκολλο', 'Αντίγραφο του χειρόγραφου βιβλίου, με φύλλο αντιγραφής (δοκιμαστικό).', 'view', 'edit', False),
    ('cal', 'Οργάνωση', 'Ημερολόγιο και υπενθυμίσεις', 'Προθεσμίες myschool, ολοημέρου, παρουσιολογίων και δικές σας εργασίες.', 'edit', 'edit', False),
]
KEYS = [m[0] for m in MODULES]
NAMES = {m[0]: m[2] for m in MODULES}
PRESETS = {
    'dimotiko': ('Δημοτικό', [k for k in KEYS if k not in ('protocol', 'site')]),
    'gymnasio': ('Γυμνάσιο / Λύκειο', [k for k in KEYS if k not in ('protocol', 'site', 'oloimero')]),
    'basic': ('Βασικό', ['leaves', 'subs', 'dv', 'law', 'cal']),
    'all': ('Όλες', list(KEYS)),
}

# Διευθύνσεις → λειτουργίες (αρκεί μία από αυτές). Ό,τι δεν είναι στα READ θεωρείται αλλαγή.
PATHS = [
    (r'/api/leaves/|/api/tpl/', ('leaves',)),
    (r'/api/espa/|/print/espa', ('espa',)),
    (r'/api/programs/', ('espa', 'leaves')),
    (r'/api/inbox/', ('inbox',)),
    (r'/api/students/list$', ('students', 'oloimero', 'dv')),       # επιλογή παιδιών σε Ολοήμερο και Διαβιβαστικά
    (r'/api/students/|/api/reports/|/api/sym/|/print/students|/export/students|/print/symmetoxes', ('students',)),
    (r'/api/olo/|/print/oloimero', ('oloimero',)),
    (r'/api/subs/', ('subs',)),
    (r'/api/dv/', ('dv',)),
    (r'/api/law/', ('law',)),
    (r'/api/protocol/', ('protocol',)),
    (r'/api/cal/', ('cal',)),
    (r'/api/dr/lifelog/', ('zoi',)),
    (r'/api/dr/site/', ('site',)),
    (r'/api/dr/(?:state|brief)$', ('draseis', 'zoi')),
    (r'/api/dr/', ('draseis',)),
]
READ = re.compile(
    r'^/(?:print|export)/|^/api/(?:leaves/(?:list|count|preview|open|folder|print|reqpdf)|tpl/shared/check|espa/month|programs/logo|inbox/(?:list|pdf)'
    r'|students/list|reports/(?:list|preview)|sym/list|olo/state|subs/(?:day|print)|dv/(?:state|open|folder)'
    r'|law/(?:status|search|catalog|guess|openfile|pdf|sync)|protocol/(?:list|open|sheet|register)|cal/(?:month|pending)'
    r'|dr/(?:state|brief|actions/list|guide/list|import/preview|template|export|report|backup/list|site/(?:status|preview)'
    r'|lifelog/(?:status|unlock|lock|list|import/preview|suggest|phrases|draft|report)))$')
# Πάντα διαθέσιμα (σχολείο, εκπαιδευτικοί, ρυθμίσεις, ενημερώσεις). Οι αλλαγές τους ελέγχονται χωριστά (director_only).
CORE = re.compile(r'^/api/(?:state|poll|bye|shutdown|defaults|school/|teachers/|settings/|test/|backup/|suite/|update/|access/|cloud/|transfer/)')
DIRECTOR = re.compile(r'^/api/(?:cloud/(?!status)|transfer/|dr/(?:old|backup)/|dr/site/(?:connect|disconnect)$)')

PREVIEW = [False]        # «Δείτε το όπως ο δεύτερος υπολογιστής»: μόνο σε αυτό το παράθυρο, χωρίς αλλαγές


def _path():
    return core.real_data_dir() / FILE       # και στη δοκιμαστική λειτουργία ισχύουν οι πραγματικές ρυθμίσεις


def load():
    d = store.read(_path(), None)
    d = d if isinstance(d, dict) else {}
    off = {k for k in d.get('off') or [] if k in KEYS}
    dep = d.get('deputy') if isinstance(d.get('deputy'), dict) else {}
    deputy = {m[0]: dep[m[0]] if dep.get(m[0]) in LEVELS else m[5] for m in MODULES}      # νέα λειτουργία: κλειστή για εκείνον μέχρι να την ορίσει η Διεύθυνση
    on = {k: k not in off for k in KEYS}
    s = core.school()
    on['protocol'] = bool(s.get('protocol_on'))           # ο παλιός διακόπτης παραμένει η μία πηγή
    if not core.has_oloimero(s):
        on['oloimero'] = False
    if not on['draseis']:
        on['site'] = False                                # δημοσιεύονται οι δράσεις· χωρίς αυτές δεν υπάρχει τι
    return {'saved': bool(d), 'on': on, 'deputy': deputy}


def save(on=None, deputy=None):
    cur = load()
    on = {k: bool((on or cur['on']).get(k, cur['on'][k])) for k in KEYS}
    deputy = {k: (deputy or cur['deputy']).get(k, cur['deputy'][k]) for k in KEYS}
    if any(v not in LEVELS for v in deputy.values()):
        raise ValueError('Άγνωστο δικαίωμα.')
    if not core.has_oloimero():
        on['oloimero'] = True                              # κρύβεται από τη βαθμίδα· να μη χαθεί αν αλλάξει
    store.write(_path(), {'off': [k for k in KEYS if not on[k] and k != 'protocol'], 'deputy': deputy})
    if on['protocol'] != bool(core.school().get('protocol_on')):
        core.save_school({'protocol_on': on['protocol']})
    return load()


def level(key, deputy):
    d = load()
    if not d['on'][key]:
        return 'off'
    return d['deputy'][key] if deputy else 'edit'


def draseis_may(deputy):
    lv = levels(deputy)
    return {**{k: lv[k] for k in ('draseis', 'zoi', 'site')}, 'site_on': load()['on']['site'], 'director': not deputy}


def levels(deputy):
    d = load()
    return {k: ('off' if not d['on'][k] else d['deputy'][k] if deputy else 'edit') for k in KEYS}


def modules_of(path):
    for rx, keys in PATHS:
        if re.match(rx, path):
            return keys
    return None


def check(path, deputy):
    """ValueError αν το αίτημα δεν επιτρέπεται εδώ."""
    if deputy and DIRECTOR.match(path):
        raise ValueError('Γίνεται μόνο από τον υπολογιστή της Διεύθυνσης.')
    if CORE.match(path):
        if PREVIEW[0] and not re.match(r'^/api/(?:state|poll|bye|shutdown|defaults|access/preview|teachers/(?:list|card|print|prints|cases)|suite/(?:theme|scale))', path):
            raise ValueError('Βλέπετε την εφαρμογή όπως ο δεύτερος υπολογιστής. Πατήστε «Τέλος» για να κάνετε αλλαγές.')
        return
    keys = modules_of(path)
    if not keys:
        raise ValueError('Άγνωστη ενέργεια.')
    lv = levels(deputy)
    best = 'edit' if any(lv[k] == 'edit' for k in keys) else 'view' if any(lv[k] == 'view' for k in keys) else 'off'
    if best == 'off':
        on = load()['on']
        raise ValueError('Η λειτουργία «%s» %s.' % (NAMES[keys[0]], 'είναι κλειστή για αυτόν τον υπολογιστή (το ορίζει ο υπολογιστής της Διεύθυνσης)' if any(on[k] for k in keys) else 'δεν χρησιμοποιείται από το σχολείο (Ρυθμίσεις → Λειτουργίες)'))
    if not READ.match(path):
        if best != 'edit':
            raise ValueError('«%s»: σε αυτόν τον υπολογιστή μόνο προβολή. Οι αλλαγές γίνονται από τη Διεύθυνση.' % NAMES[keys[0]])
        if PREVIEW[0]:
            raise ValueError('Βλέπετε την εφαρμογή όπως ο δεύτερος υπολογιστής. Πατήστε «Τέλος» για να κάνετε αλλαγές.')


def info():
    d = load()
    return {**d, 'modules': [{'id': m[0], 'group': m[1], 'name': m[2], 'desc': m[3], 'suggest': m[4], 'sensitive': m[6]} for m in MODULES],
            'levels': LEVELS, 'presets': [{'id': k, 'name': v[0], 'on': v[1]} for k, v in PRESETS.items()], 'preview': PREVIEW[0]}
