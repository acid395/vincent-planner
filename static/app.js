/* Vincent Planner front-end — plain JS, talks to server.py */
const $ = (s) => document.querySelector(s);

const THEMES = {
  snoopy:      { emoji: "🐶", tag: "happiness is a warm checkbox", cheers: ["Happiness is a finished day 🐶", "Snoopy dance time!", "Good grief, you did it all!"] },
  pikachu:     { emoji: "⚡", tag: "fully charged",                 cheers: ["Pikachu is proud of you ⚡", "It's super effective!", "Critical hit — all done!"] },
  pusheen:     { emoji: "🐱", tag: "lazy but productive",          cheers: ["Pusheen is purring 🐱", "nom nom, all done 🍪", "purrfect day ✨"] },
  chiikawa:    { emoji: "🐹", tag: "小さくてかわいいやつ",            cheers: ["やった〜！✨", "wa… you did it all 🥹", "Chiikawa is so happy 🌸"] },
  rilakkuma:   { emoji: "🐻", tag: "relax mode",                   cheers: ["relax, it's all done 🐻", "nap time earned 💤", "pancakes for you 🥞"] },
  cinnamoroll: { emoji: "☁️", tag: "head in the clouds",           cheers: ["Cinnamoroll did a flip for you ☁️", "so done, so dreamy 💙", "flying high 🌈"] },
};
const THEME_NAMES = Object.keys(THEMES);
const randomTheme = () => THEME_NAMES[Math.floor(Math.random() * THEME_NAMES.length)];

const todayStr = () => toISO(new Date());
const toISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fromISO = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const fmtLong = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
const fmtShort = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });

const state = {
  y: new Date().getFullYear(), m: new Date().getMonth(),
  selected: todayStr(), tasks: [], chars: {},
  theme: localStorage.getItem("theme") || "mix",   // what's chosen (may be "mix")
  active: "pikachu",                                // the character actually shown
};

/* ---------- api ---------- */
async function api(method, url, body) {
  const r = await fetch(url, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}
async function loadTasks() {
  state.tasks = await api("GET", "/api/tasks");
  try { tasksVersion = (await api("GET", "/api/tasks/version")).v; } catch (e) {}
  render();
}

/* ---------- theme ---------- */
function greeting() {
  const h = new Date().getHours();
  return h < 5 ? "still up, Vincent?" : h < 12 ? "good morning, Vincent" : h < 17 ? "good afternoon, Vincent" : h < 21 ? "good evening, Vincent" : "good night, Vincent";
}
function applyTheme(name) {
  state.theme = (name === "mix" || THEMES[name]) ? name : "mix";
  localStorage.setItem("theme", state.theme);
  state.active = state.theme === "mix" ? randomTheme() : state.theme;
  document.documentElement.dataset.theme = state.active;
  document.querySelectorAll("#themes button").forEach((b) => b.classList.toggle("active", b.dataset.theme === state.theme));
  $("#tagline").textContent = `${greeting()} · ${state.theme === "mix" ? "a bit of everyone" : THEMES[state.active].tag}`;
  $("#mascot").innerHTML = mascotHTML(state.active);
}
function mascotHTML(theme) {
  const img = state.chars[theme];
  return img ? `<img src="${img}" alt="${theme}">` : `<span>${THEMES[theme].emoji}</span>`;
}

/* ---------- rendering ---------- */
function render() { renderCalendar(); renderDay(); renderOverdue(); renderStats(); renderFocus(); }
function tasksOn(day) { return state.tasks.filter((t) => t.date === day); }

function renderCalendar() {
  const first = new Date(state.y, state.m, 1);
  $("#monthLabel").textContent = first.toLocaleDateString(undefined, { month: "long", year: "numeric" });
  const offset = (first.getDay() + 6) % 7; // Monday first
  const start = new Date(state.y, state.m, 1 - offset);
  const grid = $("#grid"); grid.innerHTML = "";
  const today = todayStr();
  for (let i = 0; i < 42; i++) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    const iso = toISO(d);
    const list = tasksOn(iso);
    const cell = document.createElement("button");
    cell.className = "cell"; cell.type = "button";
    if (d.getMonth() !== state.m) cell.classList.add("other");
    if (iso === today) cell.classList.add("today");
    if (iso === state.selected) cell.classList.add("selected");
    if (list.length && list.every((t) => t.done)) cell.classList.add("all-done");
    else if (iso < today && list.some((t) => !t.done)) cell.classList.add("overdue-day");
    const open = list.filter((t) => !t.done).length;
    cell.innerHTML = `<span class="num">${d.getDate()}</span><span class="mark"></span>${open ? `<span class="cnt">${open}</span>` : ""}` +
      list.slice(0, 3).map((t) => `<span class="chip ${t.done ? "done" : ""} ${t.source}" title="${escapeHTML(t.title)}">${escapeHTML(t.title)}</span>`).join("") +
      (list.length > 3 ? `<span class="more">+${list.length - 3} more</span>` : "");
    cell.onclick = () => { state.selected = iso; if (d.getMonth() !== state.m) { state.y = d.getFullYear(); state.m = d.getMonth(); } render(); $("#addInput").focus(); };
    grid.appendChild(cell);
  }
}

