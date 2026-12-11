"""Εκτυπώσεις του πρωτοκόλλου.

«Φύλλο αντιγραφής»: οι εγγραφές που περιμένουν να γραφτούν στο χειρόγραφο βιβλίο, με τις ίδιες στήλες και την ίδια
σειρά με το βιβλίο «Πρωτόκολλο Αλληλογραφίας». Κάθε ομάδα γραμμών τυπώνεται σε δύο σελίδες: πρώτα η αριστερή
(εισερχόμενα) και μετά η δεξιά (εξερχόμενα / διεκπεραίωση), όπως είναι ανοιγμένο το βιβλίο."""
import html
import core, protocol

CSS = '''
@page{size:A4 landscape;margin:10mm}
*{box-sizing:border-box}body{font:11pt/1.3 "Segoe UI",Arial,sans-serif;color:#000;margin:0}
.page{page-break-after:always;break-after:page}.page:last-child{page-break-after:auto;break-after:auto}
h1{font-size:13pt;margin:0 0 2mm;display:flex;justify-content:space-between;gap:8mm}h1 small{font-size:9.5pt;font-weight:400;color:#333}
table{width:100%;border-collapse:collapse;table-layout:fixed}
th,td{border:1px solid #444;padding:1.2mm 1.5mm;vertical-align:top;word-wrap:break-word;overflow-wrap:anywhere}
th{font-size:8pt;font-weight:600;background:#eee;text-align:center;vertical-align:middle;word-break:normal;overflow-wrap:normal;hyphens:manual}
thead tr+tr th{font-size:7pt;padding:.8mm .3mm}td{font-size:11pt;height:15mm}td.c{text-align:center;white-space:nowrap;padding-left:.5mm;padding-right:.5mm}td.aa{font-weight:700;font-size:13pt;text-align:center}
td.done{color:#999;font-style:italic;font-size:9.5pt}td.cancel{font-weight:700;letter-spacing:.05em}
.chg{display:block;font-size:8.5pt;font-weight:700;color:#000;border:1px solid #000;padding:0 1mm;margin-bottom:1mm;width:max-content}
.foot{margin-top:2mm;font-size:8.5pt;color:#333}
h1 .test{border:2px solid #000;padding:0 2mm;margin-right:2mm;letter-spacing:.1em}.screen{background:#FDF3CF;border:1px solid #EAD48A;border-radius:6px;padding:8px 12px;margin:0 0 10px;font-size:10pt}
@media print{h1 .test{border:2px solid #000;padding:0 2mm;margin-right:2mm;letter-spacing:.1em}.screen{display:none}}
'''

LEFT = [('Α/Α', 7), ('Χρονολογία παραλαβής', 0, ('Μέρα', 'Μήνας', 'Έτος')), ('Αριθμός εισερχομένου εγγράφου', 17),
        ('Χρονολογία εγγράφου', 0, ('Μέρα', 'Μήνας', 'Έτος')), ('Τόπος στον οποίο εκδόθηκε', 16), ('Αρχή που το έχει εκδώσει', 28),
        ('Περίληψη εισερχομένου εγγράφου', 62), ('Διεύθυνση, Τμήμα, Γραφείο ή Πρόσωπο για το οποίο εκδόθηκε', 30)]
RIGHT = [('Α/Α', 7), ('Αρχή προς την οποία απευθύνεται', 34), ('Περίληψη εξερχομένου εγγράφου', 70), ('Χρονολογία εξερχομένου', 0, ('Μέρα', 'Μήνας', 'Έτος')),
         ('Χρονολογία διεκπεραίωσης', 0, ('Μέρα', 'Μήνας', 'Έτος')), ('Αριθμός διεκπεραίωσης', 16), ('Σχετικοί αριθμοί', 18),
         ('Φάκελος αρχείου', 16), ('Παρατηρήσεις', 26)]
DATE_W = (6, 7, 10)   # μέρα, μήνας, έτος


def esc(v):
    return html.escape(str(v or ''))


def _head(cols):
    top, sub, widths = [], [], []
    for c in cols:
        if len(c) == 3:
            top.append('<th colspan="3">%s</th>' % esc(c[0])); sub += ['<th>%s</th>' % esc(x) for x in c[2]]; widths += list(DATE_W)
        else:
            top.append('<th rowspan="2">%s</th>' % esc(c[0])); widths.append(c[1])
    total = sum(widths)
    cg = ''.join('<col style="width:%.2f%%">' % (100.0 * w / total) for w in widths)
    return '<colgroup>%s</colgroup><thead><tr>%s</tr><tr>%s</tr></thead>' % (cg, ''.join(top), ''.join(sub))


def _date_cells(s, cls=''):
    return ''.join('<td class="c%s">%s</td>' % (cls, x) for x in core.dmy(s))


def _chg(e, side):
    return '<span class="chg">ΔΙΟΡΘΩΣΗ στο βιβλίο</span>' if (e.get('changed_after_copy') or {}).get(side) else ''


def _left_row(e, pending):
    if e['cancelled'] and 'in' in pending:
        return ('<tr><td class="aa">%d</td><td colspan="11" class="cancel">%sΑΚΥΡΟ%s</td></tr>'
                % (e['aa'], _chg(e, 'in'), (' — ' + esc(e['cancel_reason'])) if e['cancel_reason'] else ''))
    x = e.get('in')
    if not x:
        return '<tr><td class="aa">%d</td>%s</tr>' % (e['aa'], '<td></td>' * 11)
    if 'in' not in pending:
        return '<tr><td class="aa">%d</td><td colspan="11" class="done">έχει ήδη γραφτεί στο βιβλίο</td></tr>' % e['aa']
    return ('<tr><td class="aa">%d</td>%s<td>%s</td>%s<td>%s</td><td>%s</td><td>%s%s</td><td>%s</td></tr>'
            % (e['aa'], _date_cells(x['received']), esc(x['number']), _date_cells(x['doc_date']), esc(x['place']), esc(x['authority']),
               _chg(e, 'in'), esc(x['summary']), esc(x['given_to'])))


