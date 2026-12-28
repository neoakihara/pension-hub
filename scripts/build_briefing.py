import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

KST = timezone(timedelta(hours=9))
OUT_PATH = os.path.join("data", "briefing.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

MAIN_INDICES = [
    {"name": "KOSPI", "stooq": "^kospi", "yahoo": "^KS11", "fmt": "{:,.2f}", "note": "코스피 지수"},
    {"name": "KOSDAQ", "stooq": "^kosdaq", "yahoo": "^KQ11", "fmt": "{:,.2f}", "note": "코스닥 지수"},
    {"name": "S&P500", "stooq": "^spx", "yahoo": "^GSPC", "fmt": "{:,.2f}", "note": "S&P 500"},
    {"name": "NASDAQ", "stooq": "^ndq", "yahoo": "^IXIC", "fmt": "{:,.2f}", "note": "나스닥 종합"},
    {"name": "USD/KRW", "stooq": "usdkrw", "yahoo": "KRW=X", "fmt": "{:,.2f}", "note": "원/달러 환율"},
    {"name": "미채10Y", "stooq": "10yusy.b", "yahoo": "^TNX", "fmt": "{:.2f}%", "is_rate": True, "note": "미국채 10년물"},
]

EXTRA_INDICES = [
    {"name": "필라델피아반도체", "stooq": "^sox", "yahoo": "^SOX", "fmt": "{:,.2f}"},
    {"name": "니케이225", "stooq": "^nkx", "yahoo": "^N225", "fmt": "{:,.2f}"},
    {"name": "WTI 유가", "stooq": "cl.f", "yahoo": "CL=F", "fmt": "{:,.2f}"},
    {"name": "VIX", "stooq": "^vix", "yahoo": "^VIX", "fmt": "{:.2f}"},
]

RSS_QUERIES = [
    ("매크로·금리", "미국 기준금리 OR 국채 금리 OR 원달러 환율"),
    ("국내증시", "코스피 마감 OR 코스닥 시황"),
    ("해외증시", "나스닥 마감 OR S&P500"),
    ("퇴직연금·ETF", "퇴직연금 ETF OR DC IRP"),
    ("수급·체크", "외국인 기관 순매수 OR 리밸런싱"),
]

OFFICIAL_KEYWORDS = ("한국은행", "금융위원회", "금융감독원", "기획재정부", "고용노동부", "한국거래소", "연합인포맥스", "KDI", "통계청")


def fetch_url(url: str, timeout: int = 12, retries: int = 2) -> bytes:
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise last_err


def build_index_item(cfg: dict, price: float, prev: float) -> dict:
    if cfg.get("is_rate"):
        diff = price - prev
        change_pct = f"{diff:+.2f}%p"
    else:
        pct = ((price - prev) / prev * 100) if prev else 0.0
        diff = pct
        change_pct = f"{pct:+.2f}%"

    if diff > 0.0001:
        direction = "up"
    elif diff < -0.0001:
        direction = "down"
    else:
        direction = "flat"

    item = {
        "name": cfg["name"],
        "value": cfg["fmt"].format(price),
        "change_pct": change_pct,
        "direction": direction,
    }
    if cfg.get("note"):
        item["note"] = cfg["note"]
    return item


def fetch_stooq_index(cfg: dict) -> dict | None:
    sym = cfg.get("stooq")
    if not sym:
        return None
    url = f"https://stooq.com/q/l/?s={urllib.parse.quote(sym)}&f=sd2t2ohlcvn&h&e=csv"
    try:
        raw = fetch_url(url, timeout=10, retries=1).decode("utf-8", errors="replace").strip()
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if len(lines) < 2:
            return None
        cols = lines[1].split(",")
        if len(cols) < 7:
            return None
        open_v = float(cols[3])
        close_v = float(cols[6])
        if close_v <= 0:
            return None
        prev_v = open_v if open_v > 0 else close_v
        return build_index_item(cfg, close_v, prev_v)
    except Exception as e:
        print(f"[WARN] stooq failed for {cfg['name']}: {e}")
        return None


def fetch_yahoo_index(cfg: dict) -> dict | None:
    symbol = urllib.parse.quote(cfg["yahoo"], safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=1d"
    try:
        raw = fetch_url(url, timeout=10, retries=1)
        data = json.loads(raw.decode("utf-8"))
        result = data["chart"]["result"][0]
        meta = result.get("meta", {})
        closes = [c for c in result["indicators"]["quote"][0].get("close", []) if c is not None]

        price = meta.get("regularMarketPrice")
        if price is None and closes:
            price = closes[-1]

        prev = meta.get("chartPreviousClose")
        if len(closes) >= 2:
            prev = closes[-2]
        elif prev is None:
            prev = price

        if price is None:
            return None
        return build_index_item(cfg, float(price), float(prev))
    except Exception as e:
        print(f"[WARN] yahoo failed for {cfg['name']}: {e}")
        return None


def fetch_index(cfg: dict) -> dict | None:
    item = fetch_stooq_index(cfg)
    if item:
        return item
    time.sleep(0.8)
    return fetch_yahoo_index(cfg)


def strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    clean = html.unescape(clean)
    return re.sub(r"\s+", " ", clean).strip()


def classify_trust(tag: str, source: str) -> str:
    if any(k in source for k in OFFICIAL_KEYWORDS):
        return "official"
    if tag == "수급·체크":
        return "check"
    return "press"


def fetch_rss_news(tag: str, query: str, limit: int = 4) -> list[dict]:
    encoded = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    items = []
    try:
        raw = fetch_url(url, timeout=12, retries=2)
        root = ET.fromstring(raw)
        for entry in root.findall("./channel/item"):
            title_raw = entry.findtext("title", default="").strip()
            link = entry.findtext("link", default="#").strip()
            pub_raw = entry.findtext("pubDate", default="").strip()
            desc_raw = entry.findtext("description", default="")

            source_el = entry.find("source")
            source = source_el.text.strip() if source_el is not None and source_el.text else "뉴스"

            title = title_raw
            if " - " in title_raw:
                parts = title_raw.rsplit(" - ", 1)
                title = parts[0].strip()
                if not source or source == "뉴스":
                    source = parts[1].strip()

            summary = strip_html(desc_raw)
            if not summary or summary.startswith(title[:20]):
                summary = f"{source} 보도 기준 주요 이슈입니다. 세부 내용과 수치는 원문 기사에서 확인하세요."
            elif len(summary) > 140:
                summary = summary[:137].rstrip() + "..."

            time_str = ""
            if pub_raw:
                try:
                    dt = parsedate_to_datetime(pub_raw).astimezone(KST)
                    time_str = dt.strftime("%m/%d %H:%M KST")
                except Exception:
                    time_str = ""

            items.append({
                "tag": tag,
                "trust": classify_trust(tag, source),
                "time": time_str,
                "title": title,
                "summary": summary,
                "source": source,
                "url": link,
            })
            if len(items) >= limit:
                break
    except Exception as e:
        print(f"[WARN] RSS fetch failed for {tag}: {e}")
    return items


def build_summary_and_talk(indices: list[dict], news: list[dict]) -> tuple[list[str], str]:
    idx_map = {x["name"]: x for x in indices}
    lines = []

    if "KOSPI" in idx_map and "KOSDAQ" in idx_map:
        lines.append(
            f"국내 증시는 KOSPI {idx_map['KOSPI']['value']}({idx_map['KOSPI']['change_pct']}), "
            f"KOSDAQ {idx_map['KOSDAQ']['value']}({idx_map['KOSDAQ']['change_pct']}) 흐름."
        )
    if "USD/KRW" in idx_map and "미채10Y" in idx_map:
        lines.append(
            f"원/달러 환율 {idx_map['USD/KRW']['value']}({idx_map['USD/KRW']['change_pct']}), "
            f"미국채 10년물 {idx_map['미채10Y']['value']}({idx_map['미채10Y']['change_pct']})."
        )
    if news:
        lines.append(f"주요 체크 이슈: {news[0]['title']}")

    if not lines:
        lines = ["지표 및 뉴스 데이터를 갱신 중입니다. 원문 및 공식 공시를 함께 확인하세요."]

    rate_dir = idx_map.get("미채10Y", {}).get("direction", "flat")
    if rate_dir == "up":
        talk = "“금리 상승 압력이 이어지는 구간입니다. 단기 수익률 추격보다 채권·안전자산 비중과 만기 구조를 함께 점검해 보세요.”"
    elif rate_dir == "down":
        talk = "“시장 금리 변동성이 완화되는 흐름입니다. 연금 계좌의 위험자산·안전자산 균형을 정기적으로 리밸런싱하기 좋은 시점입니다.”"
    else:
        talk = "“단기 지표 등락에 일희일비하기보다, 금리·환율 방향을 확인하며 연금 계좌의 장기 자산배분 기준을 지키는 것이 유리합니다.”"

    return lines[:3], talk


def load_existing() -> dict:
    if os.path.exists(OUT_PATH):
        try:
            with open(OUT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def main():
    prev = load_existing()
    now_kst = datetime.now(KST).strftime("%Y-%m-%d %H:%M")

    indices = []
    prev_idx_map = {x["name"]: x for x in prev.get("indices", [])}
    for cfg in MAIN_INDICES:
        item = fetch_index(cfg) or prev_idx_map.get(cfg["name"])
        if item:
            indices.append(item)
        time.sleep(0.4)

    extra_indices = []
    prev_ext_map = {x["name"]: x for x in prev.get("extra_indices", [])}
    for cfg in EXTRA_INDICES:
        item = fetch_index(cfg) or prev_ext_map.get(cfg["name"])
        if item:
            extra_indices.append(item)
        time.sleep(0.4)

    news = []
    for tag, q in RSS_QUERIES:
        news.extend(fetch_rss_news(tag, q, limit=4))
        time.sleep(0.8)

    if not news and prev.get("rumors_and_notes"):
        news = prev["rumors_and_notes"]

    brief_summary, talk_script = build_summary_and_talk(indices, news)

    payload = {
        "updated_at_kst": now_kst,
        "indices": indices,
        "extra_indices": extra_indices,
        "brief_summary": brief_summary,
        "talk_script": talk_script,
        "rumors_and_notes": news,
    }

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"[OK] Saved {OUT_PATH} (indices={len(indices)}, extra={len(extra_indices)}, news={len(news)})")


if __name__ == "__main__":
    main()

