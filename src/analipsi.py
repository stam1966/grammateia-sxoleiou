"""Ανάληψη υπηρεσίας εκπαιδευτικών από το e-Forms (0.2.28).

Η αναφορά ανάληψης (μόνιμοι) και η πράξη ανάληψης (αναπληρωτές) φτάνουν στα Εισερχόμενα. Από εκεί:
- ο εκπαιδευτικός βρίσκεται στους Εκπαιδευτικούς με το όνομα, ή προστίθεται·
- των μονίμων κρατιέται η ημερομηνία ανάληψης στον εκπαιδευτικό·
- των αναπληρωτών η ανάληψη, ο αριθμός και η ημερομηνία της πράξης τοποθέτησης και ο ΑΔΑ πηγαίνουν
  στα στοιχεία των Αναπληρωτών (ΕΣΠΑ). Ό,τι λείπει από την αίτηση το συμπληρώνει η Γραμματεία.
Δεν κρατιούνται ΑΔΤ, διεύθυνση κατοικίας ή τηλέφωνα.
"""
import core, inbox, parousiologio


def _item(iid):
    x = next((x for x in inbox.items() if x['id'] == iid), None)
    if not x or x.get('form') not in inbox.TAKEOVER_FORMS:
        raise ValueError('Δεν βρέθηκε η αναφορά ανάληψης υπηρεσίας.')
    return x


def match(name):
    """Ο εκπαιδευτικός με αυτό το όνομα (και με αντίστροφη σειρά επωνύμου-ονόματος) ή None."""
    n = core.fold(name)
    rev = ' '.join(reversed(n.split()))
    return next((t for t in core.teachers() if core.fold(t['name']) in (n, rev)), None)


def prepare(iid):
    """Τα στοιχεία της φόρμας «Ανάληψη υπηρεσίας»: από την αίτηση, και ό,τι λείπει από όσα υπάρχουν ήδη."""
    x = _item(iid)
    f = x.get('data') or {}
    sub = x['form'] == 'takeover_sub'
    t = match(x['person'])
    rec = parousiologio.data()['teachers'].get(t['id'], {}) if t else {}
    act, act_date = parousiologio.split_act(f.get('act'), f.get('act_date', ''))
    out = {'inbox_id': iid, 'kind': 'sub' if sub else 'perm', 'tid': t['id'] if t else '', 'match': t['name'] if t else '',
           'name': t['name'] if t else x['person'], 'klados': x.get('klados') or (t or {}).get('klados', ''),
           'role': f.get('role_label') or f.get('role') or '', 'organic': f.get('organic', ''),
           'start': f.get('date') or (rec.get('start') if sub else (t or {}).get('start', '')) or ''}
    if sub:
        out.update(relation=(t or {}).get('relation') if (t or {}).get('relation') in ('αναπληρωτής', 'ωρομίσθιος') else 'αναπληρωτής',
                   decision=act or rec.get('decision', ''), decision_date=act_date or rec.get('decision_date', ''),
                   ada=(f.get('ada') or rec.get('ada', '')).replace(' ', '').upper(), end=rec.get('end', ''))
    else:
        out.update(relation='μόνιμος', am=f.get('registry') or (t or {}).get('am', ''))
    return out


def apply(req):
    """Καταχώριση: εκπαιδευτικός (νέος ή υπάρχων) και, για αναπληρωτές, στοιχεία πράξης στα Αναπληρωτές."""
    x = _item(req.get('inbox_id') or '')
    sub = x['form'] == 'takeover_sub'
    start = core.check_date(req.get('start'), 'Ημερομηνία ανάληψης')
    if sub:                                                       # έλεγχος πριν γραφτεί οτιδήποτε
        parousiologio.clean_ada(req.get('ada'))
        core.check_date(req.get('decision_date'), 'Ημερομηνία πράξης', False)
        core.check_date(req.get('end'), 'Λήξη', False)
    cur = next((t for t in core.teachers() if t['id'] == req.get('tid')), None) if req.get('tid') else None
    t = dict(cur or {})
    t.update(name=req.get('name') or t.get('name') or x['person'], klados=req.get('klados') or t.get('klados', ''), active=True)
    if sub:
        t['relation'] = req.get('relation') if req.get('relation') in ('αναπληρωτής', 'ωρομίσθιος') else 'αναπληρωτής'
    else:
        t.update(relation='μόνιμος', am=req.get('am') if req.get('am') is not None else t.get('am', ''), start=start)
    if not cur:
        t.pop('id', None)
    t = core.save_teacher(t)
    if sub:
        rec = parousiologio.data()['teachers'].get(t['id'], {})
        parousiologio.save_teacher({'id': t['id'], 'afm': rec.get('afm', ''), 'hours': rec.get('hours') or [0] * 5,
                                    'start': start, 'end': req.get('end', rec.get('end', '')),
                                    'decision': req.get('decision', ''), 'decision_date': req.get('decision_date', ''),
                                    'ada': req.get('ada', '')})
    inbox.set_status(x['id'], 'done', t['id'])
    return {'teacher': t, 'kind': 'sub' if sub else 'perm', 'new': not cur}