function renderDay() {
  const day = state.selected, today = todayStr();
  $("#dayLabel").textContent = day === today ? "Today" : fmtLong(day);
  $("#daySub").textContent = day === today ? fmtLong(day) : (day < today ? "in the past" : "coming up");
  const list = tasksOn(day).sort((a, b) => a.done - b.done || a.created.localeCompare(b.created));
  const done = list.filter((t) => t.done).length;
  $("#bar").style.width = list.length ? `${(done / list.length) * 100}%` : "0%";
  $("#dayCount").textContent = list.length ? (done === list.length ? "all done ✓" : `${done} / ${list.length} done`) : "";

  const ul = $("#tasks"); ul.innerHTML = "";
  if (!list.length) { ul.innerHTML = `<li class="empty">nothing here yet — add something below</li>`; return; }
  for (const t of list) {
    const li = document.createElement("li");
    li.className = `task ${t.done ? "done" : ""}`;
    const badge = t.source === "classroom"
      ? `<a class="badge" href="${t.link || "#"}" target="_blank" title="${escapeHTML(t.course || "")}">📚 ${escapeHTML(t.course || "Classroom")}</a>`
      : t.source === "screenshot" ? `<span class="badge" title="from screenshot">📸 ${escapeHTML(t.course || "Classroom")}</span>` : "";
    li.innerHTML = `
      <button class="check" title="${t.done ? "undo" : "done!"}">${t.done ? "✓" : ""}</button>
      <span class="title" title="double-click to rename">${escapeHTML(t.title)}</span>
      ${badge}
      <button class="del" title="delete">×</button>`;
    li.querySelector(".check").onclick = () => toggle(t);
    li.querySelector(".del").onclick = () => remove(t, li);
    const title = li.querySelector(".title");
    title.ondblclick = () => { title.contentEditable = "true"; title.focus(); document.execCommand("selectAll", false, null); };
    title.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); title.blur(); } if (e.key === "Escape") { title.textContent = t.title; title.blur(); } };
    title.onblur = async () => {
      title.contentEditable = "false";
      const v = title.textContent.trim();
      if (v && v !== t.title) { t.title = v; try { await api("PATCH", `/api/tasks/${t.id}`, { title: v }); } catch (e) { toast(e.message); } render(); }
      else title.textContent = t.title;
    };
    ul.appendChild(li);
  }
}

function renderOverdue() {
  const today = todayStr();
  const list = state.tasks.filter((t) => !t.done && t.date < today).sort((a, b) => a.date.localeCompare(b.date));
  $("#overdue").hidden = !list.length;
  const ul = $("#overdueList"); ul.innerHTML = "";
  for (const t of list) {
    const li = document.createElement("li");
    li.innerHTML = `<span>${escapeHTML(t.title)}</span><span class="when">${fmtShort(t.date)}</span>
      <button title="move to today">→ today</button><button title="done">✓</button>`;
    const [move, done] = li.querySelectorAll("button");
    move.onclick = () => moveToday(t);
    done.onclick = () => toggle(t);
    ul.appendChild(li);
  }
}

function renderStats() {
  const doneDates = new Set(state.tasks.filter((t) => t.done && t.completed).map((t) => t.completed.slice(0, 10)));
  let streak = 0; const d = new Date();
  if (!doneDates.has(toISO(d))) d.setDate(d.getDate() - 1);
  while (doneDates.has(toISO(d))) { streak++; d.setDate(d.getDate() - 1); }
  const total = state.tasks.filter((t) => t.done).length;
  const todayDone = state.tasks.filter((t) => t.done && t.completed && t.completed.startsWith(todayStr())).length;
  $("#stats").textContent = `🔥 ${streak}-day streak  ·  ${todayDone} done today  ·  ${total} done all-time`;
}

/* ---------- actions ---------- */
async function addTask(title) {
  const t = await api("POST", "/api/tasks", { title, date: state.selected });
  state.tasks.push(t); render();
}
async function toggle(t) {
  t.done = !t.done; t.completed = t.done ? new Date().toISOString() : null;
  render();
  try { await api("PATCH", `/api/tasks/${t.id}`, { done: t.done }); } catch (e) { toast(e.message); }
  if (t.done) {
    const sameDay = tasksOn(t.date);
    if (sameDay.length && sameDay.every((x) => x.done)) celebrate(t.date);
    else chime(false);
  }
}
async function moveToday(t) {
  t.date = todayStr(); render();
  await api("PATCH", `/api/tasks/${t.id}`, { date: t.date });
  toast("moved to today");
}
async function remove(t, li) {
  li.classList.add("poof");
  setTimeout(async () => {
    state.tasks = state.tasks.filter((x) => x.id !== t.id); render();
    try { await api("DELETE", `/api/tasks/${t.id}`); } catch (e) { toast(e.message); }
  }, 250);
}

/* ---------- celebration: the whole day is finished ---------- */
function celebrate(day) {
  const who = state.theme === "mix" ? randomTheme() : state.active;   // mix: anyone might show up
  const th = THEMES[who];
  $("#celebrateMascot").innerHTML = mascotHTML(who);
  $("#celebrateText").textContent = th.cheers[Math.floor(Math.random() * th.cheers.length)];
  $("#celebrateSub").textContent = day === todayStr() ? "everything for today is done!" : `everything for ${fmtShort(day)} is done!`;
  const sp = $("#sparkles"); sp.innerHTML = "";
  const icons = ["✨", "⭐", "💖", "🌟", "💫"];
  for (let i = 0; i < 18; i++) {
    const s = document.createElement("span");
    s.textContent = icons[i % icons.length];
    s.style.left = `${8 + Math.random() * 84}%`; s.style.top = `${8 + Math.random() * 84}%`;
    s.style.animationDelay = `${Math.random() * 1.2}s`;
    sp.appendChild(s);
  }
  const el = $("#celebrate"); el.classList.remove("show"); void el.offsetWidth; el.classList.add("show");
  confetti(320); setTimeout(() => confetti(160), 900);
  chime(true);
}