def _right_row(e, pending):
    x = e.get('out')
    if e['cancelled'] and not x:
        return '<tr><td class="aa">%d</td><td colspan="12" class="done">(άκυρο — μόνο στην αριστερή σελίδα)</td></tr>' % e['aa']
    if not x:
        return '<tr><td class="aa">%d</td>%s</tr>' % (e['aa'], '<td></td>' * 12)
    if 'out' not in pending:
        return '<tr><td class="aa">%d</td><td colspan="12" class="done">έχει ήδη γραφτεί στο βιβλίο</td></tr>' % e['aa']
    notes = esc(x['notes']) + ((' ΑΚΥΡΟ' if not x['notes'] else ' — ΑΚΥΡΟ') if e['cancelled'] else '')
    return ('<tr><td class="aa">%d</td><td>%s</td><td>%s%s</td>%s%s<td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'
            % (e['aa'], esc(x['to']), _chg(e, 'out'), esc(x['summary']), _date_cells(x['out_date']), _date_cells(x['done_date']),
               esc(x['done_number']), esc(x['related']), esc(x['folder']), notes))


def copy_sheet(key, entries, school, rows=9, test=False):
    """entries: οι εγγραφές προς αντιγραφή (σε αύξουσα σειρά α/α)."""
    entries = sorted(entries, key=lambda e: e['aa'])
    name = school.get('name') or 'Σχολείο'
    tag = '<span class="test">ΔΟΚΙΜΗ</span>' if test else ''
    pages = []
    if not entries:
        pages.append('<div class="page"><h1>Φύλλο αντιγραφής πρωτοκόλλου %s</h1><p>Δεν υπάρχουν εγγραφές προς αντιγραφή.</p></div>' % esc(key))
    chunks = [entries[i:i + rows] for i in range(0, len(entries), rows)]
    for n, ch in enumerate(chunks, 1):
        rng = 'α/α %d–%d' % (ch[0]['aa'], ch[-1]['aa']) if len(ch) > 1 else 'α/α %d' % ch[0]['aa']
        for side, cols, title in (('in', LEFT, 'ΑΡΙΣΤΕΡΗ σελίδα — Εισερχόμενα'), ('out', RIGHT, 'ΔΕΞΙΑ σελίδα — Εξερχόμενα / διεκπεραίωση')):
            body = ''.join((_left_row if side == 'in' else _right_row)(e, protocol.pending_sides(e)) for e in ch)
            pages.append('<div class="page"><h1><span>%sΠρωτόκολλο %s · %s</span><small>%s · %s · ομάδα %d/%d</small></h1>'
                         '<table>%s<tbody>%s</tbody></table><div class="foot">%s — Φύλλο αντιγραφής από το ηλεκτρονικό βοηθητικό πρωτόκολλο. '
                         'Το επίσημο είναι το χειρόγραφο βιβλίο. Εκτύπωση %s.</div></div>'
                         % (tag, esc(key), title, esc(name), rng, n, len(chunks), _head(cols), body, esc(name), core.date_gr(core.today())))
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>Φύλλο αντιγραφής %s</title><style>%s</style>'
            '<body><div class="screen">Εκτύπωση οριζόντια (A4). Κάθε ομάδα τυπώνεται σε δύο σελίδες: αριστερή και δεξιά του βιβλίου. '
            'Μετά την αντιγραφή πατήστε «Σημείωση ως αντιγραμμένα» στην εφαρμογή.</div>%s</body></html>') % (esc(key), CSS, ''.join(pages))


def register(key, entries, school, test=False):
    """Πλήρης κατάλογος του έτους (για αρχείο), σε μία γραμμή ανά α/α."""
    rows = []
    for e in sorted(entries, key=lambda e: e['aa']):
        i, o = e.get('in') or {}, e.get('out') or {}
        rows.append('<tr><td class="aa">%d</td><td>%s</td><td>%s</td><td>%s%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            e['aa'], core.date_gr(i.get('received', '')), esc(i.get('authority')), '<b>ΑΚΥΡΟ</b> ' if e['cancelled'] else '', esc(i.get('summary')),
            core.date_gr(o.get('out_date', '')), esc(o.get('to')), esc(o.get('summary'))))
    head = ('<colgroup><col style="width:6%"><col style="width:9%"><col style="width:17%"><col style="width:27%"><col style="width:9%">'
            '<col style="width:13%"><col style="width:19%"></colgroup><thead><tr><th>Α/Α</th><th>Παραλαβή</th><th>Αρχή έκδοσης</th>'
            '<th>Περίληψη εισερχομένου</th><th>Εξερχόμενο</th><th>Προς</th><th>Περίληψη εξερχομένου</th></tr></thead>')
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>Πρωτόκολλο %s</title><style>%s td{height:auto;font-size:9.5pt}</style>'
            '<body><h1><span>%sΠρωτόκολλο %s</span><small>%s · εκτύπωση %s</small></h1><table>%s<tbody>%s</tbody></table></body></html>'
            % (esc(key), CSS, '<span class="test">ΔΟΚΙΜΗ</span>' if test else '', esc(key), esc(school.get('name')), core.date_gr(core.today()), head, ''.join(rows)))
