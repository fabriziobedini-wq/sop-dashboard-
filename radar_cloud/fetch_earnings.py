#!/usr/bin/env python3
"""Date delle trimestrali nei prossimi 7 giorni per le azioni USA dell'universo di Scopri.
Fonte: calendario pubblico Nasdaq, un giorno alla volta. Le azioni europee non sono coperte.
Scrive out/earnings.json = {"ok": bool, "creato": ..., "date": {simbolo TradingView: "AAAA-MM-GG"}}.
Se il calendario non risponde per tutti i giorni feriali, ok = false: la scansione prosegue e lo segnala."""
import datetime as dt, json, os, time
import requests
from fetch_bars import OUT, universe

URL = 'https://api.nasdaq.com/api/calendar/earnings'
HEAD = {'User-Agent': 'Mozilla/5.0 (radar-cloud)', 'Accept': 'application/json'}
GIORNI = 7


def tickers(day):
    """Ticker con la trimestrale in quel giorno, oppure None se il calendario non risponde."""
    for i in range(3):
        try:
            r = requests.get(URL, params={'date': day.isoformat()}, headers=HEAD, timeout=25)
            data = r.json()['data'] if r.ok else None
            if data is not None and 'rows' in data:
                return {x['symbol'].strip().upper() for x in data['rows'] or []}
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass
        time.sleep(2 + 3 * i)
    return None


def main():
    os.makedirs(OUT, exist_ok=True)
    usa = {s.split(':')[1]: s for s in universe() if s.split(':')[0] in ('NASDAQ', 'NYSE')}
    oggi = dt.datetime.now(dt.timezone.utc).date()
    date, mancanti, totale = {}, [], 0
    for n in range(GIORNI + 1):
        day = oggi + dt.timedelta(days=n)
        if day.weekday() >= 5:
            continue
        found = tickers(day)
        if found is None:
            mancanti.append(day.isoformat())
            continue
        totale += len(found)
        for t in found & usa.keys():
            date.setdefault(usa[t], day.isoformat())
    ok = not mancanti
    json.dump({'ok': ok, 'creato': oggi.isoformat(), 'date': date}, open(os.path.join(OUT, 'earnings.json'), 'w'), indent=1)
    print(f'trimestrali: {totale} società nel calendario, {len(date)} nell\'universo del radar {date}; giorni senza risposta: {", ".join(mancanti) or "nessuno"}')


if __name__ == '__main__':
    main()