const canvas = $("#confetti"), ctx = canvas.getContext("2d");
let particles = [], raf = null;
function sizeCanvas() { canvas.width = innerWidth * devicePixelRatio; canvas.height = innerHeight * devicePixelRatio; ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0); }
addEventListener("resize", sizeCanvas); sizeCanvas();
function confetti(n) {
  const css = getComputedStyle(document.documentElement);
  const colors = [css.getPropertyValue("--accent"), css.getPropertyValue("--accent2"), "#ffd166", "#ff8fab", "#9ccfff", "#b5ead7"];
  const shapes = ["rect", "circle", "heart", "star"];
  for (let i = 0; i < n; i++) {
    const fromLeft = i % 2 === 0;
    particles.push({
      x: fromLeft ? -10 : innerWidth + 10, y: innerHeight * (0.5 + Math.random() * 0.4),
      vx: (fromLeft ? 1 : -1) * (8 + Math.random() * 14), vy: -(14 + Math.random() * 14),
      r: 6 + Math.random() * 8, rot: Math.random() * 6.28, vr: (Math.random() - .5) * .3,
      c: colors[Math.floor(Math.random() * colors.length)].trim(), s: shapes[Math.floor(Math.random() * shapes.length)], life: 1,
    });
  }
  if (!raf) raf = requestAnimationFrame(tick);
}
function tick() {
  ctx.clearRect(0, 0, innerWidth, innerHeight);
  particles = particles.filter((p) => p.life > 0 && p.y < innerHeight + 40);
  for (const p of particles) {
    p.vy += .4; p.vx *= .985; p.x += p.vx; p.y += p.vy; p.rot += p.vr; p.life -= .005;
    ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rot); ctx.globalAlpha = Math.max(p.life, 0); ctx.fillStyle = p.c;
    if (p.s === "rect") ctx.fillRect(-p.r / 2, -p.r / 2, p.r, p.r * .6);
    else if (p.s === "circle") { ctx.beginPath(); ctx.arc(0, 0, p.r / 2, 0, 6.28); ctx.fill(); }
    else { ctx.font = `${p.r * 1.6}px serif`; ctx.textAlign = "center"; ctx.fillText(p.s === "heart" ? "♥" : "★", 0, p.r / 2); }
    ctx.restore();
  }
  raf = particles.length ? requestAnimationFrame(tick) : null;
  if (!raf) ctx.clearRect(0, 0, innerWidth, innerHeight);
}

let audio = null;
function chime(big) {
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)();
    const notes = big ? [523, 659, 784, 1047, 1319, 1568] : [880, 1175];
    notes.forEach((f, i) => {
      const o = audio.createOscillator(), g = audio.createGain();
      o.type = "sine"; o.frequency.value = f;
      const t0 = audio.currentTime + i * .11;
      g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(big ? .18 : .1, t0 + .02); g.gain.exponentialRampToValueAtTime(.001, t0 + .35);
      o.connect(g).connect(audio.destination); o.start(t0); o.stop(t0 + .4);
    });
  } catch (e) { /* audio blocked, fine */ }
}

/* ---------- spotify ---------- */
const sp = { data: null, at: 0 };
const fmtTime = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
function renderSpotify() {
  const d = sp.data, card = $("#spotify");
  if (!d || d.state === "closed" || d.state === "error" || !d.title) {
    card.className = "card spotify closed";
    $("#spLabel").textContent = "Spotify";
    $("#spTitle").textContent = d && d.state === "error" ? "can't reach Spotify" : "Spotify isn't open";
    $("#spTitle").removeAttribute("href");
    $("#spArtist").textContent = d && d.state === "error" ? "allow Vincent Planner to control Spotify in System Settings → Privacy → Automation" : "open it and whatever you play shows up here";
    $("#spArt").src = "/static/icon.png"; card.classList.remove("has-art");
    return;
  }
  const playing = d.state === "playing";
  card.className = `card spotify ${playing ? "playing" : "paused"} ${d.art ? "has-art" : ""}`;
  $("#spLabel").textContent = playing ? "now playing" : "paused";
  $("#spTitle").textContent = d.title; if (d.url) $("#spTitle").href = d.url;
  $("#spArtist").textContent = d.album && d.album !== d.title ? `${d.artist} · ${d.album}` : d.artist;
  if ($("#spArt").dataset.src !== d.art) { $("#spArt").src = d.art || "/static/icon.png"; $("#spArt").dataset.src = d.art; $("#spBg").style.backgroundImage = d.art ? `url("${d.art}")` : ""; }
  $("#spPlay").textContent = playing ? "⏸" : "▶";
  $("#spDur").textContent = fmtTime(d.duration);
  tickSpotify();
  renderQueue(d.queue || []);
}
const escHtml = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
let lastQueue = "";
function renderQueue(items) {
  const key = JSON.stringify(items); if (key === lastQueue) return; lastQueue = key;
  $("#spQueue").hidden = !items.length;
  $("#spQList").innerHTML = items.map((it, i) =>
    `<li data-i="${i}"><button class="qplay" title="play now"><b>${escHtml(it.name)}</b>${it.by ? `<span>${escHtml(it.by)}</span>` : ""}${it.from ? `<i>♫ ${escHtml(it.from)}</i>` : ""}</button><button class="qdel" title="remove">✕</button></li>`).join("");
}
$("#spQList").onclick = async (e) => {
  const li = e.target.closest("li"); if (!li) return;
  const i = +li.dataset.i;
  if (e.target.closest(".qdel")) await api("DELETE", `/api/spotify/queue/${i}`).catch(() => {});
  else if (e.target.closest(".qplay")) await api("POST", `/api/spotify/queue/play/${i}`).catch(() => {});
  pollSpotify(); setTimeout(pollSpotify, 900);
};
$("#spQClear").onclick = async () => { await api("POST", "/api/spotify/queue/clear").catch(() => {}); pollSpotify(); };
function tickSpotify() {
  const d = sp.data; if (!d || !d.duration || !d.title) return;
  const pos = Math.min(d.duration, d.position + (d.state === "playing" ? (Date.now() - sp.at) / 1000 : 0));
  $("#spBar").style.width = `${(pos / d.duration) * 100}%`;
  $("#spPos").textContent = fmtTime(pos);
}
async function pollSpotify() {
  try { sp.data = await api("GET", "/api/spotify/now"); sp.at = Date.now(); } catch (e) { sp.data = { state: "error" }; }
  renderSpotify();
}
async function spotifyCmd(cmd) {
  try { await api("POST", `/api/spotify/${cmd}`); } catch (e) { toast(e.message); }
  setTimeout(pollSpotify, cmd === "open" ? 2500 : 350);
}
$("#spPlay").onclick = () => spotifyCmd("playpause");
$("#spNext").onclick = () => spotifyCmd("next");
$("#spPrev").onclick = () => spotifyCmd("previous");
$("#spOpen").onclick = () => spotifyCmd("open");
setInterval(pollSpotify, 3000);
setInterval(tickSpotify, 500);

