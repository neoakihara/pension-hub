import csv
import html
import io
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
TD_API_KEY = os.environ.get("TWELVEDATA_API_KEY", "").strip()

MAIN_INDICES = [
    {"name": "KODEX 200", "source": "naver_etf", "code": "069500", "fmt": "{:,.0f}", "note": "국내 대표 ETF"},
    {"name": "KODEX 코스닥150", "source": "naver_etf", "code": "229200", "fmt": "{:,.0f}", "note": "국내 성장주 ETF"},
    {"name": "SPY", "source": "twelvedata", "symbol": "SPY", "fmt": "{:,.2f}", "note": "미국 대표 ETF (S&P500)"},
    {"name": "QQQ", "source": "twelvedata", "symbol": "QQQ", "fmt": "{:,.2f}", "note": "미국 기술주 ETF"},
    {"name": "SCHD", "source": "twelvedata", "symbol": "SCHD", "fmt": "{:,.2f}", "note": "미국 배당성장 ETF"},
    {"name": "BND", "source": "twelvedata", "symbol": "BND", "fmt": "{:,.2f}", "note": "미국 종합채권 ETF"},
]

EXTRA_INDICES = [
    {"name": "필라델피아반도체", "source": "twelvedata", "symbol": "SOX", "fmt": "{:,.2f}"},
    {"name": "니케이225", "source": "twelvedata", "symbol": "N225", "fmt": "{:,.2f}"},
    {"name": "WTI 유가", "source": "twelvedata", "symbol": "WTI/USD", "fmt": "{:,.2f}"},
    {"name": "VIX", "source": "fred", "series": "VIXCLS", "fmt": "{:.2f}"},
]

RSS_QUERIES = [
    ("매크로·금리", "(기준금리 OR 국채금리 OR 환율) when:2d"),
    ("국내증시", "(코스피 OR 코스닥) when:1d"),
    ("해외증시", "(나스닥 OR S&P500 OR 뉴욕증시) when:2d"),
    ("퇴직연금·ETF", "(퇴직연금 OR IRP OR DC형 OR ETF) when:3d"),
    ("수급·체크", "(외국인 순매수 OR 기관 순매수 OR 리밸런싱) when:2d"),
]

OFFICIAL_KEYWORDS = ("한국은행", "금융위원회", "금융감독원", "기획재정부", "고용노동부", "한국거래소", "연합인포맥스", "KDI", "통계청")


def fetch_text(url: str, timeout: int = 12, retries: int = 2) -> str:
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(1.2 * (attempt + 1))
    raise last_err


def to_float(val):
    if val is None:
        return None
    s = str(val).replace(",", "").replace("%", "").strip()
    if not s or s in (".", "N/A", "null"):
        return None
    return float(s)


def format_item(cfg: dict, price: float, prev: float) -> dict:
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


def fetch_naver_index(cfg: dict) -> dict | None:
    code = cfg["code"]
    url = f"https://m.stock.naver.com/api/index/{urllib.parse.quote(code)}/basic"
    try:
        data = json.loads(fetch_text(url))
        price = to_float(data.get("closePrice"))
        diff = to_float(data.get("compareToPreviousClosePrice"))
        if price is None:
            return None
        prev = price - diff if diff is not None else price
        return format_item(cfg, price, prev)
    except Exception as e:
        print(f"[WARN] naver_index failed for {cfg['name']}: {e}")
        return None
def fetch_naver_etf(cfg: dict) -> dict | None:
    code = cfg["code"]
    url = f"https://m.stock.naver.com/api/stock/{urllib.parse.quote(code)}/basic"
    try:
        data = json.loads(fetch_text(url))
        price = to_float(data.get("closePrice"))
        diff = to_float(data.get("compareToPreviousClosePrice"))
        if price is None:
            return None
        prev = price - diff if diff is not None else price
        return format_item(cfg, price, prev)
    except Exception as e:
        print(f"[WARN] naver_etf failed for {cfg['name']}: {e}")
        return None

