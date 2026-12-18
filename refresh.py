"""Daily refresh: downloads Nifty 50 and Nifty 500 data (NSE and BSE prices) from Yahoo Finance
and saves it in the data folder. The stock lists come from NSE's own index files."""
import csv, datetime, io, json, os, subprocess, time, urllib.request
import yfinance as yf

N50_FALLBACK = ["ADANIENT","ADANIPORTS","APOLLOHOSP","ASIANPAINT","AXISBANK","BAJAJ-AUTO",
"BAJFINSV","BAJFINANCE","BEL","BHARTIARTL","CIPLA","COALINDIA","DRREDDY","EICHERMOT",
"ETERNAL","GRASIM","HCLTECH","HDFCBANK","HDFCLIFE","HINDALCO","HINDUNILVR","ICICIBANK",
"INDIGO","INFY","ITC","JIOFIN","JSWSTEEL","KOTAKBANK","LT","M&M","MARUTI","NESTLEIND",
"NTPC","ONGC","POWERGRID","RELIANCE","SBILIFE","SBIN","SHRIRAMFIN","SUNPHARMA","TATACONSUM",
"TATASTEEL","TCS","TECHM","TITAN","TRENT","ULTRACEMCO","WIPRO"]
URLS = ["https://nsearchives.nseindia.com/content/indices/{}",
        "https://archives.nseindia.com/content/indices/{}"]

def index_list(fname):
    for u in URLS:
        try:
            req = urllib.request.Request(u.format(fname), headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"})
            txt = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig")
            rows = [(r["Symbol"].strip(), (r.get("Industry") or "").strip())
                    for r in csv.DictReader(io.StringIO(txt)) if r.get("Symbol")]
            if rows:
                return rows
        except Exception as e:
            print("could not get", fname, "from", u, e)
    return []

def bars(df, n):
    df = df.dropna(subset=["Open", "High", "Low", "Close"]).fillna({"Volume": 0})
    return [[round(float(r.Open), 2), round(float(r.High), 2), round(float(r.Low), 2),
             round(float(r.Close), 2), int(r.Volume)] for r in df.itertuples()][-n:]

def batch(symbols, period, interval, n, minlen):
    out = {}
    for i in range(0, len(symbols), 40):
        chunk = symbols[i:i + 40]
        try:
            df = yf.download(chunk, period=period, interval=interval, group_by="ticker",
                             progress=False, threads=True)
        except Exception as e:
            print("  download failed:", e)
            continue
        names = set(df.columns.get_level_values(0)) if getattr(df.columns, "nlevels", 1) > 1 else set()
        for t in chunk:
            try:
                sub = df[t] if t in names else (df if len(chunk) == 1 else None)
                if sub is None:
                    continue
                b = bars(sub, n)
                if len(b) >= minlen:
                    out[t] = b
            except Exception:
                pass
    return out

def fundamentals(sym):
    for a in range(3):
        try:
            info = yf.Ticker(sym + ".NS").info
            if info and len(info) > 5:
                return info
        except Exception:
            time.sleep(3 * (a + 1))
    return {}

def record(sym, industry, info):
    pe, pb = info.get("trailingPE"), info.get("priceToBook")
    roe, eg = info.get("returnOnEquity"), info.get("earningsGrowth")
    nf = not info or (pe is None and pb is None and roe is None)
    sector = industry or info.get("sector") or "Other"
    fin = "financ" in sector.lower() or info.get("sector") == "Financial Services"
    if nf:   # no fundamentals available: neutral values, flagged so the app can say so
        r = {"pe": 25, "pb": 3, "roe": 12, "de": None if fin else 0.5, "pg": 5, "dy": 1, "nf": 1}
    else:
        r = {"pe": round(pe or 99, 1), "pb": round(pb or 0, 1), "roe": round((roe or 0) * 100, 1),
             "de": None if fin else round((info.get("debtToEquity") or 0) / 100, 2),
             "pg": round((eg or 0) * 100, 1),
             "dy": round((info.get("trailingAnnualDividendYield") or 0) * 100, 2)}
    r.update({"s": sym, "n": info.get("shortName") or sym, "sec": sector})
    return r

def main():
    n50 = index_list("ind_nifty50list.csv") or [(s, "") for s in N50_FALLBACK]
    n500 = index_list("ind_nifty500list.csv")
    n50set = {s for s, _ in n50}
    rest = [(s, i) for s, i in n500 if s not in n50set]
    if not rest:
        print("Nifty 500 list not available this time. Only the Nifty 50 files will be updated.")
    recs = {}
    for group in (n50, rest):
        for sym, ind in group:
            recs[sym] = record(sym, ind, fundamentals(sym))
            time.sleep(0.4)
            if len(recs) % 50 == 0:
                print("fundamentals done:", len(recs))
    os.makedirs("data", exist_ok=True)
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    stamp = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    ist = now_utc.astimezone(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    asof = "Daily data, updated " + ist.strftime("%d %b %Y, %I:%M %p") + " IST"
    counts = {}
    for ex, suffix in (("nse", ".NS"), ("bse", ".BO")):
        syms = [s + suffix for s in recs]
        d = batch(syms, "2y", "1d", 260, 200)
        w = batch(syms, "5y", "1wk", 120, 30)
        h = batch(syms, "60d", "1h", 200, 30)
        for key, group in (("50", n50), ("500", rest)):
            if not group:
                continue
            stocks = []
            for sym, _ in group:
                y = sym + suffix
                if y in d and y in w and y in h:
                    r = dict(recs[sym])
                    r["p"] = d[y][-1][3]
                    r["x"] = {"d": d[y], "w": w[y], "h": h[y]}
                    stocks.append(r)
            name = ex + "-" + key
            counts[name] = len(stocks)
            print(name, len(stocks), "stocks")
            if name == "nse-50" and len(stocks) < 10:
                raise SystemExit("Too few stocks downloaded, keeping the old data")
            if len(stocks) >= 5:
                with open("data/" + name + ".json", "w") as f:
                    json.dump({"asOf": asof, "ts": stamp, "stocks": stocks}, f, separators=(",", ":"))
    idx = {}   # market indices, used for the market direction on the Market page
    for key, ysym in (("nifty50", "^NSEI"), ("nifty500", "^CRSLDX"), ("sensex", "^BSESN")):
        try:
            b = bars(yf.Ticker(ysym).history(period="2y", interval="1d"), 260)
            if len(b) >= 200:
                idx[key] = [x[3] for x in b]
        except Exception as e:
            print("index not available:", ysym, e)
    files = [n for n in ("nse-50", "nse-500", "bse-50", "bse-500") if os.path.exists("data/" + n + ".json")]
    with open("data.json", "w") as f:
        json.dump({"ts": stamp, "asOf": asof, "files": files, "counts": counts, "idx": idx}, f)
    subprocess.run(["git", "add", "-A", "data"], check=False)   # so the workflow commits the data folder too
    print("Saved:", counts)

main()