// "play something": typed or spoken. Works wherever the card is, including focus mode.
const askForm = $("#spAskForm"), askInput = $("#spAsk"), micBtn = $("#spMic");
async function askSpotify(text) {
  text = (text || "").trim(); if (!text) return;
  askForm.classList.add("busy"); askInput.value = text;
  try {
    const r = await fetch("/api/spotify/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    const d = await r.json();
    toast((d.ok ? "🎵 " : "😿 ") + (d.say || "hmm"), d.need_login ? 6000 : undefined);
    if (d.need_login) { $("#spKeys").hidden = false; loadSpotifyKeys(); }
    if (d.ok) askInput.value = "";
  } catch (e) { toast("couldn't reach the planner server"); }
  askForm.classList.remove("busy");
  pollSpotify(); setTimeout(pollSpotify, 800); setTimeout(pollSpotify, 3000);
}
$("#spQueueAdd").onclick = async () => {
  const text = askInput.value.trim();
  if (!text) { toast("type a song or \"name (playlist)\", then ＋ to queue it"); askInput.focus(); return; }
  askForm.classList.add("busy");
  try {
    const d = await api("POST", "/api/spotify/queue", { text });
    toast((d.ok ? "🎵 " : "😿 ") + (d.say || "hmm"), d.need_login ? 6000 : undefined); if (d.ok) askInput.value = "";
    if (d.need_login) { $("#spKeys").hidden = false; loadSpotifyKeys(); }
  } catch (e) { toast("couldn't reach the planner server"); }
  askForm.classList.remove("busy"); pollSpotify();
};
askForm.onsubmit = (e) => { e.preventDefault(); if (listenAvailable() && voiceLangSwitch(askInput.value)) { askInput.value = ""; return; } askSpotify(askInput.value); };
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
// In the Mac app, Apple's on-device listener runs natively (window.pywebview.api): one steady mic stream,
// so Spotify isn't turned down every time listening restarts. Elsewhere, fall back to the browser's.
const isMacApp = new URLSearchParams(location.search).has("app");   // app.py opens /?app=1
const nativeApi = () => (window.pywebview && window.pywebview.api && window.pywebview.api.voice_start) ? window.pywebview.api : null;
const canListen = (!!SR && window.isSecureContext) || !!nativeApi();
const PLACEHOLDER_LISTEN = 'say "Spotify, play …" or type · 中文也可以';
const PLACEHOLDER_TYPE = "play something · 播放周杰伦的晴天";
let PLACEHOLDER = canListen ? PLACEHOLDER_LISTEN : PLACEHOLDER_TYPE;
askInput.placeholder = PLACEHOLDER;
// English or Chinese: "Spotify, play …" / "Pikachu, skip" / "皮卡丘，下一首" / "嘿 Spotify 播放周杰伦的晴天"
const WAKE = /(?:(?:hey|hi|ok|okay|yo|嘿|喂|你好)[\s,，]*)?(?:^|[^a-z])(spotify|planner|vincent planner|pikachu|皮卡丘|皮卡)(?![a-z])[\s,.!?:\-，。！？、：]*(.*)$/i;

const voice = { rec: null, mode: null, handsFree: false, armedUntil: 0, heard: "", restartTimer: null, fails: 0, lang: "en-US",
                native: false, nativeRunning: false, tapOnce: false };
const store = { get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } },
                set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} } };
voice.lang = store.get("voiceLang") || ((navigator.language || "").startsWith("zh") ? "zh-CN" : "en-US");
voice.handsFree = store.get("handsFree") !== "0";          // your choice is kept until you change it

function listenAvailable() { return !!nativeApi() || (!isMacApp && !!SR && window.isSecureContext); }
function setMicUI() {
  const can = listenAvailable();
  micBtn.classList.toggle("listening", voice.mode === "tap" || Date.now() < voice.armedUntil);
  const hf = $("#spHandsFree"), lg = $("#spLang");
  hf.hidden = !can; lg.hidden = !can;
  hf.classList.toggle("on", voice.handsFree);
  hf.classList.toggle("live", voice.handsFree && (voice.native ? voice.nativeRunning : voice.mode === "free"));
  lg.textContent = voice.lang.startsWith("zh") ? "中" : "EN";
  lg.title = voice.lang.startsWith("zh") ? "voice: 中文 (tap for English, or say 「英文」) · typing works in both" : 'voice: English (tap for 中文, or say "Chinese") · typing works in both';
  hf.title = voice.handsFree ? 'hands-free is on: just say "Spotify, play …" (tap to turn off)' : "hands-free is off (tap to turn on)";
}
function armFor(ms, label) {
  voice.armedUntil = Date.now() + ms; askInput.value = ""; if (label) askInput.placeholder = label; setMicUI();
  setTimeout(() => { if (Date.now() >= voice.armedUntil) { askInput.placeholder = PLACEHOLDER; setMicUI(); if (voice.tapOnce) endTapOnce(); } }, ms + 100);
}
function stopVoice() {
  clearTimeout(voice.restartTimer);
  if (voice.native) { try { nativeApi().voice_stop(); } catch (e) {} }
  const r = voice.rec; voice.rec = null; voice.mode = null;
  if (r) { r.onend = null; r.onerror = null; r.onresult = null; try { r.abort(); } catch (e) {} }
  setMicUI();
}
function micDenied() {
  // don't flip your hands-free choice off; just say what's wrong
  stopVoice(); askInput.focus();
  toast("mic is off for Vincent Planner · allow it in System Settings → Privacy & Security → Microphone and Speech Recognition, then reopen the app");
}
let lastCmd = { text: "", at: 0 };
function runCommand(text) {
  text = text.trim().replace(/^[,.!?，。！？\s]+/, ""); if (!text) return;
  const key = text.toLowerCase().replace(/[\s,.!?，。！？]/g, "");
  if (key === lastCmd.text && Date.now() - lastCmd.at < 4000) return;   // same thing heard twice
  lastCmd = { text: key, at: Date.now() };
  voice.armedUntil = 0; askInput.placeholder = PLACEHOLDER; setMicUI();
  askSpotify(text);
  if (voice.tapOnce) endTapOnce();
}
// one finished sentence, from either listener
function handleHeard(said, partial) {
  said = (said || "").trim(); if (!said) return;
  const m = said.match(WAKE), armed = Date.now() < voice.armedUntil;
  if (partial) {                                   // live text once the wake word is heard
    if (m || armed) { askInput.value = m ? m[2] : said; if (m && !armed) { voice.armedUntil = Date.now() + 8000; setMicUI(); } }
    return;
  }
  if (voiceLangSwitch(said)) return;               // "Chinese" / 「英文」
  if (m && m[2].trim()) runCommand(m[2]);          // "Spotify, play lover by taylor swift"
  else if (m) { armFor(8000, voice.lang.startsWith("zh") ? "在听… 🎵" : "listening… 🎵"); chime(false); }   // just "Spotify" → wait
  else if (armed) runCommand(said);
  else if (askInput.value) askInput.value = "";
}

