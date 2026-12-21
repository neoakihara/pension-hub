import json
from datetime import datetime, timezone
import yfinance as yf

TICKERS = {
    "bm1": {"label": "S&P 500 지수", "symbol": "^GSPC"},
    "bm2": {"label": "NASDAQ 100 지수", "symbol": "^NDX"},
    "bm3": {"label": "KODEX 200 (KOSPI 200 대체)", "symbol": "069500.KS"},
}

def main():
    series = {}
    for key, info in TICKERS.items():
        df = yf.download(
            info["symbol"],
            period="2y",
            interval="1d",
            progress=False,
            auto_adjust=False,
        )
        rows = []
        if df is not None and not df.empty:
            close_col = df["Close"]
            if hasattr(close_col, "iloc") and getattr(close_col, "ndim", 1) == 2:
                close_col = close_col.iloc[:, 0]
            for idx, val in close_col.dropna().items():
                date_str = idx.strftime("%Y-%m-%d")
                rows.append([date_str, round(float(val), 2)])
        series[key] = {
            "label": info["label"],
            "symbol": info["symbol"],
            "data": rows,
        }

    payload = {
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "series": series,
    }

    with open("benchmarks.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print("benchmarks.json updated:", payload["updatedAt"])

if __name__ == "__main__":
    main()
