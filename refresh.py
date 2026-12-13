"""Daily refresh: downloads Nifty 50 data (NSE and BSE) from Yahoo Finance and writes data.json.
To change the stock list, edit TICKERS below (NSE symbols, without .NS)."""
import json, time, datetime
import yfinance as yf

TICKERS = ["ADANIENT","ADANIPORTS","APOLLOHOSP","ASIANPAINT","AXISBANK","BAJAJ-AUTO",
"BAJFINSV","BAJFINANCE","BEL","BHARTIARTL","CIPLA","COALINDIA","DRREDDY","EICHERMOT",
"ETERNAL","GRASIM","HCLTECH","HDFCBANK","HDFCLIFE","HINDALCO","HINDUNILVR","ICICIBANK",
"INDIGO","INFY","ITC","JIOFIN","JSWSTEEL","KOTAKBANK","LT","M&M","MARUTI","NESTLEIND",
"NTPC","ONGC","POWERGRID","RELIANCE","SBILIFE","SBIN","SHRIRAMFIN","SUNPHARMA","TATACONSUM",
"TATASTEEL","TCS","TECHM","TITAN","TRENT","ULTRACEMCO","WIPRO"]

def bars(df, n):
    df = df.dropna(subset=["Open", "High", "Low", "Close"]).fillna({"Volume": 0})
    return [[round(float(r.Open), 2), round(float(r.High), 2), round(float(r.Low), 2),
             round(float(r.Close), 2), int(r.Volume)] for r in df.itertuples()][-n:]

def get(symbol):
    try:
        tk = yf.Ticker(symbol)
        d = bars(tk.history(period="2y", interval="1d"), 260)
        w = bars(tk.history(period="5y", interval="1wk"), 120)
        h = bars(tk.history(period="60d", interval="1h"), 200)
        if len(d) < 200 or len(w) < 30 or len(h) < 30:
            return None
        return {"d": d, "w": w, "h": h}
    except Exception as e:
        print("  no data for", symbol, e)
        return None

stocks = []
for t in TICKERS:
    try:
        info = yf.Ticker(t + ".NS").info
        nse = get(t + ".NS")
        bse = get(t + ".BO")
        if not nse and not bse:
            print("skipped:", t)
            continue
        sector = info.get("sector") or "Other"
        bank = sector == "Financial Services"
        price = (nse or bse)["d"][-1][3]
        rec = {
            "s": t,
            "n": info.get("shortName") or t,
            "sec": sector,
            "p": price,
            "pe": round(info.get("trailingPE") or 99, 1),
            "pb": round(info.get("priceToBook") or 0, 1),
            "roe": round((info.get("returnOnEquity") or 0) * 100, 1),
            "de": None if bank else round((info.get("debtToEquity") or 0) / 100, 2),
            "pg": round((info.get("earningsGrowth") or 0) * 100, 1),
            "dy": round((info.get("trailingAnnualDividendYield") or 0) * 100, 2),
        }
        if nse: rec["nse"] = nse
        if bse: rec["bse"] = bse
        stocks.append(rec)
        print("ok:", t, "NSE" if nse else "-", "BSE" if bse else "-")
    except Exception as e:
        print("skipped:", t, e)
    time.sleep(0.5)

if len(stocks) < 10:
    raise SystemExit("Too few stocks downloaded, keeping the old data.json")

today = datetime.date.today().isoformat()
with open("data.json", "w") as f:
    json.dump({"asOf": "Daily data, last updated " + today + " after market close", "stocks": stocks}, f, separators=(",", ":"))
print("Saved", len(stocks), "stocks")
