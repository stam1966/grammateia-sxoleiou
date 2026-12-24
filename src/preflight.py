"""Έλεγχος εκκίνησης: φορτώνονται όλα τα τμήματα της εφαρμογής με το runtime του πακέτου."""
import sys, traceback
from pathlib import Path
root = Path(__file__).resolve().parent.parent
try:
    import core, store, protocol, sheet, leaves, docgen, eforms, nomothesia, compose, preview, inbox, students, metafora, cloud, parousiologio, oloimero, imerologio, anafores, symmetoxes, analipsi, koinotypa, lawshare, ekp_myschool, anaplirwseis, diavivastika, access, draseis, suite, updater, server
    assert core.number_words(33, 'f') == 'τριάντα τρεις'
    (root / 'data').mkdir(exist_ok=True)
    (root / 'data' / 'diagnostics.txt').write_text('OK\nPython: ' + sys.version + '\nΓραμματεία ' + core.VERSION + '\n', encoding='utf-8')
    print('Runtime: OK', core.VERSION)
except Exception:
    text = traceback.format_exc(); print(text)
    try:
        (root / 'data' / 'diagnostics.txt').write_text(text, encoding='utf-8')
    except OSError:
        pass
    sys.exit(1)