def fetch_naver_fx(cfg: dict) -> dict | None:
    code = cfg["code"]
    url = f"https://m.stock.naver.com/api/marketindex/exchange/{urllib.parse.quote(code)}"
    try:
        data = json.loads(fetch_text(url))
        price = to_float(data.get("calcPrice") or data.get("closePrice"))
        diff = to_float(data.get("fluctuations") or data.get("compareToPreviousClosePrice"))
        if price is None:
            return None
        prev = price - diff if diff is not None else price
        return format_item(cfg, price, prev)
    except Exception as e:
        print(f"[WARN] naver_fx failed for {cfg['name']}: {e}")
        return None


def fetch_fred(cfg: dict) -> dict | None:
    series = cfg["series"]
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={urllib.parse.quote(series)}"
    try:
        raw = fetch_text(url)
        rows = []
        for row in csv.reader(io.StringIO(raw)):
            if len(row) < 2 or row[0] == "DATE":
                continue
            val = to_float(row[1])
            if val is not None:
                rows.append(val)
        if not rows:
            return None
        price = rows[-1]
        prev = rows[-2] if len(rows) >= 2 else price
        return format_item(cfg, price, prev)
    except Exception as e:
        print(f"[WARN] fred failed for {cfg['name']}: {e}")
        return None


def fetch_twelvedata(cfg: dict) -> dict | None:
    if not TD_API_KEY:
        print(f"[WARN] TWELVEDATA_API_KEY missing for {cfg['name']}")
        return None
    sym = urllib.parse.quote(cfg["symbol"])
    url = f"https://api.twelvedata.com/quote?symbol={sym}&apikey={urllib.parse.quote(TD_API_KEY)}"
    try:
        data = json.loads(fetch_text(url))
        if data.get("status") == "error" or data.get("code"):
            print(f"[WARN] twelvedata error for {cfg['name']}: {data.get('message')}")
            return None
        price = to_float(data.get("close"))
        prev = to_float(data.get("previous_close"))
        if price is None:
            return None
        return format_item(cfg, price, prev if prev is not None else price)
    except Exception as e:
        print(f"[WARN] twelvedata failed for {cfg['name']}: {e}")
        return None


