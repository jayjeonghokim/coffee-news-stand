(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const els = {
    dateLabel: $("date-label"), prev: $("prev-btn"), next: $("next-btn"),
    headline: $("headline"), notice: $("notice"),
    player: $("player"), play: $("play-btn"), playerTitle: $("player-title"), time: $("player-time"),
    progress: $("progress"), fill: $("progress-fill"),
    back: $("back-btn"), fwd: $("fwd-btn"), speed: $("speed-btn"), scriptBtn: $("script-btn"),
    script: $("script"), audio: $("audio"),
    filters: $("filters"), articles: $("articles"),
    market: $("market"), marketGrid: $("market-grid"), marketNote: $("market-note"), rangeTabs: $("range-tabs"),
    archiveBtn: $("archive-btn"), archive: $("archive"), archiveClose: $("archive-close"), archiveList: $("archive-list"),
  };

  const SPEEDS = [1, 1.25, 1.5, 0.9];
  const state = { index: [], edition: null, market: null, range: Number(localStorage.getItem("range") || 30), filter: "전체", speedIdx: Number(localStorage.getItem("speedIdx") || 0) % SPEEDS.length };

  // ---------- 공통 ----------
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtTime = (sec) => {
    if (!isFinite(sec)) return "0:00";
    sec = Math.max(0, Math.round(sec));
    return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
  };
  const timeAgo = (iso) => {
    const d = new Date(iso);
    return d.toLocaleString("ko-KR", { month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "Asia/Seoul" });
  };
  async function getJSON(path) {
    const res = await fetch(path, { cache: "no-cache" });
    if (!res.ok) throw new Error(`${path}: ${res.status}`);
    return res.json();
  }

  // ---------- 브라우저 음성 (MP3 가 없을 때, 기사별 듣기) ----------
  const speech = {
    supported: "speechSynthesis" in window,
    voice: null,
    pickVoice() {
      if (!this.supported) return;
      const voices = speechSynthesis.getVoices().filter((v) => v.lang && v.lang.toLowerCase().startsWith("ko"));
      this.voice = voices.find((v) => /yuna|sunhi|google/i.test(v.name)) || voices[0] || null;
    },
    utter(text, rate) {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = "ko-KR";
      if (this.voice) u.voice = this.voice;
      u.rate = rate;
      return u;
    },
  };
  if (speech.supported) {
    speech.pickVoice();
    speechSynthesis.addEventListener?.("voiceschanged", () => speech.pickVoice());
  }

  const splitSentences = (text) =>
    (text.match(/[^.!?。]+[.!?。]+["'”’)]?\s*|[^.!?。]+$/g) || [text]).map((s) => s.trim()).filter(Boolean);

  // ---------- 플레이어 ----------
  // mode: "audio" (MP3) | "speech" (브라우저 음성으로 원고 낭독)
  const player = {
    mode: "audio",
    sentences: [],
    pos: 0,
    speaking: false,

    load(edition) {
      this.stop();
      const script = edition.briefing_script || "";
      els.script.textContent = script;
      if (edition.audio) {
        this.mode = "audio";
        els.audio.src = edition.audio;
        els.playerTitle.textContent = "음성 브리핑";
        els.back.hidden = els.fwd.hidden = false;
      } else {
        this.mode = "speech";
        els.audio.removeAttribute("src");
        els.audio.load();
        this.sentences = splitSentences(script);
        this.pos = 0;
        els.playerTitle.textContent = speech.supported ? "기기 음성 브리핑" : "음성 브리핑 없음";
        els.play.disabled = !speech.supported || !script;
        els.back.textContent = "이전 문장";
        els.fwd.textContent = "다음 문장";
      }
      if (this.mode === "audio") {
        els.play.disabled = false;
        els.back.textContent = "-15초";
        els.fwd.textContent = "+30초";
      }
      this.applySpeed();
      this.render();
      this.setMediaSession(edition);
    },

    get playing() {
      return this.mode === "audio" ? !els.audio.paused : this.speaking;
    },

    toggle() { this.playing ? this.pause() : this.play(); },

    play() {
      stopArticleSpeech();
      if (this.mode === "audio") {
        els.audio.play().catch(() => {});
      } else {
        this.speaking = true;
        this.speakFrom(this.pos);
      }
      this.render();
    },

    pause() {
      if (this.mode === "audio") els.audio.pause();
      else { this.speaking = false; speechSynthesis.cancel(); }
      this.render();
    },

    stop() {
      els.audio.pause();
      if (speech.supported && this.mode === "speech") speechSynthesis.cancel();
      this.speaking = false;
    },

    speakFrom(i) {
      speechSynthesis.cancel();
      if (i >= this.sentences.length) { this.speaking = false; this.pos = 0; this.render(); return; }
      this.pos = i;
      const u = speech.utter(this.sentences[i], SPEEDS[state.speedIdx]);
      u.onend = () => { if (this.speaking && this.pos === i) this.speakFrom(i + 1); };
      u.onerror = () => {};
      speechSynthesis.speak(u);
      this.render();
    },

    skip(sec) {
      if (this.mode === "audio") {
        els.audio.currentTime = Math.min(Math.max(0, els.audio.currentTime + sec), els.audio.duration || 0);
      } else {
        const next = Math.min(Math.max(0, this.pos + (sec > 0 ? 1 : -1)), this.sentences.length - 1);
        this.pos = next;
        if (this.speaking) this.speakFrom(next); else this.render();
      }
    },

    seek(ratio) {
      if (this.mode === "audio" && els.audio.duration) els.audio.currentTime = ratio * els.audio.duration;
      else if (this.mode === "speech") {
        this.pos = Math.min(this.sentences.length - 1, Math.floor(ratio * this.sentences.length));
        if (this.speaking) this.speakFrom(this.pos); else this.render();
      }
    },

    applySpeed() {
      const s = SPEEDS[state.speedIdx];
      els.speed.textContent = `${Number.isInteger(s) ? s.toFixed(1) : s}×`;
      els.audio.playbackRate = s;
    },

    cycleSpeed() {
      state.speedIdx = (state.speedIdx + 1) % SPEEDS.length;
      localStorage.setItem("speedIdx", state.speedIdx);
      this.applySpeed();
      if (this.mode === "speech" && this.speaking) this.speakFrom(this.pos);
    },

    render() {
      els.player.classList.toggle("is-playing", this.playing);
      els.play.setAttribute("aria-label", this.playing ? "일시정지" : "브리핑 듣기");
      let ratio = 0;
      if (this.mode === "audio") {
        const { currentTime: t, duration: d } = els.audio;
        ratio = d ? t / d : 0;
        els.time.textContent = d ? `${fmtTime(t)} / ${fmtTime(d)}` : "";
      } else {
        const n = this.sentences.length;
        ratio = n ? this.pos / n : 0;
        els.time.textContent = n ? `${this.pos + 1} / ${n} 문장` : "";
      }
      els.fill.style.width = `${(ratio * 100).toFixed(1)}%`;
      els.progress.setAttribute("aria-valuenow", Math.round(ratio * 100));
    },

    setMediaSession(edition) {
      if (!("mediaSession" in navigator)) return;
      navigator.mediaSession.metadata = new MediaMetadata({
        title: `${edition.date_label} 커피 뉴스 브리핑`,
        artist: "커피 뉴스 스탠드",
        artwork: [{ src: "icon-512.png", sizes: "512x512", type: "image/png" }],
      });
      const ms = navigator.mediaSession;
      ms.setActionHandler("play", () => this.play());
      ms.setActionHandler("pause", () => this.pause());
      ms.setActionHandler("seekbackward", () => this.skip(-15));
      ms.setActionHandler("seekforward", () => this.skip(30));
    },
  };

  ["play", "pause", "timeupdate", "loadedmetadata", "ended"].forEach((ev) =>
    els.audio.addEventListener(ev, () => player.render())
  );
  els.play.addEventListener("click", () => player.toggle());
  els.back.addEventListener("click", () => player.skip(-15));
  els.fwd.addEventListener("click", () => player.skip(30));
  els.speed.addEventListener("click", () => player.cycleSpeed());
  els.scriptBtn.addEventListener("click", () => {
    const open = els.script.hidden;
    els.script.hidden = !open;
    els.scriptBtn.setAttribute("aria-expanded", String(open));
    els.scriptBtn.textContent = open ? "원고 닫기" : "원고 보기";
  });
  const seekFromEvent = (e) => {
    const r = els.progress.getBoundingClientRect();
    player.seek(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)));
  };
  els.progress.addEventListener("pointerdown", seekFromEvent);
  els.progress.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") player.skip(-15);
    if (e.key === "ArrowRight") player.skip(30);
  });

  // ---------- 기사별 듣기 ----------
  let speakingBtn = null;
  function stopArticleSpeech() {
    if (speakingBtn) {
      speechSynthesis.cancel();
      speakingBtn.classList.remove("is-speaking");
      speakingBtn.querySelector("span").textContent = "듣기";
      speakingBtn = null;
    }
  }
  function speakArticle(btn, article) {
    if (speakingBtn === btn) { stopArticleSpeech(); return; }
    player.pause();
    stopArticleSpeech();
    const u = speech.utter(`${article.title_ko}. ${article.body_ko || article.summary_ko}`, SPEEDS[state.speedIdx]);
    u.onend = () => { if (speakingBtn === btn) stopArticleSpeech(); };
    speakingBtn = btn;
    btn.classList.add("is-speaking");
    btn.querySelector("span").textContent = "멈춤";
    speechSynthesis.speak(u);
  }


  // ---------- 시세 ----------
  const fmtNum = (v, d) => Number(v).toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
  const dir = (v) => (v > 0 ? "up" : v < 0 ? "down" : "flat");
  const arrow = (v) => (v > 0 ? "▲" : v < 0 ? "▼" : "–");
  const pct = (v) => `${v > 0 ? "+" : ""}${v.toFixed(2)}%`;
  const dayMs = 86400000;

  // last 날짜로부터 days 일 전(또는 그 직전 거래일)의 값
  function valueAgo(series, days) {
    const target = new Date(series[series.length - 1][0]).getTime() - days * dayMs;
    for (let i = series.length - 1; i >= 0; i--) {
      if (new Date(series[i][0]).getTime() <= target) return series[i][1];
    }
    return null;
  }
  const sliceRange = (series, days) => {
    const from = new Date(series[series.length - 1][0]).getTime() - days * dayMs;
    const out = series.filter(([d]) => new Date(d).getTime() >= from);
    return out.length > 1 ? out : series.slice(-2);
  };

  function chartSVG(points, cls) {
    const W = 320, H = 96, P = 4;
    const vals = points.map((p) => p[1]);
    const min = Math.min(...vals), max = Math.max(...vals), span = max - min || 1;
    const x = (i) => P + (i / (points.length - 1)) * (W - P * 2);
    const y = (v) => P + (1 - (v - min) / span) * (H - P * 2);
    const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join("");
    const area = `${line}L${x(points.length - 1).toFixed(1)},${H}L${x(0).toFixed(1)},${H}Z`;
    const base = y(points[0][1]).toFixed(1);
    return `<svg class="chart ${cls}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
      <line class="base" x1="0" x2="${W}" y1="${base}" y2="${base}"/>
      <path class="area" d="${area}"/><path class="line" d="${line}"/>
      <line class="cursor" x1="0" x2="0" y1="0" y2="${H}"/><circle class="dot" r="3.5"/></svg>`;
  }

  function renderMarket() {
    const m = state.market;
    if (!m?.items?.length) { els.market.hidden = true; return; }
    els.market.hidden = false;
    els.rangeTabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.range) === state.range)));
    els.marketGrid.innerHTML = m.items.map((it, k) => {
      const s = it.series, last = s[s.length - 1][1], prev = s[s.length - 2][1];
      const chg = last - prev, chgPct = (last / prev - 1) * 100;
      const pts = sliceRange(s, state.range);
      const rangePct = (last / pts[0][1] - 1) * 100;
      const vals = pts.map((p) => p[1]);
      const periods = [["1주", 7], ["1개월", 30], ["3개월", 90], ["1년", 365]].map(([label, d]) => {
        const v = valueAgo(s, d);
        if (v == null) return "";
        const p = (last / v - 1) * 100;
        return `<li><span>${label}</span><b class="${dir(p)}">${pct(p)}</b></li>`;
      }).join("");
      return `<article class="quote" data-k="${k}">
        <div class="q-top">
          <div><h3>${esc(it.name)}</h3><span class="q-unit">${esc(it.unit)} · ${esc(s[s.length - 1][0].slice(5).replace("-", "/"))} 기준</span></div>
          <div class="q-price">
            <strong>${fmtNum(last, it.decimals)}</strong>
            <span class="${dir(chg)}">${arrow(chg)} ${fmtNum(Math.abs(chg), it.decimals)} (${pct(chgPct)})</span>
          </div>
        </div>
        <div class="q-chart">
          <div class="q-tip" hidden></div>
          ${chartSVG(pts, dir(rangePct))}
          <div class="q-range"><span>저 ${fmtNum(Math.min(...vals), it.decimals)}</span><span class="${dir(rangePct)}">기간 ${pct(rangePct)}</span><span>고 ${fmtNum(Math.max(...vals), it.decimals)}</span></div>
        </div>
        <ul class="q-periods">${periods}</ul>
      </article>`;
    }).join("");
    els.marketNote.textContent = "전일 대비 · 한국식 표기(상승 빨강, 하락 파랑). 아라비카 원화 환산 = 선물가 × 환율 ÷ 0.4536kg";
    els.marketGrid.querySelectorAll(".q-chart").forEach((box) => bindChartHover(box, m.items[Number(box.closest(".quote").dataset.k)]));
  }

  function bindChartHover(box, it) {
    const svg = box.querySelector("svg"), tip = box.querySelector(".q-tip");
    const cursor = svg.querySelector(".cursor"), dot = svg.querySelector(".dot");
    const pts = sliceRange(it.series, state.range);
    const vals = pts.map((p) => p[1]);
    const min = Math.min(...vals), span = Math.max(...vals) - min || 1;
    const move = (clientX) => {
      const r = svg.getBoundingClientRect();
      const f = Math.min(1, Math.max(0, (clientX - r.left) / r.width));
      const i = Math.round(f * (pts.length - 1));
      const X = 4 + (i / (pts.length - 1)) * 312, Y = 4 + (1 - (pts[i][1] - min) / span) * 88;
      cursor.setAttribute("x1", X); cursor.setAttribute("x2", X);
      dot.setAttribute("cx", X); dot.setAttribute("cy", Y); svg.classList.add("hover");
      tip.hidden = false;
      tip.textContent = `${pts[i][0].replace(/-/g, ".")}  ${fmtNum(pts[i][1], it.decimals)}`;
      tip.style.left = `${Math.min(r.width - tip.offsetWidth, Math.max(0, (X / 320) * r.width - tip.offsetWidth / 2))}px`;
    };
    const hide = () => { svg.classList.remove("hover"); tip.hidden = true; };
    box.addEventListener("pointermove", (e) => move(e.clientX));
    box.addEventListener("pointerdown", (e) => move(e.clientX));
    box.addEventListener("pointerleave", hide);
    box.addEventListener("pointerup", (e) => { if (e.pointerType !== "mouse") setTimeout(hide, 1500); });
  }

  els.rangeTabs.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-range]");
    if (!b) return;
    state.range = Number(b.dataset.range);
    localStorage.setItem("range", state.range);
    renderMarket();
  });

  // ---------- 화면 그리기 ----------
  function renderFilters() {
    const arts = state.edition?.articles || [];
    const counts = arts.reduce((m, a) => ((m[a.category] = (m[a.category] || 0) + 1), m), {});
    const cats = ["전체", ...Object.keys(counts).sort((a, b) => counts[b] - counts[a])];
    if (!counts[state.filter]) state.filter = "전체";
    els.filters.hidden = arts.length < 2;
    els.filters.innerHTML = cats.map((c) =>
      `<button class="filter" data-cat="${esc(c)}" aria-pressed="${c === state.filter}">${esc(c)}<span class="count">${c === "전체" ? arts.length : counts[c]}</span></button>`
    ).join("");
  }

  function renderArticles() {
    stopArticleSpeech();
    const arts = (state.edition?.articles || []).filter((a) => state.filter === "전체" || a.category === state.filter);
    if (!arts.length) {
      els.articles.innerHTML = `<p class="empty">이 날짜에는 기사가 없습니다.</p>`;
      return;
    }
    const translated = state.edition.translated;
    els.articles.innerHTML = arts.map((a, i) => `
      <article class="card">
        <div class="card-meta">
          <span class="tag">${esc(a.category)}</span>
          ${a.importance >= 4 ? '<span class="hot">주요</span>' : ""}
          <span>${esc(a.source)}</span>
          <span aria-hidden="true">·</span>
          <time datetime="${esc(a.published)}">${esc(timeAgo(a.published))}</time>
        </div>
        <h2>${esc(a.title_ko)}</h2>
        ${translated && a.title !== a.title_ko ? `<p class="orig" lang="en">${esc(a.title)}</p>` : ""}
        ${a.summary_ko ? `<p class="summary">${esc(a.summary_ko)}</p>` : ""}
        ${a.body_ko ? `<div class="body" id="body-${i}" hidden>${a.body_ko.split("\n").map((p) => `<p>${esc(p)}</p>`).join("")}</div>
          <button class="more-btn" data-i="${i}" aria-expanded="false" aria-controls="body-${i}">본문 보기 <span aria-hidden="true">▾</span></button>` : ""}
        ${a.key_points?.length ? `<ul class="points">${a.key_points.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
        <div class="card-actions">
          <a class="link-btn" href="${esc(a.url)}" target="_blank" rel="noopener">원문 보기 ↗</a>
          ${speech.supported ? `<button class="say-btn" data-i="${i}" aria-label="이 기사 듣기">🔊 <span>듣기</span></button>` : ""}
        </div>
      </article>`).join("");
    els.articles.querySelectorAll(".more-btn").forEach((btn) =>
      btn.addEventListener("click", () => {
        const card = btn.closest(".card");
        const open = btn.getAttribute("aria-expanded") !== "true";
        card.querySelector(".body").hidden = !open;
        const sum = card.querySelector(".summary");
        if (sum) sum.hidden = open;
        btn.setAttribute("aria-expanded", String(open));
        btn.innerHTML = open ? '본문 접기 <span aria-hidden="true">▴</span>' : '본문 보기 <span aria-hidden="true">▾</span>';
        if (!open) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
      })
    );
    els.articles.querySelectorAll(".say-btn").forEach((btn) =>
      btn.addEventListener("click", () => speakArticle(btn, arts[Number(btn.dataset.i)]))
    );
  }

  function renderArchive() {
    const cur = state.edition?.date;
    els.archiveList.innerHTML = state.index.map((e) => `
      <li><a href="?date=${esc(e.date)}" data-date="${esc(e.date)}" ${e.date === cur ? 'aria-current="page"' : ""}>
        <span class="a-date">${esc(e.date_label)}</span><span class="a-meta">기사 ${e.count}건${e.audio ? " · 🎧" : ""}</span>
        <span class="a-head">${esc(e.headline)}</span>
      </a></li>`).join("") || `<li class="empty">아직 뉴스가 없습니다.</li>`;
  }

  function renderNav() {
    const i = state.index.findIndex((e) => e.date === state.edition?.date);
    els.prev.disabled = i < 0 || i >= state.index.length - 1;
    els.next.disabled = i <= 0;
  }

  async function showDate(date, push = true) {
    try {
      state.edition = await getJSON(`data/${date}.json`);
    } catch {
      els.headline.textContent = "뉴스를 불러오지 못했습니다.";
      return;
    }
    const e = state.edition;
    if (push) history.pushState({ date }, "", `?date=${date}`);
    document.title = `${e.date_label} 커피 뉴스 스탠드`;
    els.dateLabel.textContent = e.date_label;
    els.headline.textContent = e.headline;
    const machine = e.model === "google-translate";
    els.notice.hidden = e.translated !== false && !machine;
    els.notice.textContent = machine
      ? "구글 자동 번역판입니다. 표현이 어색할 수 있으니 정확한 내용은 원문을 확인하세요."
      : "오늘은 번역에 실패해 영문 원문을 보여드립니다. 다음 실행 때 다시 번역합니다.";
    player.load(e);
    renderFilters();
    renderArticles();
    renderArchive();
    renderNav();
  }

  // ---------- 이벤트 ----------
  els.filters.addEventListener("click", (ev) => {
    const btn = ev.target.closest(".filter");
    if (!btn) return;
    state.filter = btn.dataset.cat;
    renderFilters();
    renderArticles();
  });
  const step = (dir) => {
    const i = state.index.findIndex((e) => e.date === state.edition?.date);
    const target = state.index[i + dir];
    if (target) showDate(target.date);
  };
  els.prev.addEventListener("click", () => step(1));
  els.next.addEventListener("click", () => step(-1));

  const openArchive = (open) => {
    els.archive.hidden = !open;
    els.archiveBtn.setAttribute("aria-expanded", String(open));
    if (open) els.archiveClose.focus();
  };
  els.archiveBtn.addEventListener("click", () => openArchive(true));
  els.archiveClose.addEventListener("click", () => openArchive(false));
  els.archive.addEventListener("click", (ev) => {
    if (ev.target === els.archive) return openArchive(false);
    const link = ev.target.closest("a[data-date]");
    if (link) { ev.preventDefault(); openArchive(false); showDate(link.dataset.date); }
  });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !els.archive.hidden) openArchive(false); });
  window.addEventListener("popstate", () => {
    const d = new URLSearchParams(location.search).get("date") || state.index[0]?.date;
    if (d) showDate(d, false);
  });

  // ---------- 시작 ----------
  getJSON("data/market.json").then((m) => { state.market = m; renderMarket(); }).catch(() => {});
  (async () => {
    try {
      state.index = await getJSON("data/index.json");
    } catch {
      state.index = [];
    }
    if (!state.index.length) {
      els.dateLabel.textContent = "준비 중";
      els.headline.textContent = "아직 수집된 뉴스가 없습니다. 첫 실행 후 이곳에 오늘의 커피 뉴스가 나타납니다.";
      els.play.disabled = true;
      els.prev.disabled = els.next.disabled = true;
      els.filters.hidden = true;
      return;
    }
    const want = new URLSearchParams(location.search).get("date");
    const date = state.index.some((e) => e.date === want) ? want : state.index[0].date;
    showDate(date, false);
  })();
})();
