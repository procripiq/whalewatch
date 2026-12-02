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
    <span class="it" style="margin-left:auto">data <b class="num age" id="sh-age">—</b>s</span>`;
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
    ae.className = "num age" +
      (age == null ? "" : age > 60 ? " bad" : age > 30 ? " warn" : "");
  }

  async function poll() {
    if (document.hidden) return;
    const jobs = [
      ["/api/state", j => { S.mid = j?.price?.mid; }],
      ["/api/whales", j => { S.nWallets = (j?.wallets || []).length; }],
    ];
    let done = 0, ok = 0;
    await Promise.all(jobs.map(([u, apply]) =>
      fetch(u, {signal: AbortSignal.timeout(8000)})
        .then(r => r.json())
        .then(j => { apply(j); ok++; })
        .catch(() => {})
        .finally(() => {
          done++;
          draw();
          if (done === jobs.length && ok === jobs.length)
            lastOkAt = Date.now();
        })));
  }
  poll();
  setInterval(poll, 10_000);
  document.addEventListener("visibilitychange",
    () => { if (!document.hidden) poll(); });
})();