// ---- native listener (Mac app) ----
window.nativeVoice = (ev) => {
  if (ev.type === "partial") handleHeard(ev.text, true);
  else if (ev.type === "utterance") handleHeard(ev.text, false);
  else if (ev.type === "state") { voice.nativeRunning = !!ev.running; setMicUI(); }
  else if (ev.type === "error") { voice.nativeRunning = false; if (ev.error === "denied") micDenied(); else toast(ev.error); setMicUI(); }
};
function startNative() { voice.native = true; try { nativeApi().voice_start(voice.lang); } catch (e) {} }
function endTapOnce() { voice.tapOnce = false; voice.mode = null; if (!voice.handsFree) stopVoice(); setMicUI(); }

// ---- browser listener (fallback when not in the Mac app) ----
function startBrowserFree() {
  if (voice.rec || !SR || !window.isSecureContext) return;
  let r; try { r = new SR(); } catch (e) { return; }
  voice.rec = r; voice.mode = "free";
  r.lang = voice.lang; r.continuous = false; r.interimResults = true; r.maxAlternatives = 1;
  r.onresult = (ev) => { voice.fails = 0; for (let i = ev.resultIndex; i < ev.results.length; i++) handleHeard(ev.results[i][0].transcript, !ev.results[i].isFinal); };
  r.onerror = (ev) => { if (ev.error === "not-allowed" || ev.error === "service-not-allowed") { micDenied(); return; } if (ev.error !== "no-speech" && ev.error !== "aborted") voice.fails++; };
  r.onend = () => { if (voice.rec !== r) return; voice.rec = null; voice.mode = null; setMicUI(); if (voice.handsFree) voice.restartTimer = setTimeout(startHandsFree, voice.fails > 3 ? 10000 : 150); };
  try { r.start(); } catch (e) { voice.rec = null; voice.mode = null; }
  setMicUI();
}
function startHandsFree() {
  if (!voice.handsFree) return;
  if (nativeApi()) startNative(); else startBrowserFree();
  setMicUI();
}

micBtn.onclick = () => {
  if (!listenAvailable()) {
    // phones load the planner over plain http, where browsers never allow the mic: use keyboard dictation
    askInput.focus(); askInput.placeholder = "tap 🎤 on your keyboard and say it…";
    toast("on your phone: tap the 🎤 on the keyboard and say it");
    return;
  }
  if (nativeApi()) {                               // next sentence is the command, no wake word needed
    voice.mode = "tap"; voice.tapOnce = true;
    if (!voice.nativeRunning) startNative();
    armFor(8000, voice.lang.startsWith("zh") ? "在听… 🎵" : "listening… 🎵");
    return;
  }
  stopVoice();
  let r; try { r = new SR(); } catch (e) { toast("mic not available here · use the 🎤 key on your keyboard"); return; }
  voice.rec = r; voice.mode = "tap"; voice.heard = "";
  r.lang = voice.lang; r.interimResults = true; r.maxAlternatives = 1;
  r.onresult = (ev) => { voice.heard = Array.from(ev.results).map((x) => x[0].transcript).join(" "); askInput.value = voice.heard; };
  r.onerror = (ev) => { if (ev.error === "not-allowed" || ev.error === "service-not-allowed") micDenied(); else if (ev.error !== "aborted" && ev.error !== "no-speech") toast(`mic: ${ev.error}`); };
  r.onend = () => {
    if (voice.rec !== r) return;
    voice.rec = null; voice.mode = null; askInput.placeholder = PLACEHOLDER; setMicUI();
    const said = voice.heard.trim(); const m = said.match(WAKE);
    if (said && voiceLangSwitch(said)) return;
    if (said) askSpotify(m && m[2].trim() ? m[2] : said);
    voice.restartTimer = setTimeout(startHandsFree, 1500);
  };
  askInput.placeholder = "listening…";
  try { r.start(); } catch (e) { voice.rec = null; voice.mode = null; }
  setMicUI();
};
function setVoiceLang(lang, byVoice) {
  voice.lang = lang; store.set("voiceLang", lang);
  const zh = lang.startsWith("zh");
  if (nativeApi() && voice.native) { try { nativeApi().voice_lang(lang); } catch (e) {} }   // same mic stream, new language
  else { stopVoice(); if (voice.handsFree) voice.restartTimer = setTimeout(startHandsFree, 200); }
  if (byVoice) { armFor(8000, zh ? "在听… 🎵" : "listening… 🎵"); chime(false); }   // next sentence counts as a command
  toast(byVoice ? (zh ? "切换到中文 🎵 说吧" : "switched to English 🎵 go ahead")
               : (zh ? "语音：中文 · 说「皮卡丘，播放周杰伦的晴天」" : 'voice: English · say "Spotify, play …"'));
  setMicUI();
}
$("#spLang").onclick = () => setVoiceLang(voice.lang.startsWith("zh") ? "en-US" : "zh-CN", false);

