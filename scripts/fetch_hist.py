"""차트용 실제 캔들(시가·고가·저가·종가·거래량)을 야후 파이낸스에서 받아 종목별 JSON으로 저장.
사용: python scripts/fetch_hist.py intraday|long   (OUTDIR 환경변수, 기본 hist)
  intraday: 1분봉(오늘), 1시간봉(최근 1개월)
  long    : 일봉(최근 2년), 월봉(상장 이후 전체)  → 연봉은 사이트에서 월봉을 묶어서 만듦
파일: OUTDIR/h/<티커>.json = {"m":[[시각,시,고,저,종,거래량],...], "h":[...], "d":[...], "mo":[...]}"""
import json, os, re, sys, time, concurrent.futures as cf, urllib.request

MODE = sys.argv[1] if len(sys.argv) > 1 else 'intraday'
OUT = os.path.join(os.environ.get('OUTDIR', 'hist'), 'h')
os.makedirs(OUT, exist_ok=True)
html = open('index.html', encoding='utf-8').read()
ROW = re.compile(r"\['([^']+)','[^']*','[^']*',[-\d.]+,[^,\]]+,[^,\]]+,'(\w+)'(?:,'([^']+)',[-\d.]+)?\]")
SUF = {'kospi': '.KS', 'kosdaq': '.KQ', 'nikkei': '.T'}
syms = {}
for t, g, under in ROW.findall(html):
    if g == 'bond':
        continue
    syms[t] = 'BTC-USD' if g == 'coin' else (t + SUF[g] if g in SUF else t.replace('.', '-'))
UA = {'User-Agent': 'nasdaq-game-chart-sync/1.0'}
FRAMES = {'intraday': [('m', '1d', '1m'), ('h', '1mo', '60m')],
          'long': [('d', '2y', '1d'), ('mo', 'max', '1mo')]}[MODE]


def rnd(v):
    if v is None:
        return None
    return round(v, 2) if abs(v) >= 1 else round(v, 5)


def candles(y, rng, itv):
    for host in ('query1', 'query2'):
        try:
            url = f'https://{host}.finance.yahoo.com/v8/finance/chart/{y}?range={rng}&interval={itv}'
            r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))['chart']['result'][0]
            ts = r.get('timestamp') or []
            q = r['indicators']['quote'][0]
            out = []
            for k, t in enumerate(ts):
                o, h, l, c, v = (q[f][k] for f in ('open', 'high', 'low', 'close', 'volume'))
                if None in (o, h, l, c):
                    continue
                out.append([t, rnd(o), rnd(h), rnd(l), rnd(c), int(v or 0)])
            # 야후는 맨 끝에 '지금' 시점 캔들을 따로 붙여 줄 때가 있어 같은 기간 캔들과 합침
            gap = {'1m': 60, '60m': 3600, '1d': 86400}.get(itv)
            ym = lambda s: time.strftime('%Y-%m', time.gmtime(s + 9 * 3600))
            if len(out) >= 2 and (out[-1][0] - out[-2][0] < gap if gap else ym(out[-1][0]) == ym(out[-2][0])):
                p, l2 = out[-2], out.pop()
                out[-1] = [p[0], p[1], max(p[2], l2[2]), min(p[3], l2[3]), l2[4], p[5] + l2[5]]
            return out
        except Exception:
            time.sleep(1.5)
    return None


def work(item):
    t, y = item
    path = os.path.join(OUT, t + '.json')
    try:
        cur = json.load(open(path, encoding='utf-8'))
    except Exception:
        cur = {}
    got = 0
    for key, rng, itv in FRAMES:
        c = candles(y, rng, itv)
        if c:
            cur[key] = c
            got += 1
        time.sleep(.15)
    if got:
        json.dump(cur, open(path, 'w', encoding='utf-8'), separators=(',', ':'))
    return got


with cf.ThreadPoolExecutor(4) as ex:
    ok = sum(1 for g in ex.map(work, syms.items()) if g)
print(f'{MODE}: {ok}/{len(syms)} 종목')
if ok < 20:
    sys.exit('받아온 종목이 너무 적어요')
