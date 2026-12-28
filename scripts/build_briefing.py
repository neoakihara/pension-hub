<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>마켓 브리핑</title>
  <style>
    :root {
      --bg: #f5f7f9;
      --surface: #ffffff;
      --line: #e5e8eb;
      --text: #191f28;
      --muted: #6b7684;
      --up: #e03131;
      --down: #1971c2;
      --flat: #4e5968;
      --chip-bg: #f2f4f6;
      --accent: #008485;
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Pretendard", "Noto Sans KR", sans-serif;
      background: var(--bg);
      color: var(--text);
      -webkit-font-smoothing: antialiased;
    }

    .app {
      max-width: 480px;
      margin: 0 auto;
      min-height: 100vh;
      background: var(--bg);
    }

    .header {
      position: sticky;
      top: 0;
      z-index: 10;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 14px 16px;
      background: var(--surface);
      border-bottom: 1px solid var(--line);
    }

    .header-title {
      font-size: 17px;
      font-weight: 700;
      letter-spacing: -0.02em;
      white-space: nowrap;
    }

    .session-badge {
      font-size: 11px;
      font-weight: 600;
      color: var(--accent);
      background: #e6f4f4;
      padding: 5px 10px;
      border-radius: 999px;
      white-space: nowrap;
    }

    .container {
      padding: 14px 14px 28px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .summary-card {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 14px 16px;
    }

    .summary-title {
      font-size: 13px;
      font-weight: 700;
      color: var(--text);
      margin-bottom: 8px;
    }

    .summary-list {
      margin: 0;
      padding-left: 16px;
      display: flex;
      flex-direction: column;
      gap: 6px;
      font-size: 13.5px;
      line-height: 1.48;
      color: #333d4b;
    }

    .news-item-meta {
      color: var(--muted);
      font-size: 12px;
      margin-right: 4px;
    }

    .talk-text {
      font-size: 13.5px;
      line-height: 1.55;
      color: #191f28;
    }

    .section {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .section-label {
      font-size: 12px;
      font-weight: 700;
      color: var(--muted);
      padding-left: 2px;
    }

    .badge-wrap {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }

    .etf-badge {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 9px 13px;
      font-size: 13px;
      line-height: 1;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02);
    }

    .etf-name { font-weight: 700; color: var(--text); }
    .etf-val { font-weight: 600; color: #333d4b; font-variant-numeric: tabular-nums; }
    .etf-chg { font-weight: 700; font-size: 12px; font-variant-numeric: tabular-nums; }

    .sub-badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      background: var(--chip-bg);
      border: 1px solid transparent;
      border-radius: 999px;
      padding: 6px 10px;
      font-size: 12px;
      line-height: 1;
    }

    .sub-name { font-weight: 600; color: var(--muted); }
    .sub-val { font-weight: 700; font-variant-numeric: tabular-nums; }

    .up { color: var(--up); }
    .down { color: var(--down); }
    .flat { color: var(--flat); }

    .empty { font-size: 12px; color: var(--muted); padding: 4px 2px; }
  </style>
</head>
<body>
  <div class="app">
    <header class="header">
      <div class="header-title">마켓 브리핑</div>
      <div class="session-badge" id="updatedLabel">불러오는 중...</div>
    </header>

    <main class="container">
      <section class="summary-card">
        <div class="summary-title">오늘의 시장 요약</div>
        <ul class="summary-list" id="summaryList">
          <li>최신 시장 데이터를 불러오고 있습니다.</li>
        </ul>
      </section>

      <section class="section">
        <div class="section-label">국내 대표 ETF</div>
        <div class="badge-wrap" id="krBadges"></div>
      </section>

      <section class="section">
        <div class="section-label">미국 핵심 ETF</div>
        <div class="badge-wrap" id="usBadges"></div>
      </section>

      <section class="section">
        <div class="section-label">보조지표 (참고)</div>
        <div class="badge-wrap" id="extraBadges"></div>
      </section>

      <section class="summary-card" id="newsCard">
        <div class="summary-title">주요 뉴스 · 보도자료</div>
        <ul class="summary-list" id="newsList">
          <li>최신 뉴스를 불러오는 중입니다.</li>
        </ul>
      </section>

      <section class="summary-card" id="talkCard">
        <div class="summary-title">한 줄 상담 화법</div>
        <div class="talk-text" id="talkScript">시장 데이터를 바탕으로 상담 멘트를 정리 중입니다.</div>
      </section>
    </main>
  </div>

  <script>
    const KR_NAMES = new Set(["KODEX 200", "KODEX 코스닥150"]);
    const US_NAMES = new Set(["SPY", "QQQ", "SCHD", "BND"]);

    function escapeHtml(str) {
      return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function arrow(dir) {
      if (dir === "up") return "▲ ";
      if (dir === "down") return "▼ ";
      return "";
    }

    function dirClass(dir) {
      if (dir === "up") return "up";
      if (dir === "down") return "down";
      return "flat";
    }

    function shortName(name) {
      return name === "KODEX 코스닥150" ? "코스닥150" : name;
    }

    function renderEtfBadge(item) {
      const cls = dirClass(item.direction);
      return `
        <div class="etf-badge">
          <span class="etf-name">${escapeHtml(shortName(item.name))}</span>
          <span class="etf-val">${escapeHtml(item.value ?? "-")}</span>
          <span class="etf-chg ${cls}">${arrow(item.direction)}${escapeHtml(item.change_pct ?? "0.00%")}</span>
        </div>
      `;
    }

    function renderExtraBadge(item) {
      const cls = dirClass(item.direction);
      const isVix = item.name === "VIX";
      const rightText = isVix
        ? (item.value ?? "-")
        : `${arrow(item.direction)}${item.change_pct ?? "0.00%"}`;
      return `
        <div class="sub-badge">
          <span class="sub-name">${escapeHtml(item.name)}</span>
          <span class="sub-val ${isVix ? "flat" : cls}">${escapeHtml(rightText)}</span>
        </div>
      `;
    }

    function parsePct(item) {
      if (!item || !item.change_pct) return 0;
      const n = parseFloat(String(item.change_pct).replace(/[^0-9.-]/g, ""));
      return Number.isNaN(n) ? 0 : n;
    }

    function getSessionTone(label = "") {
      const s = String(label);
      if (s.includes("장전") || s.includes("06:30") || s.includes("08:10") || s.includes("08:30")) return "opening";
      if (s.includes("장중") || s.includes("09:30") || s.includes("12:00") || s.includes("14:30") || s.includes("15:30")) return "intraday";
      return "closing";
    }

    function buildStructuredTalk(data, indices, extras) {
      const byName = (arr, name) => arr.find((x) => x.name === name);
      const spy = parsePct(byName(indices, "SPY"));
      const qqq = parsePct(byName(indices, "QQQ"));
      const schd = parsePct(byName(indices, "SCHD"));
      const bnd = parsePct(byName(indices, "BND"));
      const kr200 = parsePct(byName(indices, "KODEX 200"));
      const vixVal = parseFloat(byName(extras, "VIX")?.value ?? "0");

      const tone = getSessionTone(data.updated_label || data.session_tag || "");
      const usGrowthAvg = (spy + qqq) / 2;
      const defAvg = (schd + bnd) / 2;

      const prefixMap = {
        opening: "[개장 전 체크] ",
        intraday: "[장중 대응] ",
        closing: "[마감·점검] ",
      };
      const prefix = prefixMap[tone] || "";

      if (data.talk_script && String(data.talk_script).trim()) {
        const raw = String(data.talk_script).trim();
        return raw.startsWith("[") ? raw : `${prefix}${raw}`;
      }

      if (!Number.isNaN(vixVal) && vixVal >= 22) {
        return `${prefix}변동성(VIX)이 높아진 구간이니 공격형 비중 확대는 미루고, SCHD·BND 같은 완충 자산과 분할매수 원칙을 먼저 안내해 보세요.`;
      }
      if (usGrowthAvg >= 0.5 && usGrowthAvg > defAvg) {
        return `${prefix}미국 대표·성장 ETF(SPY·QQQ) 강세가 이어지는 만큼 목표 비중을 벗어나지 않는 선에서 적립식 유지 및 과열 구간 점검을 제안해 보세요.`;
      }
      if (kr200 >= 0.6 && kr200 > usGrowthAvg) {
        return `${prefix}국내 대표 ETF가 상대적으로 탄력을 보이는 흐름이니, 해외 편중 계좌라면 리밸런싱 기준선 도달 여부만 차분히 확인해 보세요.`;
      }
      if (defAvg > usGrowthAvg + 0.25) {
        return `${prefix}배당·채권형(SCHD·BND) 방어력이 돋보이는 구간이므로, DC·IRP 계좌의 현금흐름·금리 민감도 균형을 함께 짚어 보세요.`;
      }
      return `${prefix}핵심 ETF가 혼조세를 보이는 구간이므로 단기 등락에 따른 급매보다 납입 주기와 자산군 비중 점검에 집중해 보세요.`;
    }

    function extractSummaryLines(data) {
      const raw = data.summary;
      if (Array.isArray(raw?.lines)) return raw.lines.filter(Boolean);
      if (Array.isArray(data.summary_lines)) return data.summary_lines.filter(Boolean);
      if (typeof raw === "string" && raw.trim()) {
        return raw.split(/\n+/).map((s) => s.trim()).filter(Boolean);
      }
      return [];
    }

    function extractNewsItems(data) {
      const candidates = [
        data.news,
        data.articles,
        data.briefings,
        data.releases,
        data.press_releases,
        data.rss_items,
        data.summary?.news,
      ];
      for (const c of candidates) {
        if (Array.isArray(c) && c.length) return c;
      }
      return [];
    }

    function renderNewsList(items) {
      const el = document.getElementById("newsList");
      if (!el) return;
      if (!items.length) {
        el.innerHTML = "<li>표시할 보도자료가 없습니다.</li>";
        return;
      }
      el.innerHTML = items.slice(0, 6).map((item) => {
        if (typeof item === "string") {
          return `<li>${escapeHtml(item)}</li>`;
        }
        const title = escapeHtml(item.title || item.headline || "제목 없음");
        const source = item.source || item.press || "";
        const link = item.url || item.link || "";
        const meta = source ? `<span class="news-item-meta">[${escapeHtml(source)}]</span>` : "";
        if (link && /^https?:\/\//i.test(link)) {
          return `<li><a href="${escapeHtml(link)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;">${meta}${title}</a></li>`;
        }
        return `<li>${meta}${title}</li>`;
      }).join("");
    }

    async function loadBriefing() {
      try {
        const res = await fetch(`./data/briefing.json?t=${Date.now()}`, { cache: "no-store" });
        if (!res.ok) throw new Error("JSON load failed");
        const data = await res.json();

        document.getElementById("updatedLabel").textContent =
          data.updated_label || "최신 업데이트";

        const lines = extractSummaryLines(data);
        document.getElementById("summaryList").innerHTML = lines.length
          ? lines.map((line) => `<li>${escapeHtml(line)}</li>`).join("")
          : "<li>오늘의 요약 데이터가 준비 중입니다.</li>";

        const indices = data.indices || [];
        const extras = data.extra_indices || data.extras || [];

        const krItems = indices.filter((x) => KR_NAMES.has(x.name));
        const usItems = indices.filter((x) => US_NAMES.has(x.name));

        document.getElementById("krBadges").innerHTML = krItems.length
          ? krItems.map(renderEtfBadge).join("")
          : `<span class="empty">국내 ETF 데이터 없음</span>`;

        document.getElementById("usBadges").innerHTML = usItems.length
          ? usItems.map(renderEtfBadge).join("")
          : `<span class="empty">미국 ETF 데이터 없음</span>`;

        document.getElementById("extraBadges").innerHTML = extras.length
          ? extras.map(renderExtraBadge).join("")
          : `<span class="empty">보조지표 데이터 없음</span>`;

        renderNewsList(extractNewsItems(data));

        document.getElementById("talkScript").textContent =
          buildStructuredTalk(data, indices, extras);
      } catch (e) {
        document.getElementById("updatedLabel").textContent = "오프라인";
        document.getElementById("summaryList").innerHTML =
          "<li>데이터를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.</li>";
        document.getElementById("newsList").innerHTML =
          "<li>뉴스를 불러오지 못했습니다.</li>";
      }
    }

    loadBriefing();
  </script>
</body>
</html>

