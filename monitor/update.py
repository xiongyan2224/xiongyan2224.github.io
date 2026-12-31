"""Daily update: price, filings and news only. The stories never change here; they come from approved.json.   python3 update.py
Price: Yahoo Finance chart data (unofficial). Filings and quarters: SEC EDGAR APIs (free, no key; US-listed filers only).
News: the company's own press release feed (RSS), set in config.json. Only the title, date and link are kept."""
import json, os, sys, urllib.request, datetime, html
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from model import value, solve
here = os.path.dirname(os.path.abspath(__file__)); os.chdir(here)
A, cfg = json.load(open('approved.json')), json.load(open('config.json'))
def read(url, agent):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': agent}), timeout=30) as r: return r.read()
def get(url, agent): return json.loads(read(url, agent))
old = json.load(open('data.json')) if os.path.exists('data.json') else {}
now = datetime.datetime.now(datetime.timezone.utc); errors = []
D = lambda s: datetime.date.fromisoformat(s)

try:
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{A['ticker']}?range=1y&interval=1d", 'Mozilla/5.0')['chart']['result'][0]
    prices = [[datetime.datetime.fromtimestamp(t + r['meta']['gmtoffset'], datetime.timezone.utc).strftime('%Y-%m-%d'), round(c, 2)]
              for t, c in zip(r['timestamp'], r['indicators']['quote'][0]['close']) if c]
except Exception as e: errors.append(f'price: {e}'); prices = old.get('prices', [])

# The SEC asks every program for a contact email. It is read from the setting CONTACT_EMAIL or the file contact.txt, so it need not be public.
contact = os.environ.get('CONTACT_EMAIL') or (open('contact.txt').read().strip() if os.path.exists('contact.txt') else '') or cfg.get('contact', '')
if '@' not in contact: sys.exit('No contact email: write your email in contact.txt, then run again.')
ua = f"Course monitor {contact}"
ITEMS = {'1.01': 'New agreement', '1.02': 'Agreement ended', '2.01': 'Deal completed', '2.02': 'Results', '2.03': 'New debt', '2.05': 'Restructuring', '2.06': 'Impairment',
         '3.02': 'Share sale', '4.02': 'Past accounts not reliable', '5.02': 'Directors or officers', '5.07': 'Shareholder vote', '7.01': 'Investor update', '8.01': 'Other event'}
def sec(cik, forms):
    f = get(f"https://data.sec.gov/submissions/CIK{str(cik).zfill(10)}.json", ua)['filings']['recent']
    return [dict(date=d, form=m, items=i, what=', '.join(ITEMS[x] for x in i.split(',') if x in ITEMS), url=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{a.replace('-', '')}/{p}")
            for d, m, a, p, i in zip(f['filingDate'], f['form'], f['accessionNumber'], f['primaryDocument'], f['items']) if m in forms]
try: filings = sec(A['cik'], ('8-K', '10-Q', '10-K', '20-F', '6-K'))[:12]
except Exception as e: errors.append(f'filings: {e}'); filings = old.get('filings', [])

# Companies to watch: the latest filing with results (a results 8-K, 10-Q or 10-K; 6-K and 20-F for foreign companies)
watch, seen = [], {w['name']: w for w in old.get('watch', [])}
for w in cfg.get('watch', []):
    try:
        x = next(x for x in sec(w['cik'], ('8-K', '10-Q', '10-K', '20-F', '6-K')) if x['form'] != '8-K' or '2.02' in x['items'])
        watch.append(dict(name=w['name'], date=x['date'], form=x['form'], url=x['url']))
    except Exception as e:
        errors.append(f"watch {w['name']}: {e}")
        if w['name'] in seen: watch.append(seen[w['name']])

def press(url):
    out = []
    for x in ET.fromstring(read(url, 'Mozilla/5.0')).iter():
        if x.tag.split('}')[-1] not in ('item', 'entry'): continue
        k = {}
        for y in x: k.setdefault(y.tag.split('}')[-1], y)
        text = lambda *n: next((k[i].text.strip() for i in n if i in k and k[i].text and k[i].text.strip()), '')
        link, when = text('link') or (k['link'].get('href', '') if 'link' in k else ''), text('pubDate', 'published', 'updated', 'date')
        try: day = (datetime.datetime.fromisoformat(when.replace('Z', '+00:00')) if when[:4].isdigit() else parsedate_to_datetime(when)).strftime('%Y-%m-%d')
        except (ValueError, TypeError): continue
        title = ' '.join(html.unescape(text('title')).split())
        if title and link.startswith('http'): out.append(dict(date=day, source='Company news', title=title, url=link.replace('http://', 'https://', 1)))
    if not out: raise ValueError('no items in the feed')
    return out
releases = []
if cfg.get('news_rss'):
    try: releases = press(cfg['news_rss'])
    except Exception as e: errors.append(f'news: {e}'); releases = [x for x in old.get('news', []) if x['source'] == 'Company news']
# An 8-K filed on the day of a press release is usually the same news, so only the release is listed.
days = {x['date'] for x in releases}
news = releases + [dict(date=x['date'], source=x['form'], title=x['what'] or 'Company filing', url=x['url']) for x in filings if x['form'] in ('8-K', '6-K') and x['date'] not in days]
news = sorted(news, key=lambda x: x['date'], reverse=True)[:8]

def quarters():
    facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{str(A['cik']).zfill(10)}.json", ua)['facts']['us-gaap']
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
            news=news, watch=[dict(w, new=w['date'] > A['filings_read_to']) for w in watch], links=cfg.get('links', []), peer_note=cfg.get('peer_note', ''),
            errors=errors, prices=prices, stories=out, quarters=qs, filings=filings, waiting=[x for x in filings if x['date'] > A['filings_read_to']])
json.dump(data, open('data.json', 'w'), indent=1)
print(data['checked'], 'price', prices[-1:] , [(s['name'], s['value'], s['implied_margin']) for s in out], 'waiting', len(data['waiting']), 'news', len(news), 'quarters', len(qs), errors)
