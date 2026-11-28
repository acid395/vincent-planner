/* Focus (pomodoro) timer. State lives in localStorage so it survives reloads and keeps counting. */
window.FocusTimer = function (root, opts = {}) {
  const PRESETS = { focus: 25, short: 5, long: 15 };
  const KEY = "focusTimer";
  const R = 52, C = 2 * Math.PI * R;
  let st;
  try { st = JSON.parse(localStorage.getItem(KEY)); } catch (e) { st = null; }
  if (!st) st = { mode: "focus", total: 25 * 60, remaining: 25 * 60, running: false, endAt: null, focused: { day: "", sec: 0 } };
  if (!st.focused) st.focused = { day: "", sec: 0 };

  root.classList.add("ft");
  root.innerHTML = `
    <div class="ft-head">
      <span class="ft-label">focus timer</span>
      <div class="ft-modes">
        <button data-mode="focus">focus</button><button data-mode="short">break</button><button data-mode="long">long break</button>
      </div>
    </div>
    <div class="ft-body">
      <svg class="ft-ring" viewBox="0 0 120 120">
        <defs>
          <linearGradient id="ftGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" style="stop-color: var(--accent)"/><stop offset="1" style="stop-color: var(--accent2)"/>
          </linearGradient>
          <filter id="ftGlow" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>
        </defs>
        <circle class="ft-track" cx="60" cy="60" r="${R}"/>
        <circle class="ft-prog" cx="60" cy="60" r="${R}" stroke="url(#ftGrad)" filter="url(#ftGlow)" stroke-dasharray="${C}" stroke-dashoffset="0"/>
        <circle class="ft-dot" cx="60" cy="8" r="4.5"/>
      </svg>
      <button class="ft-time" title="tap to change the time"><span class="ft-digits"></span><span class="ft-hint">tap to change</span></button>
    </div>
    <div class="ft-set" hidden>
      <div class="ft-chips">${[15, 25, 45, 60, 90, 120, 180, 240, 360].map((m) => `<button data-min="${m}">${m >= 120 ? m / 60 + "h" : m}</button>`).join("")}</div>
      <div class="ft-slide"><button class="ft-minus">−</button><input type="range" min="1" max="360" step="1"><button class="ft-plus">+</button></div>
      <button class="ft-ok">set ✓</button>
    </div>
    <div class="ft-ctl"><button class="ft-start">start</button><button class="ft-reset">reset</button></div>`;

  const $ = (s) => root.querySelector(s);
  const MAX_MIN = 360;   // up to 6 hours
  const pad = (n) => String(Math.floor(n)).padStart(2, "0");
  const fmt = (s) => s >= 3600 ? `${Math.floor(s / 3600)}:${pad((s % 3600) / 60)}:${pad(s % 60)}` : `${Math.floor(s / 60)}:${pad(s % 60)}`;
  const today = () => new Date().toISOString().slice(0, 10);
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {} };
  let lastText = "";

  function drawDigits(text) {
    const box = $(".ft-digits");
    if (text.length !== lastText.length) { box.innerHTML = [...text].map((ch) => `<span class="${ch === ":" ? "colon" : "d"}">${ch}</span>`).join(""); lastText = text; return; }
    [...text].forEach((ch, i) => {
      if (ch !== lastText[i]) { const el = box.children[i]; el.textContent = ch; el.classList.remove("flip"); void el.offsetWidth; el.classList.add("flip"); }
    });
    lastText = text;
  }
  function draw() {
    const shown = fmt(Math.ceil(st.remaining));
    drawDigits(shown); root.classList.toggle("long", shown.length > 5);
    const frac = st.total ? st.remaining / st.total : 0;
    $(".ft-prog").style.strokeDashoffset = C * (1 - frac);
    const a = -Math.PI / 2 + 2 * Math.PI * (1 - frac);
    const dot = $(".ft-dot"); dot.setAttribute("cx", (60 + R * Math.cos(a)).toFixed(2)); dot.setAttribute("cy", (60 + R * Math.sin(a)).toFixed(2));
    $(".ft-start").textContent = st.running ? "pause" : (st.remaining < st.total ? "resume" : "start");
    root.classList.toggle("running", st.running);
    root.classList.toggle("ending", st.running && st.remaining <= 60);
    root.querySelectorAll(".ft-modes button").forEach((b) => b.classList.toggle("active", b.dataset.mode === st.mode));
    if (opts.onTick) opts.onTick(st);
  }
  function setMinutes(minutes, mode = st.mode) {
    minutes = Math.min(MAX_MIN, Math.max(1, Math.round(minutes)));
    st.mode = mode; st.total = st.remaining = minutes * 60; st.running = false; st.endAt = null;
    root.classList.remove("done"); $("input[type=range]").value = minutes;
    root.querySelectorAll(".ft-chips button").forEach((b) => b.classList.toggle("active", +b.dataset.min === minutes));
    save(); draw();
  }
  function start() {
    if (st.remaining <= 0) st.remaining = st.total;
    st.running = true; st.endAt = Date.now() + st.remaining * 1000; root.classList.remove("done"); closeSet();
    if ("Notification" in window && Notification.permission === "default") Notification.requestPermission();
    save(); draw();
  }
  function pause() { st.running = false; st.endAt = null; save(); draw(); }
  function finish() {
    st.running = false; st.remaining = 0; st.endAt = null; root.classList.add("done"); save(); draw();
    chime();
    const msg = st.mode === "focus" ? "Focus block done — take a break ☁️" : "Break's over — back to it ⚡";
    try { if ("Notification" in window && Notification.permission === "granted") new Notification("Vincent Planner", { body: msg }); } catch (e) {}
    if (opts.onDone) opts.onDone(st.mode, msg);
  }
  let lastTick = Date.now();
  function tick() {
    const now = Date.now();
    if (st.running) {
      if (st.mode === "focus") {
        if (st.focused.day !== today()) st.focused = { day: today(), sec: 0 };
        st.focused.sec += (now - lastTick) / 1000;
      }
      st.remaining = Math.max(0, (st.endAt - now) / 1000);
      if (st.remaining === 0) finish(); else { draw(); if (Math.floor(now / 5000) !== Math.floor(lastTick / 5000)) save(); }
    }
    lastTick = now;
  }
  let audio;
  function chime() {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      [659, 784, 1047].forEach((f, i) => {
        const o = audio.createOscillator(), g = audio.createGain(); const t0 = audio.currentTime + i * .16;
        o.type = "sine"; o.frequency.value = f;
        g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(.2, t0 + .02); g.gain.exponentialRampToValueAtTime(.001, t0 + .5);
        o.connect(g).connect(audio.destination); o.start(t0); o.stop(t0 + .55);
      });
    } catch (e) {}
  }

  // --- set-time panel ---
  const setPanel = $(".ft-set"), range = $("input[type=range]");
  function openSet() { if (st.running) return; range.value = Math.round(st.total / 60); setPanel.hidden = false; root.classList.add("setting"); }
  function closeSet() { setPanel.hidden = true; root.classList.remove("setting"); }
  $(".ft-time").onclick = () => (setPanel.hidden ? openSet() : closeSet());
  range.oninput = () => setMinutes(+range.value);
  $(".ft-minus").onclick = () => setMinutes(st.total / 60 - 5);
  $(".ft-plus").onclick = () => setMinutes(st.total / 60 + 5);
  $(".ft-ok").onclick = closeSet;
  root.querySelectorAll(".ft-chips button").forEach((b) => (b.onclick = () => setMinutes(+b.dataset.min)));

  $(".ft-start").onclick = () => (st.running ? pause() : start());
  $(".ft-reset").onclick = () => setMinutes(st.total / 60);
  root.querySelectorAll(".ft-modes button").forEach((b) => (b.onclick = () => setMinutes(PRESETS[b.dataset.mode], b.dataset.mode)));

  if (st.running && st.endAt) { st.remaining = Math.max(0, (st.endAt - Date.now()) / 1000); if (st.remaining === 0) finish(); }
  draw();
  setInterval(tick, 200);
  return { start, pause, setMinutes, state: () => st, focusedToday: () => (st.focused.day === today() ? st.focused.sec : 0) };
};