// say "Chinese" / "Spotify, switch to Chinese" (or 「英文」/「切换到英文」) to change the listening language
const TO_ZH = /^(?:(?:hey|hi|ok|okay)?[\s,]*(?:spotify|planner|pikachu)[\s,.!?]*)?(?:switch(?:ed)? to |change to |speak |use |go |in )?(?:chinese|mandarin|中文|普通话)(?: mode| please| now)?(?![a-z])[\s,.!?，。]*(.*)$/i;
const TO_EN = /^(?:(?:嘿|喂|你好)?[\s,，]*(?:spotify|皮卡丘|皮卡)[\s,，。]*)?(?:切换到|切换成|切到|换成|换到|改成|说|用)?(?:英文|英语|english)(?:模式)?[\s,.!?，。！？]*(.*)$/i;
function voiceLangSwitch(said) {
  const zh = voice.lang.startsWith("zh");
  const m = (zh ? TO_EN : TO_ZH).exec(said.trim());
  if (!m) return false;
  const rest = (m[1] || "").trim();
  const w = rest.match(WAKE);
  const isCommand = !rest || (w && w.index === 0) || /^(?:play|put on|listen to|pause|skip|next)(?![a-z])|^(?:播放|放|来一首|来点|我想听|暂停|下一首)/i.test(rest);
  if (!isCommand) return false;                    // "Chinese homework is due…" is just talking
  setVoiceLang(zh ? "en-US" : "zh-CN", true);
  if (rest) runCommand(w && w[2].trim() ? w[2] : rest);   // "Chinese, Spotify play qi feng le by zhou shen" → run the rest too
  return true;
}
$("#spHandsFree").onclick = () => {
  voice.handsFree = !voice.handsFree;
  store.set("handsFree", voice.handsFree ? "1" : "0");
  if (voice.handsFree) { voice.fails = 0; startHandsFree(); toast('hands-free on · say "Spotify, play …"'); }
  else { stopVoice(); toast("hands-free off"); }
  setMicUI();
};
function voiceBoot() {
  PLACEHOLDER = listenAvailable() ? PLACEHOLDER_LISTEN : PLACEHOLDER_TYPE;
  askInput.placeholder = PLACEHOLDER;
  setMicUI();
  if (voice.handsFree && nativeApi()) startHandsFree();   // auto-listen only in the Mac app; in a browser, tap hands-free
}
setMicUI();
// pywebview injects window.pywebview.api a moment after load
let booted = false;
const boot = () => { if (!booted) { booted = true; voiceBoot(); } };
window.addEventListener("pywebviewready", boot);
if (!isMacApp) setTimeout(boot, 800);            // plain browser: no native listener to wait for
else { const wait = setInterval(() => { if (nativeApi()) { clearInterval(wait); boot(); } }, 300); }
async function loadSpotifyAccount() {
  try {
    const a = await api("GET", "/api/spotify/account");
    $("#spConnect").textContent = a.connected ? "Disconnect" : "Connect Spotify account";
    $("#spConnect").dataset.connected = a.connected ? "1" : "";
    $("#spAcctStatus").textContent = a.connected ? `connected${a.name ? " as " + a.name : ""} ✓ · playlists can be queued` : "needed to queue your playlists";
  } catch (e) {}
}
$("#spConnect").onclick = async () => {
  if ($("#spConnect").dataset.connected) { await api("POST", "/api/spotify/disconnect").catch(() => {}); loadSpotifyAccount(); return; }
  try {
    const d = await api("POST", "/api/spotify/login");
    if (!d.ok) { toast(d.say || "save your API keys first"); return; }
    toast("Spotify's login opened on the Mac · log in, then come back");
    $("#spAcctStatus").textContent = "waiting for you to log in…";
    let n = 0; const iv = setInterval(async () => { await loadSpotifyAccount(); if ($("#spConnect").dataset.connected || ++n > 60) clearInterval(iv); }, 3000);
  } catch (e) { toast("couldn't reach the planner server"); }
};
async function loadSpotifyKeys() {
  loadSpotifyAccount();
  try { const k = await api("GET", "/api/spotify/keys"); $("#spClientId").value = k.client_id || ""; $("#spKeysStatus").textContent = k.set ? "keys saved · one-shot play on" : "no keys · opens search in Spotify instead"; } catch (e) {}
}
$("#spGear").onclick = () => { const p = $("#spKeys"); p.hidden = !p.hidden; if (!p.hidden) loadSpotifyKeys(); };
$("#spKeysSave").onclick = async () => {
  const b = $("#spKeysSave"); b.disabled = true;
  try {
    const r = await fetch("/api/spotify/keys", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client_id: $("#spClientId").value, client_secret: $("#spClientSecret").value }) });
    const d = await r.json();
    $("#spKeysStatus").textContent = d.ok ? "keys work · one-shot play on ✓" : `Spotify rejected them: ${d.error || "check both values"}`;
    if (d.ok) toast("Spotify keys saved");
  } catch (e) { $("#spKeysStatus").textContent = "couldn't save"; }
  b.disabled = false;
};

/* ---------- screenshot import ---------- */
async function uploadScreenshot(file) {
  toast(`reading ${file.name}…`, 8000);
  const fd = new FormData(); fd.append("file", file);
  const r = await fetch("/api/screenshot", { method: "POST", body: fd });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { toast(data.error || "could not read that screenshot", 5000); return; }
  if (!data.found.length) { toast("couldn't find any 'Due …' lines in that screenshot", 5000); return; }
  await loadTasks();
  showImport({ found: data.found, tasks: data.tasks, file: file.name });
  api("POST", "/api/import/seen");
}
function showImport(li) {
  $("#importTitle").textContent = `📸 ${li.found.length} assignment${li.found.length === 1 ? "" : "s"} from your screenshot`;
  const ul = $("#importList"); ul.innerHTML = "";
  for (const f of li.found) {
    const el = document.createElement("li");
    el.innerHTML = `<span>${escapeHTML(f.title)}</span>${f.course ? `<span class="tag">${escapeHTML(f.course)}</span>` : ""}
      <span class="when">${fmtShort(f.date)}</span>${f.done ? `<span class="tag done">turned in</span>` : ""}`;
    ul.appendChild(el);
  }
  $("#importPanel").hidden = false;
  const first = li.found.find((f) => !f.done);
  if (first) { state.selected = first.date; state.y = fromISO(first.date).getFullYear(); state.m = fromISO(first.date).getMonth(); render(); }
}
$("#importOk").onclick = () => { $("#importPanel").hidden = true; };
$("#importUndo").onclick = async () => { const r = await api("POST", "/api/import/undo"); $("#importPanel").hidden = true; toast(`removed ${r.removed} task(s)`); loadTasks(); };
$("#fileInput").onchange = async (e) => { for (const f of e.target.files) await uploadScreenshot(f); e.target.value = ""; };

