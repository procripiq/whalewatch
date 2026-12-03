// shell.js — whalewatch app shell: left sidebar + top status bar.
// Standalone build: single-page nav; top bar shows HYPE mid + data age.
(() => {
  const $ = s => document.querySelector(s);
  const root = document.documentElement;
  const THEME_KEY = "hl-dash-theme";
  function applyTheme(t) {
    root.dataset.theme = t;
    try { localStorage.setItem(THEME_KEY, t); } catch (_) {}
  }
  function currentTheme() {
    try { return localStorage.getItem(THEME_KEY) || "dark"; }
    catch (_) { return "dark"; }
  }
  if (!root.dataset.theme) applyTheme(currentTheme());

  const side = document.createElement("aside");
  side.className = "sh-side";
  side.innerHTML = `
    <div class="sh-brand"><span class="lbl">whale</span><span class="dim">watch</span></div>
    <nav class="sh-nav">
      <div class="sh-grp">Monitor</div>
      <a class="sh-link" data-nav="whales" href="/"><span class="ic">◉</span><span class="lbl">Whales</span></a>
      <a class="sh-link" data-nav="buybacks" href="/buybacks"><span class="ic">↻</span><span class="lbl">Buybacks</span></a>
      <a class="sh-link" data-nav="charts" href="/charts"><span class="ic">↗</span><span class="lbl">Charts</span></a>
      <div class="sh-grp">System</div>
      <a class="sh-link" data-nav="settings" href="/settings"><span class="ic">⚙</span><span class="lbl">Settings</span></a>
      <a class="sh-link" data-nav="chat" href="/chat"><span class="ic">✎</span><span class="lbl">Chat</span></a>
      <a class="sh-link" data-nav="help" href="/help"><span class="ic">?</span><span class="lbl">Help</span></a>
    </nav>
    <div class="sh-foot">
      <button id="sh-collapse" title="collapse sidebar">⇤</button>
      <button id="sh-theme" title="toggle theme">☾</button>
    </div>`;

  const col = document.createElement("div");
  col.className = "sh-col";
  const top = document.createElement("div");
  top.className = "sh-top";
  top.innerHTML = `
    <span class="it"><span class="dot" id="sh-hype-dot"></span>
      HYPE <b class="num" id="sh-hype">—</b></span>
    <span class="it" id="sh-count" title="wallets tracked">wallets <b class="num">—</b></span>
    <span class="it" style="margin-left:auto;cursor:pointer" id="sh-bell" title="event alerts: sound + desktop notification">♪</span>
    <span class="it">data <b class="num age" id="sh-age">—</b>s</span>`;
  const main = document.createElement("main");
  main.className = "shell-main";
  col.append(top, main);

  [...document.body.childNodes].forEach(n => {
    if (n !== side && n !== col) main.appendChild(n);
  });
  const me = (document.currentScript.dataset.page || "whales");
  side.querySelectorAll(".sh-link").forEach(a => {
    if (a.dataset.nav === me) a.classList.add("on");
  });
  document.body.append(side, col);
  document.body.classList.add("sh-page");

  try {
    if (localStorage.getItem("hl-dash-side") === "1")
      document.body.classList.add("sh-collapsed");
  } catch (_) {}
  const collapseBtn = $("#sh-collapse");
  collapseBtn.onclick = () => {
    const c = document.body.classList.toggle("sh-collapsed");
    try { localStorage.setItem("hl-dash-side", c ? "1" : "0"); }
    catch (_) {}
    collapseBtn.textContent = c ? "⇥" : "⇤";
  };
  if (document.body.classList.contains("sh-collapsed"))
    collapseBtn.textContent = "⇥";
  $("#sh-theme").onclick = () =>
    applyTheme(currentTheme() === "dark" ? "light" : "dark");

  const S = {};
  let lastOkAt = 0;
  const setDot = (id, cls) => $("#" + id).className = "dot " + cls;
  const setTxt = (id, t) => { $("#" + id).textContent = t; };

  function draw() {
    setTxt("sh-hype", S.mid != null ? (+S.mid).toPrecision(5) : "—");
    setDot("sh-hype-dot", S.mid != null ? "ok" : "bad");
    setTxt("sh-count", S.nWallets != null ? S.nWallets : "—");
    const age = lastOkAt ? Math.round((Date.now() - lastOkAt) / 1000) : null;
    const ae = $("#sh-age");
    ae.textContent = age == null ? "—" : age;
    const warnAt = (S.pollSecs || 60) * 1.5, badAt = (S.pollSecs || 60) * 3;
    ae.className = "num age" +
      (age == null ? "" : age > badAt ? " bad" : age > warnAt ? " warn" : "");
  }

  async function poll() {
    if (document.hidden) return;
    const jobs = [
      ["/api/state", j => { if(j && j.error) throw 0; S.mid = j && j.price ? j.price.mid : null; }],
      ["/api/whales", j => {
        if(j && j.ts_ms) S.dataTs = j.ts_ms;   // when the backend last polled
        if(j && j.poll_secs) S.pollSecs = j.poll_secs;
        S.nWallets = (j && j.wallets || []).length;
        if(window._wwNotify) window._wwNotify(j);
      }],
    ];
    let done = 0, ok = 0;
    await Promise.all(jobs.map(([u, apply]) =>
      fetch(u)
        .then(r => r.json())
        .then(j => { apply(j); ok++; })
        .catch(() => {})
        .finally(() => {
          done++;
          draw();
          if (done === jobs.length && ok === jobs.length && S.dataTs)
            lastOkAt = S.dataTs;               // freshness of data, not of localhost
        })));
  }
  /* ---------- event alerts: sound + desktop notification ---------- */
  let bellOn = localStorage.getItem("ww-alerts") === "1";
  let lastEvT = +(localStorage.getItem("ww-alerts-seen") || 0);
  const bell = $("#sh-bell");
  function paintBell(){
    bell.textContent = bellOn ? "♪" : "♪";
    bell.style.opacity = bellOn ? "1" : ".45";
  }
  function beep(){
    try{
      const ac = beep._ac || (beep._ac = new (window.AudioContext||window.webkitAudioContext)());
      const o = ac.createOscillator(), g = ac.createGain();
      o.connect(g); g.connect(ac.destination);
      o.frequency.value = 880; g.gain.value = .06;
      o.start(); g.gain.exponentialRampToValueAtTime(.0001, ac.currentTime + .25);
      o.stop(ac.currentTime + .3);
    }catch(_){}
  }
  function notify(ev){
    const title = "whalewatch — " + ev.kind;
    if("Notification" in window && Notification.permission === "granted"){
      try{ new Notification(title, {body: ev.text}); }catch(_){}
    }
    beep();
  }
  function checkEvents(j){
    if(!bellOn || !j || !j.events) return;
    const fresh = j.events.filter(e => e.t > lastEvT && e.kind !== "err" && e.kind !== "ledger");
    if(!fresh.length) return;
    lastEvT = Math.max(...j.events.map(e => e.t));
    try{ localStorage.setItem("ww-alerts-seen", String(lastEvT)); }catch(_){}
    fresh.slice(-3).forEach(notify);
  }
  window._wwNotify = checkEvents;
  bell.onclick = async () => {
    bellOn = !bellOn;
    try{ localStorage.setItem("ww-alerts", bellOn ? "1" : "0"); }catch(_){}
    if(bellOn && "Notification" in window && Notification.permission === "default"){
      try{ await Notification.requestPermission(); }catch(_){}
    }
    if(bellOn){
      // don't blast the backlog — start from now
      lastEvT = Date.now();
      try{ localStorage.setItem("ww-alerts-seen", String(lastEvT)); }catch(_){}
    }
    paintBell();
  };
  paintBell();

  /* ---------- pywebview external-link bridge (win/mac windowed mode) ---------- */
  document.addEventListener("click", e => {
    if(!window.pywebview || !window.pywebview.api) return;
    const a = e.target.closest && e.target.closest('a[target="_blank"]');
    if(!a || !a.href) return;
    if(a.href.startsWith("http://127.0.0.1") || a.href.startsWith("http://localhost")) return;
    e.preventDefault();
    window.pywebview.api.open_url(a.href);
  }, true);

  /* ---------- keyboard navigation: 1-4 switch pages when not typing ---------- */
  document.addEventListener("keydown", e => {
    const typing = /input|textarea/i.test((document.activeElement||{}).tagName||"");
    if(typing || e.ctrlKey || e.metaKey || e.altKey) return;
    const pages = {"1": "/", "2": "/buybacks", "3": "/charts", "4": "/settings", "5": "/help", "6": "/chat"};
    if(pages[e.key] && location.pathname !== pages[e.key])
      location.href = pages[e.key];
  });

  poll();
  setInterval(poll, 10_000);
  document.addEventListener("visibilitychange",
    () => { if (!document.hidden) poll(); });
})();
