#!/usr/bin/env python3
"""
Rimbalzo degli indici USA (SPY e QQQ), regola provata sul 2001-2026.

Entrata: chiusura nel 20% più basso dell'escursione del giorno (IBS < 0,2).
Uscita: prima chiusura sopra il massimo del giorno prima, al più tardi dopo 5 sedute. Nessuno stop.
Si esegue circa un quarto d'ora prima della chiusura di New York. Non invia ordini: dice solo che cosa fare.

Uso:
  python3 indici_oggi.py calcola vecchio.json nuovo.json     legge lo stato, stampa le azioni, scrive il nuovo stato
  python3 indici_oggi.py eseguito nuovo.json SPY 612.34      corregge entrata o uscita con il prezzo eseguito
Il file di stato ha la forma del documento indici/oggi del database del Radar ({} se non esiste).
"""
import json, os, sys, time, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

ASSET = {'SPY': ('S&P 500', 'AMEX:SPY'), 'QQQ': ('Nasdaq 100', 'NASDAQ:QQQ')}
SOGLIA, MAX_SEDUTE, QUOTA, FINESTRA_MIN = 0.2, 5, 10000, 40
NY = ZoneInfo('America/New_York')


def scarica(s):
    u = f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?interval=1d&range=1mo'
    for i in range(4):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30))
            return r['chart']['result'][0]
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    raise SystemExit(f'Yahoo non risponde per {s}: {err}')


def candele(r):
    q = r['indicators']['quote'][0]; o = []
    for i, t in enumerate(r['timestamp']):
        v = [q[k][i] for k in ('high', 'low', 'close')]
        if None not in v:
            o.append({'g': datetime.fromtimestamp(t, NY).strftime('%Y-%m-%d'), 'h': v[0], 'l': v[1], 'c': v[2]})
    return o


def valuta(s, C, reg, oggi, in_finestra, adesso):
    """C: candele, l'ultima è quella di oggi o dell'ultima seduta. Restituisce (stato, azione)."""
    x, ieri = C[-1], C[-2]
    esc = x['h'] - x['l']; ibs = (x['c'] - x['l']) / esc if esc > 0 else None
    st = {'nome': ASSET[s][0], 'simbolo': ASSET[s][1], 'giorno': x['g'], 'prezzo': round(x['c'], 2), 'min': round(x['l'], 2), 'max': round(x['h'], 2),
          'max_ieri': round(ieri['h'], 2), 'ibs': None if ibs is None else round(ibs, 3), 'soglia_prezzo': round(x['l'] + SOGLIA * esc, 2), 'var': round((x['c'] / ieri['c'] - 1) * 100, 2)}
    segnale = ibs is not None and ibs < SOGLIA
    pos = next((r for r in reg if r['asset'] == s and r['stato'] == 'aperta'), None)
    vivo = in_finestra and x['g'] == oggi
    az = None

    def apri():
        n = {'asset': s, 'nome': ASSET[s][0], 'simbolo': ASSET[s][1], 'stato': 'aperta', 'giorno': x['g'], 'aperta_ts': adesso, 'entrata': st['prezzo'],
             'quantita': int(QUOTA // x['c']), 'ibs': st['ibs'], 'sedute': 0, 'prezzo': st['prezzo'], 'risultato_pct': 0.0}
        reg.append(n); return n

    if pos:
        pos['sedute'] = sum(1 for c in C if c['g'] > pos['giorno'])
        pos['prezzo'] = st['prezzo']; pos['risultato_pct'] = round((x['c'] / pos['entrata'] - 1) * 100, 2)
        sopra, scaduta = x['c'] > ieri['h'], pos['sedute'] >= MAX_SEDUTE
        if vivo and pos['sedute'] >= 1 and (sopra or scaduta):
            pos.update(stato='chiusa', chiusa_il=x['g'], uscita=st['prezzo'], motivo='sopra il massimo del giorno prima' if sopra else f'{MAX_SEDUTE} sedute passate')
            if segnale:  # la regola ricompra subito: stessa posizione, nessun ordine
                n = apri(); n['quantita'] = pos['quantita']; az = {'asset': s, 'azione': 'rinnova', 'perche': 'uscita e nuovo segnale nella stessa chiusura: nessun ordine'}
            else:
                az = {'asset': s, 'azione': 'vendi', 'simbolo': pos['simbolo'], 'quantita': pos['quantita'], 'prezzo': st['prezzo'], 'risultato_pct': pos['risultato_pct'], 'perche': pos['motivo']}
    elif vivo and segnale:
        n = apri(); az = {'asset': s, 'azione': 'compra', 'simbolo': n['simbolo'], 'quantita': n['quantita'], 'prezzo': st['prezzo'],
                          'perche': f"prezzo al {ibs * 100:.0f}% dell'escursione di oggi ({x['l']:.2f}-{x['h']:.2f}), sotto la soglia del 20%"}
    st['segnale'] = bool(segnale)
    return st, az


def calcola(vecchio, nuovo):
    doc = json.load(open(vecchio)) if os.path.exists(vecchio) else {}
    reg = doc.get('registro', []); ind = {}; azioni = []; adesso = time.time(); note = set()
    oggi = datetime.fromtimestamp(adesso, NY).strftime('%Y-%m-%d')
    for s in ASSET:
        r = scarica(s); p = r['meta']['currentTradingPeriod']['regular']
        aperto = p['start'] <= adesso < p['end'] and p['end'] - adesso <= FINESTRA_MIN * 60
        C = candele(r)
        if C[-1]['g'] == oggi:  # il prezzo in tempo reale è più fresco della candela
            m = r['meta']['regularMarketPrice']; C[-1].update(c=m, h=max(C[-1]['h'], m), l=min(C[-1]['l'], m))
        note.add('dentro la finestra' if aperto else 'fuori dalla finestra prima della chiusura: nessuna operazione')
        ind[s], a = valuta(s, C, reg, oggi, aperto, int(adesso * 1000))
        if a: azioni.append(a)
    json.dump({'at': int(adesso * 1000), 'indici': ind, 'registro': reg[-200:]}, open(nuovo, 'w'), ensure_ascii=False)
    print(json.dumps({'nota': sorted(note), 'azioni': azioni, 'indici': ind}, ensure_ascii=False, indent=1))


def eseguito(f, s, prezzo):
    d = json.load(open(f)); r = [x for x in d['registro'] if x['asset'] == s][-1]; prezzo = float(prezzo)
    if r['stato'] == 'aperta': r['entrata'] = prezzo; r['risultato_pct'] = round((r['prezzo'] / prezzo - 1) * 100, 2)
    else: r['uscita'] = r['prezzo'] = prezzo; r['risultato_pct'] = round((prezzo / r['entrata'] - 1) * 100, 2)
    json.dump(d, open(f, 'w'), ensure_ascii=False); print(json.dumps(r, ensure_ascii=False))


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'calcola': calcola(*sys.argv[2:])
    elif len(sys.argv) == 5 and sys.argv[1] == 'eseguito': eseguito(*sys.argv[2:])
    else: sys.exit(__doc__)