let dragDepth = 0;
addEventListener("dragenter", (e) => { e.preventDefault(); if (++dragDepth === 1) document.body.classList.add("dragging"); });
addEventListener("dragleave", (e) => { e.preventDefault(); if (--dragDepth <= 0) { dragDepth = 0; document.body.classList.remove("dragging"); } });
addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", async (e) => {
  e.preventDefault(); dragDepth = 0; document.body.classList.remove("dragging");
  for (const f of e.dataTransfer.files) if (f.type.startsWith("image/")) await uploadScreenshot(f);
});

async function pollImports() {
  try {
    const li = await api("GET", "/api/import/last");
    if (li && !li.seen) { await api("POST", "/api/import/seen"); await loadTasks(); showImport(li); toast(`📸 added ${li.found.length} from ${li.file}`, 5000); }
  } catch (e) { /* server restarting */ }
}

/* ---------- google classroom ---------- */
async function refreshClassroom() {
  const s = await api("GET", "/api/classroom/status");
  const dot = $("#classroomDot"), text = $("#classroomText"), btn = $("#classroomBtn");
  btn.disabled = false;
  if (!s.has_credentials) {
    dot.className = "dot"; text.textContent = "Classroom"; btn.textContent = "Set up";
    btn.onclick = () => toast("Optional: put credentials.json into VincentPlanner/data — see README. Screenshots work without it.", 7000);
  } else if (!s.connected) {
    dot.className = "dot warn"; text.textContent = "Classroom: not connected"; btn.textContent = "Connect";
    btn.onclick = async () => {
      btn.disabled = true; toast("Opening Google sign-in in your browser…", 5000);
      try { const r = await api("POST", "/api/classroom/connect"); toast(`Connected! ${r.summary.added} assignments added 📚`); await loadTasks(); }
      catch (e) { toast("Connect failed: " + e.message, 6000); }
      refreshClassroom();
    };
  } else {
    dot.className = "dot on";
    text.textContent = `Classroom · synced ${s.last_sync ? timeAgo(s.last_sync.at) : "never"}`; btn.textContent = "Sync";
    btn.onclick = async () => {
      btn.disabled = true; btn.textContent = "…";
      try { const r = await api("POST", "/api/classroom/sync"); toast(`Synced: +${r.summary.added} new, ${r.summary.completed} submitted ✓`); await loadTasks(); }
      catch (e) { toast("Sync failed: " + e.message, 6000); }
      refreshClassroom();
    };
    text.ondblclick = async () => { if (confirm("Disconnect Google Classroom?")) { await api("POST", "/api/classroom/disconnect"); refreshClassroom(); } };
    text.title = "double-click to disconnect";
  }
}
function timeAgo(iso) {
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
}

