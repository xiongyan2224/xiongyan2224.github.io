"""Daily update: price and filings only. The two stories never change here; they come from approved.json.   python3 update.py
Price: Yahoo Finance chart data (unofficial). Filings and quarters: SEC EDGAR APIs (free, no key; US-listed filers only)."""
import json, os, urllib.request, datetime
from model import value, solve
here = os.path.dirname(os.path.abspath(__file__)); os.chdir(here)
A, cfg = json.load(open('approved.json')), json.load(open('config.json'))
def get(url, agent):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': agent}), timeout=30) as r: return json.load(r)
old = json.load(open('data.json')) if os.path.exists('data.json') else {}
now = datetime.datetime.now(datetime.timezone.utc); errors = []
D = lambda s: datetime.date.fromisoformat(s)

try:
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{A['ticker']}?range=1y&interval=1d", 'Mozilla/5.0')['chart']['result'][0]
    prices = [[datetime.datetime.fromtimestamp(t + r['meta']['gmtoffset'], datetime.timezone.utc).strftime('%Y-%m-%d'), round(c, 2)]
              for t, c in zip(r['timestamp'], r['indicators']['quote'][0]['close']) if c]
except Exception as e: errors.append(f'price: {e}'); prices = old.get('prices', [])

ua = f"Course monitor {cfg['contact']}"
try:
    f = get(f"https://data.sec.gov/submissions/CIK{A['cik']}.json", ua)['filings']['recent']
    filings = [dict(date=d, form=m, url=f"https://www.sec.gov/Archives/edgar/data/{int(A['cik'])}/{a.replace('-', '')}/{p}")
               for d, m, a, p in zip(f['filingDate'], f['form'], f['accessionNumber'], f['primaryDocument']) if m in ('8-K', '10-Q', '10-K', '20-F', '6-K')][:12]
except Exception as e: errors.append(f'filings: {e}'); filings = old.get('filings', [])

def quarters():
    facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{A['cik']}.json", ua)['facts']['us-gaap']
    def series(tags):
        best = {}
        for t in tags:
            got = {}
            for x in facts.get(t, {}).get('units', {}).get('USD', []):
                if 'start' in x: got[x['start'], x['end']] = x['val']
            if got and (not best or max(e for _, e in got) > max(e for _, e in best)): best = got
        n = lambda k: (D(k[1]) - D(k[0])).days
        q = {k[1]: x for k, x in best.items() if 80 <= n(k) <= 100}
        for k, x in best.items():                 # Q4 = full year minus nine months
            if 350 <= n(k) <= 380:
                nine = [y for j, y in best.items() if j[0] == k[0] and 255 <= n(j) <= 290]
                if nine and k[1] not in q: q[k[1]] = x - nine[0]
        return q
    rev, op = series(['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues']), series(['OperatingIncomeLoss'])
    return [[e, rev[e] / 1e6, op[e] / rev[e] if e in op else None] for e in sorted(rev)][-8:]
try: qs = quarters()
except Exception as e: errors.append(f'quarters: {e}'); qs = old.get('quarters', [])

P = prices[-1][1] if prices else None; out = []
for s in A['stories']:
    up = lambda k: {int(t): x for t, x in s[k].items()}
    val = value(s['inputs'], up('growth'), up('margins'))
    assert abs(val - s['workbook_value']) < max(.5, .002 * abs(val)), f"{s['name']}: code {val:.2f}, workbook {s['workbook_value']:.2f}"
    m = solve(lambda z: value(dict(s['inputs'], m=z), up('growth'), up('margins')), P, .001, .99) if P else None
    out.append(dict(name=s['name'], words=s['words'], value=round(val, 2), target_margin=s['inputs']['m'], implied_margin=m,
                    inputs=s['inputs'], growth=s['growth'], margins=s['margins']))
data = dict({k: A[k] for k in ('company', 'ticker', 'cik', 'layer', 'filings_read_to', 'peers', 'log')}, checked=now.strftime('%Y-%m-%d %H:%M UTC'),
            errors=errors, prices=prices, stories=out, quarters=qs, filings=filings, waiting=[x for x in filings if x['date'] > A['filings_read_to']])
json.dump(data, open('data.json', 'w'), indent=1)
print(data['checked'], 'price', prices[-1:] , [(s['name'], s['value'], s['implied_margin']) for s in out], 'waiting', len(data['waiting']), 'quarters', len(qs), errors)