def fetch_index(cfg: dict) -> dict | None:
    src = cfg.get("source")
    if src == "naver_index":
        def fetch_index(cfg: dict) -> dict | None:
    src = cfg.get("source")
    if src == "naver_index":
        return fetch_naver_index(cfg)
    if src == "naver_etf":
        return fetch_naver_etf(cfg)
    if src == "naver_fx":
        return fetch_naver_fx(cfg)
    if src == "fred":
        return fetch_fred(cfg)
    if src == "twelvedata":
        return fetch_twelvedata(cfg)
    return None

        return fetch_naver_index(cfg)
    if src == "naver_fx":
        return fetch_naver_fx(cfg)
    if src == "fred":
        return fetch_fred(cfg)
    if src == "twelvedata":
        return fetch_twelvedata(cfg)
    return None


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
    seen_titles = set()
    try:
        raw = fetch_text(url, timeout=12)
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

            norm_title = re.sub(r"\s+", "", title)
            if not norm_title or norm_title in seen_titles:
                continue
            seen_titles.add(norm_title)

            summary = strip_html(desc_raw)
            if not summary or summary.startswith(title[:20]):
                summary = f"{source} 보도 기준 주요 이슈입니다. 세부 내용과 수치는 원문 기사에서 확인하세요."
            elif len(summary) > 140:
                summary = summary[:137].rstrip() + "..."

            time_str = ""
            ts = 0.0
            if pub_raw:
                try:
                    dt = parsedate_to_datetime(pub_raw).astimezone(KST)
                    time_str = dt.strftime("%m/%d %H:%M KST")
                    ts = dt.timestamp()
                except Exception:
                    time_str = ""
                    ts = 0.0

            items.append({
                "_ts": ts,
                "tag": tag,
                "trust": classify_trust(tag, source),
                "time": time_str,
                "title": title,
                "summary": summary,
                "source": source,
                "url": link,
            })

        items.sort(key=lambda x: x["_ts"], reverse=True)
        selected = items[:limit]
        for it in selected:
            it.pop("_ts", None)
        return selected
    except Exception as e:
        print(f"[WARN] RSS fetch failed for {tag}: {e}")
        return []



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
    fx_dir = idx_map.get("USD/KRW", {}).get("direction", "flat")
    kospi_dir = idx_map.get("KOSPI", {}).get("direction", "flat")

    if rate_dir == "up" and fx_dir == "up":
        talk = '"금리와 환율이 동반 상승하는 구간입니다. 변동성이 커지기 쉬운 만큼 단기 수익 추구보다 단기채·원리금보장형 등 방어 자산과 현금성 비중을 점검해 보세요."'
    elif rate_dir == "up" and kospi_dir == "down":
        talk = '"금리 부담으로 증시가 숨 고르기에 들어간 모습입니다. 무리한 저가 매수보다 분할 접근 원칙을 유지하며 포트폴리오 만기 구조를 함께 확인해 보세요."'
    elif rate_dir == "up":
        talk = '"금리 상승 압력이 이어지는 구간입니다. 채권 가격 변동성에 유의하며 안전자산 비중과 목표 만기 구조를 재점검해 보세요."'
    elif rate_dir == "down" and kospi_dir == "up":
        talk = '"금리 하락과 증시 반등이 맞물리는 우호적 흐름입니다. 과열 추격보다 기존 목표 비중에 맞춰 정기 리밸런싱을 이어가기에 좋은 시점입니다."'
    elif rate_dir == "down" and kospi_dir == "down":
        talk = '"금리가 내리는데도 증시가 약세를 보이는 경계 구간입니다. 경기·실적 둔화 가능성을 염두에 두고 배당성장·우량채 중심으로 방어력을 높여 보세요."'
    elif fx_dir == "up":
        talk = '"원/달러 환율이 오르는 구간입니다. 해외자산 환노출 비중과 환율 변동이 연금 계좌 수익률에 미치는 영향을 함께 짚어보시는 것이 유리합니다."'
    else:
        talk = '"단기 지표 등락에 일희일비하기보다, 금리·환율 방향을 확인하며 연금 계좌의 장기 자산배분 기준을 지키는 것이 유리합니다."'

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
    now_dt = datetime.now(KST)
    now_kst = now_dt.strftime("%Y-%m-%d %H:%M")

    hm = now_dt.hour * 100 + now_dt.minute

    if 600 <= hm < 730:
        session_tag = "미장마감"
    elif 730 <= hm < 900:
        session_tag = "장전"
    elif 900 <= hm < 1100:
        session_tag = "장초반"
    elif 1100 <= hm < 1400:
        session_tag = "장중"
    elif 1400 <= hm < 1520:
        session_tag = "마감직전"
    elif 1520 <= hm < 1630:
        session_tag = "장마감"
    elif 1630 <= hm < 1900:
        session_tag = "시간외"
    elif 2100 <= hm <= 2359 or 0 <= hm < 600:
        session_tag = "야간"
    else:
        session_tag = "수시"
    updated_label = f"{now_dt.strftime('%m/%d %H:%M')} 기준 ({session_tag})"

    indices = []
    prev_idx_map = {x["name"]: x for x in prev.get("indices", [])}
    for cfg in MAIN_INDICES:
        item = fetch_index(cfg) or prev_idx_map.get(cfg["name"])
        if item:
            indices.append(item)
        time.sleep(0.5)

    extra_indices = []
    prev_ext_map = {x["name"]: x for x in prev.get("extra_indices", [])}
    for cfg in EXTRA_INDICES:
        item = fetch_index(cfg) or prev_ext_map.get(cfg["name"])
        if item:
            extra_indices.append(item)
        time.sleep(0.5)

    news = []
    for tag, q in RSS_QUERIES:
        news.extend(fetch_rss_news(tag, q, limit=4))
        time.sleep(0.7)

    if not news and prev.get("rumors_and_notes"):
        news = prev["rumors_and_notes"]

    brief_summary, talk_script = build_summary_and_talk(indices, news)

    payload = {
        "updated_at_kst": now_kst,
        "updated_label": updated_label,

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