/* ---------- misc ---------- */
let toastTimer;
function toast(msg, ms = 2500) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), ms);
}
function escapeHTML(s) { return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

/* ---------- wire up ---------- */
$("#prevMonth").onclick = () => { if (--state.m < 0) { state.m = 11; state.y--; } render(); };
$("#nextMonth").onclick = () => { if (++state.m > 11) { state.m = 0; state.y++; } render(); };
$("#todayBtn").onclick = () => { const d = new Date(); state.y = d.getFullYear(); state.m = d.getMonth(); state.selected = todayStr(); render(); };
$("#addForm").onsubmit = async (e) => {
  e.preventDefault(); const input = $("#addInput"); const v = input.value.trim(); if (!v) return;
  input.value = ""; try { await addTask(v); } catch (err) { toast(err.message); }
};
$("#popupBtn").onclick = () => api("POST", "/api/overdue/popup").then(() => toast("popup opened"));
document.querySelectorAll("#themes button").forEach((b) => (b.onclick = () => { applyTheme(b.dataset.theme); render(); }));
document.addEventListener("visibilitychange", () => { if (!document.hidden) { loadTasks(); refreshClassroom(); pollImports(); pollSpotify(); } });
// live sync: Mac, phone and focus mode all watch the same task file; refresh the moment it changes
let tasksVersion = null;
async function syncTasks() {
  if (document.hidden) return;
  try {
    const { v } = await api("GET", "/api/tasks/version");
    if (tasksVersion === null) { tasksVersion = v; return; }
    if (v === tasksVersion || document.activeElement?.isContentEditable) return;
    tasksVersion = v;
    await loadTasks();
  } catch (e) {}
}
setInterval(syncTasks, 2000);
setInterval(pollImports, 8000);
setInterval(refreshClassroom, 5 * 60000);

/* ---------- phone panel ---------- */
async function openPhonePanel() {
  const p = await api("GET", "/api/phone");
  $("#phoneUrl").textContent = p.url; $("#phoneUrl").href = p.url;
  if ($("#phoneIpUrl")) $("#phoneIpUrl").textContent = p.ip_url || "";
  $("#phoneQr").src = `/api/phone/qr.png?t=${Date.now()}`;
  $("#ntfyTopic").value = p.ntfy_topic; $("#nagMinutes").value = String(p.nag_minutes);
  $("#nagFrom").value = String(p.nag_today_from); $("#nagEnabled").checked = p.nag_enabled;
  $("#phonePanel").hidden = false;
}
$("#phoneBtn").onclick = () => openPhonePanel().catch((e) => toast(e.message));
$("#phoneClose").onclick = () => { $("#phonePanel").hidden = true; };
$("#phoneSave").onclick = async () => {
  await api("POST", "/api/phone/settings", { ntfy_topic: $("#ntfyTopic").value, nag_minutes: +$("#nagMinutes").value, nag_today_from: +$("#nagFrom").value, nag_enabled: $("#nagEnabled").checked });
  toast($("#nagEnabled").checked ? "saved — your phone will be nagged" : "saved");
};
$("#phoneTest").onclick = async () => {
  try { await api("POST", "/api/phone/settings", { ntfy_topic: $("#ntfyTopic").value }); await api("POST", "/api/phone/test"); toast("sent! check the ntfy app"); }
  catch (e) { toast("couldn't send: " + e.message, 5000); }
};

/* ---------- focus timer ---------- */
const timer = FocusTimer($("#timer"), { onDone: (mode, msg) => toast(msg, 5000) });

/* ---------- focus mode: full screen, only what's left, no exit until done ---------- */
const focus = { on: false, timerHome: null, spotifyHome: null, celebrated: false, holdTimer: null, floatTimer: null };
let wakeLock = null;
async function keepAwake() {
  try { if ("wakeLock" in navigator && !wakeLock) { wakeLock = await navigator.wakeLock.request("screen"); wakeLock.addEventListener("release", () => (wakeLock = null)); } } catch (e) {}
}
function focusLeft() { const today = todayStr(); return state.tasks.filter((t) => !t.done && t.date <= today).sort((a, b) => a.date.localeCompare(b.date)); }
function enterFocus() {
  focus.on = true; focus.celebrated = false;
  try { localStorage.setItem("focusMode", "1"); } catch (e) {}
  document.body.classList.add("focusing");
  $("#focusOverlay").hidden = false;
  $("#focusMascot").innerHTML = mascotHTML(state.theme === "mix" ? randomTheme() : state.active);
  const tEl = $("#timer"); focus.timerHome = focus.timerHome || tEl.parentElement; $("#focusTimerSlot").appendChild(tEl);
  const sEl = $("#spotify"); focus.spotifyHome = focus.spotifyHome || sEl.parentElement; $("#focusSpotifySlot").appendChild(sEl);
  renderFocus(); keepAwake();
  if (!navigator.standalone && document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => {});
}
function exitFocus() {
  focus.on = false;
  try { localStorage.removeItem("focusMode"); } catch (e) {}
  document.body.classList.remove("focusing");
  $("#focusOverlay").hidden = true;
  if (focus.timerHome) focus.timerHome.appendChild($("#timer"));
  if (focus.spotifyHome) focus.spotifyHome.appendChild($("#spotify"));
  stopFloaters();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
}
function startFloaters() {
  if (focus.floatTimer) return;
  const icons = ["💖", "⭐", "✨", "🌸", "💫", "🩷", "🌟"];
  const box = $("#freeFloat");
  focus.floatTimer = setInterval(() => {
    if (document.hidden) return;
    const s = document.createElement("span");
    s.textContent = icons[Math.floor(Math.random() * icons.length)];
    s.style.left = `${Math.random() * 100}%`;
    s.style.fontSize = `${16 + Math.random() * 22}px`;
    s.style.animationDuration = `${5 + Math.random() * 5}s`;
    box.appendChild(s);
    setTimeout(() => s.remove(), 10500);
  }, 350);
}
function stopFloaters() { clearInterval(focus.floatTimer); focus.floatTimer = null; $("#freeFloat").innerHTML = ""; }
function renderFocus() {
  if (!focus.on) return;
  const list = focusLeft(), ul = $("#focusTasks"); ul.innerHTML = "";
  $("#focusSub").textContent = list.length ? `${list.length} thing${list.length === 1 ? "" : "s"} between you and freedom` : "";
  for (const t of list) {
    const li = document.createElement("li"); li.className = "task";
    const late = t.date < todayStr();
    li.innerHTML = `<button class="check"></button><span class="title">${escapeHTML(t.title)}${late ? `<small> · ${fmtShort(t.date)}</small>` : ""}</span>${t.course ? `<span class="badge">${escapeHTML(t.course)}</span>` : ""}`;
    li.querySelector(".check").onclick = () => { li.classList.add("done"); setTimeout(() => toggle(t), 250); };
    ul.appendChild(li);
  }
  const free = !list.length;
  $("#focusFree").hidden = !free;
  $("#focusInner").classList.toggle("is-free", free);
  if (free) {
    const doneToday = state.tasks.filter((t) => t.done && t.completed && t.completed.startsWith(todayStr())).length;
    const mins = Math.round(timer.focusedToday() / 60);
    $("#freeStats").textContent = `${doneToday} task${doneToday === 1 ? "" : "s"} done today${mins ? ` · ${mins} min focused` : ""} · go do something fun`;
    startFloaters();
    if (!focus.celebrated) {
      focus.celebrated = true;
      $("#focusFreeMascot").innerHTML = mascotHTML(randomTheme());
      const el = $("#focusFree"); el.classList.remove("show"); void el.offsetWidth; el.classList.add("show");
      confetti(260); setTimeout(() => confetti(180), 700); setTimeout(() => confetti(140), 1500);
      chime(true);
    }
  } else { stopFloaters(); focus.celebrated = false; }
}
$("#focusBtn").onclick = enterFocus;
$("#focusExit").onclick = exitFocus;
// ways out: hold the "leave" button for 2 s, hold the character for 4 s, or press Esc twice (Mac)
function holdToExit(el, ms, label) {
  let timer = null, pressedAt = 0;
  const end = () => { el.classList.remove("holding"); clearTimeout(timer); timer = null; };
  el.addEventListener("pointerdown", (e) => {
    e.preventDefault(); pressedAt = Date.now(); el.classList.add("holding");
    timer = setTimeout(() => { end(); exitFocus(); toast(label); }, ms);
  });
  el.addEventListener("contextmenu", (e) => e.preventDefault());
  ["pointerup", "pointerleave", "pointercancel"].forEach((ev) => el.addEventListener(ev, () => {
    if (timer && Date.now() - pressedAt < ms - 100 && el.id === "focusLeave") toast(`hold it for ${ms / 1000} seconds to leave`);
    end();
  }));
}
holdToExit($("#focusLeave"), 2000, "left focus mode · come back soon");
holdToExit($("#focusMascot"), 4000, "focus mode force-quit");
let lastEsc = 0;
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !focus.on || e.target.isContentEditable) return;
  const now = Date.now();
  if (now - lastEsc < 1500) { lastEsc = 0; exitFocus(); toast("left focus mode"); }
  else { lastEsc = now; toast("press Esc again to leave focus mode"); }
});
document.addEventListener("visibilitychange", () => { if (!document.hidden && focus.on) keepAwake(); });

(async () => {
  try { state.chars = await api("GET", "/api/characters"); } catch { state.chars = {}; }
  applyTheme(state.theme);
  await loadTasks();
  try { if (localStorage.getItem("focusMode") || new URLSearchParams(location.search).has("focus")) enterFocus(); } catch (e) {}
  refreshClassroom();
  pollImports();
  pollSpotify();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
})();
