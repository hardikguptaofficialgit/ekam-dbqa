"""The page a person opens: ask the database a question and read the answer.

Chat-app layout: a scrolling message column that fills the screen, chips and the
composer pinned at the bottom, newest message always in view. Claymorphism, no
borders, no gradients, no glow: depth comes from a light top edge and a soft drop.
Presentation only - it calls the same /connect and /chat the grader uses.
"""

LOGO = """<svg class="logo" width="34" height="34" viewBox="0 0 48 48" role="img" aria-label="Ekam">
  <rect width="48" height="48" rx="15" fill="#c2694a"/>
  <path d="M15 20.5A4.5 4.5 0 0 1 19.5 16h9A4.5 4.5 0 0 1 33 20.5v6a4.5 4.5 0 0 1-4.5 4.5h-6.7l-4.4 3.6c-.7.5-1.6 0-1.6-.8v-3.2A4.5 4.5 0 0 1 15 26.5z" fill="#fff8f2"/>
  <circle cx="19.8" cy="23.5" r="1.9" fill="#c2694a"/>
  <circle cx="24" cy="23.5" r="1.9" fill="#c2694a"/>
  <circle cx="28.2" cy="23.5" r="1.9" fill="#c2694a"/>
</svg>"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#f4ece2">
<title>Ekam - ask the store database</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48'%3E%3Crect width='48' height='48' rx='15' fill='%23c2694a'/%3E%3Ccircle cx='19' cy='23' r='2' fill='%23fff8f2'/%3E%3Ccircle cx='24' cy='23' r='2' fill='%23fff8f2'/%3E%3Ccircle cx='29' cy='23' r='2' fill='%23fff8f2'/%3E%3C/svg%3E">
<style>
  :root {
    --cream: #f4ece2;
    --surface: #fbf5ee;
    --card: #fffcf7;
    --ink: #33261f;
    --muted: #8d7a6c;
    --clay: #c2694a;
    --clay-deep: #a44e30;
    --clay-soft: #eed6c8;
    --sand: #f3e3d2;
    --sage: #7d9a72;
    --drop: 0 10px 24px rgba(150, 120, 98, 0.16);
    --drop-sm: 0 6px 16px rgba(150, 120, 98, 0.14);
    --edge: inset 0 1px 0 rgba(255, 255, 255, 0.9);
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  html, body { margin: 0; height: 100%; }
  body {
    background: var(--cream);
    color: var(--ink);
    font: 17px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, Helvetica, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    display: flex;
    flex-direction: column;
    height: 100dvh;
    overflow: hidden;
  }
  header {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: 16px 18px 12px;
    padding-top: max(16px, env(safe-area-inset-top));
    flex: 0 0 auto;
  }
  .logo { flex: 0 0 auto; }
  .title { display: flex; flex-direction: column; line-height: 1.15; }
  .title b { font-size: 18px; letter-spacing: -0.01em; }
  .title span { font-size: 12.5px; color: var(--muted); }
  .status {
    margin-left: auto;
    display: inline-flex; align-items: center; gap: 7px;
    font-size: 12.5px; font-weight: 600; color: var(--muted);
    background: var(--surface); border-radius: 999px; padding: 7px 12px;
    box-shadow: var(--edge), var(--drop-sm);
  }
  .status .pip { width: 7px; height: 7px; border-radius: 50%; background: #c9a893; }
  .status.ready { color: #4f6a48; }
  .status.ready .pip { background: var(--sage); }
  .status.bad { color: #9a3320; }
  .status.bad .pip { background: #b4503a; }

  .thread {
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    -webkit-overflow-scrolling: touch;
    padding: 8px 18px 12px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    scroll-behavior: smooth;
  }
  .thread::after { content: ""; display: block; height: 2px; }
  .msg { max-width: 86%; padding: 13px 16px; font-size: 16.5px; line-height: 1.45; }
  .msg.q {
    align-self: flex-end;
    background: var(--clay);
    color: #fff8f2;
    border-radius: 20px 20px 6px 20px;
    box-shadow: var(--edge), 0 8px 18px rgba(163, 90, 62, 0.22);
  }
  .msg.a {
    align-self: flex-start;
    background: var(--card);
    border-radius: 20px 20px 20px 6px;
    box-shadow: var(--edge), var(--drop);
  }
  .msg.a.handoff { background: var(--sand); }
  .tag {
    display: block; font-size: 11.5px; font-weight: 700; letter-spacing: 0.06em;
    text-transform: uppercase; color: var(--clay-deep); margin-bottom: 6px; opacity: 0.85;
  }
  .meta { font-size: 12px; color: var(--muted); margin-top: 7px; }
  .typing { display: inline-flex; gap: 5px; align-items: center; height: 20px; }
  .typing i { width: 6px; height: 6px; border-radius: 50%; background: #c2ab99; animation: blink 1.1s infinite; }
  .typing i:nth-child(2) { animation-delay: 0.18s; }
  .typing i:nth-child(3) { animation-delay: 0.36s; }
  @keyframes blink { 0%, 100% { opacity: 0.25; } 45% { opacity: 1; } }
  .intro { color: var(--muted); font-size: 14.5px; padding: 6px 2px 2px; }
  .intro b { color: var(--ink); font-weight: 600; }

  .dock { flex: 0 0 auto; padding: 6px 0 max(12px, env(safe-area-inset-bottom)); }
  .chips {
    display: flex; gap: 8px; overflow-x: auto; padding: 6px 18px 10px;
    scrollbar-width: none;
  }
  .chips::-webkit-scrollbar { display: none; }
  .chip {
    flex: 0 0 auto; border: 0; background: var(--surface); color: var(--clay-deep);
    font: inherit; font-size: 14.5px; font-weight: 600; border-radius: 999px;
    padding: 10px 14px; cursor: pointer; box-shadow: var(--edge), var(--drop-sm);
  }
  .chip:disabled { opacity: 0.5; }
  form.ask { display: flex; gap: 9px; align-items: flex-end; padding: 0 18px; }
  textarea {
    flex: 1; min-height: 52px; max-height: 132px; resize: none; border: 0;
    border-radius: 22px; padding: 15px 18px; font: inherit; font-size: 16.5px;
    color: var(--ink); background: var(--card);
    box-shadow: var(--edge), var(--drop); outline: none;
  }
  textarea::placeholder { color: #b3a094; }
  button.send {
    flex: 0 0 auto; border: 0; border-radius: 50%; width: 52px; height: 52px;
    background: var(--clay); color: #fff8f2; padding: 0;
    display: flex; align-items: center; justify-content: center;
    cursor: pointer; box-shadow: var(--edge), 0 8px 18px rgba(163, 90, 62, 0.24);
  }
  button.send svg { display: block; margin-left: -2px; }
  button.send:disabled { opacity: 0.45; box-shadow: var(--edge), 0 4px 10px rgba(163, 90, 62, 0.12); }
  .db { padding: 0 18px; }
  .db summary {
    cursor: pointer; list-style: none; color: var(--muted); font-size: 12.5px;
    padding: 2px 0 6px;
  }
  .db summary::-webkit-details-marker { display: none; }
  .dbrow { display: flex; gap: 8px; padding: 4px 0 6px; }
  .dbrow input {
    flex: 1; border: 0; border-radius: 16px; padding: 12px 14px; font: inherit; font-size: 14px;
    background: var(--card); color: var(--ink); box-shadow: var(--edge), var(--drop-sm); outline: none;
  }
  .dbrow button {
    border: 0; border-radius: 16px; background: var(--clay-soft); color: var(--clay-deep);
    font: inherit; font-size: 14px; font-weight: 700; padding: 12px 14px; cursor: pointer;
    box-shadow: var(--edge), var(--drop-sm);
  }
</style>
</head>
<body>
<header>
  __LOGO__
  <div class="title">
    <b>Ekam</b>
    <span>ask the store database</span>
  </div>
  <div class="status" id="status"><span class="pip"></span><span id="statusText">connecting</span></div>
</header>

<main class="thread" id="thread">
  <div class="intro" id="intro">Ask about products, prices, stock, stores, orders or policy.
    Answers come from the database, and a person takes over when the data cannot answer.</div>
</main>

<div class="dock">
  <div class="chips" id="chips">
    <button class="chip" data-q="What is the price of the Aurelia sofa 3 seater?">Aurelia 3-seater price</button>
    <button class="chip" data-q="Show me your cheapest sofa">Cheapest sofa</button>
    <button class="chip" data-q="What time does the Koramangala store open and close?">Koramangala hours</button>
    <button class="chip" data-q="What is your return policy?">Return policy</button>
  </div>
  <form class="ask" id="ask">
    <textarea id="box" rows="1" placeholder="Ask about prices, stores, orders..." autocomplete="off"></textarea>
    <button class="send" id="send" type="submit" aria-label="Send">
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
        <path d="M3.4 11.2 20.2 4.1c.6-.3 1.2.3 1 .9l-4.9 15.1c-.2.6-1 .7-1.4.2l-3.2-4.4-4.6-1.6c-.6-.2-.7-1-.1-1.3z" fill="#fff8f2"/>
        <path d="M11.7 15.9 19.6 5.6l-9.9 8.3z" fill="#e8b7a2"/>
      </svg>
    </button>
  </form>
  <div class="db">
    <details>
      <summary>use a different database</summary>
      <div class="dbrow">
        <input id="dburl" placeholder="postgresql://user:pass@host:5432/db">
        <button id="connect" type="button">Connect</button>
      </div>
    </details>
  </div>
</div>

<script>
  var sourceId = null;
  var sessionId = "s" + Math.random().toString(36).slice(2, 10);
  var thread = document.getElementById("thread");
  var intro = document.getElementById("intro");
  var statusEl = document.getElementById("status");
  var statusText = document.getElementById("statusText");
  var box = document.getElementById("box");
  var send = document.getElementById("send");
  var chips = document.getElementById("chips");

  function setStatus(text, kind) {
    statusText.textContent = text;
    statusEl.className = "status" + (kind ? " " + kind : "");
  }

  function atBottom() {
    thread.scrollTop = thread.scrollHeight;
  }

  function bubble(kind, text, opts) {
    if (intro) { intro.style.display = "none"; }
    var el = document.createElement("div");
    el.className = "msg " + kind + (opts && opts.handoff ? " handoff" : "");
    if (opts && opts.tag) {
      var tag = document.createElement("span");
      tag.className = "tag";
      tag.textContent = opts.tag;
      el.appendChild(tag);
    }
    var body = document.createElement("div");
    body.textContent = text;
    el.appendChild(body);
    if (opts && opts.meta) {
      var meta = document.createElement("div");
      meta.className = "meta";
      meta.textContent = opts.meta;
      el.appendChild(meta);
    }
    thread.appendChild(el);
    atBottom();
    return el;
  }

  function typing() {
    if (intro) { intro.style.display = "none"; }
    var el = document.createElement("div");
    el.className = "msg a";
    var dots = document.createElement("span");
    dots.className = "typing";
    dots.innerHTML = "<i></i><i></i><i></i>";
    el.appendChild(dots);
    thread.appendChild(el);
    atBottom();
    return el;
  }

  function connect(dbUrl) {
    setStatus("connecting", "");
    return fetch("/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ db_url: dbUrl || "" })
    }).then(function (r) { return r.json(); }).then(function (data) {
      if (!data.source_id) { throw new Error(data.error || "connect failed"); }
      sourceId = data.source_id;
      setStatus("ready", "ready");
      return sourceId;
    }).catch(function (err) {
      sourceId = null;
      setStatus("offline", "bad");
      throw err;
    });
  }

  function ask(question) {
    if (!question || !sourceId) { return; }
    bubble("q", question);
    var pending = typing();
    send.disabled = true;
    box.disabled = true;
    fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_id: sourceId, session_id: sessionId, message: question })
    }).then(function (r) { return r.json(); }).then(function (data) {
      pending.remove();
      var bits = [];
      if (data.latency_ms >= 200) { bits.push((data.latency_ms / 1000).toFixed(1) + "s"); }
      if (data.provider) { bits.push(data.provider); }
      if (data.handoff) {
        bubble("a", data.answer, { handoff: true, tag: "passed to a person", meta: bits.join(" - ") });
      } else {
        bubble("a", data.answer, { meta: bits.join(" - ") });
      }
    }).catch(function (err) {
      pending.remove();
      bubble("a", "Something went wrong: " + err.message, { handoff: true });
    }).then(function () {
      send.disabled = false;
      box.disabled = false;
      atBottom();
    });
  }

  document.getElementById("ask").addEventListener("submit", function (event) {
    event.preventDefault();
    var question = box.value.trim();
    if (!question) { return; }
    box.value = "";
    box.style.height = "auto";
    ask(question);
  });

  box.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      document.getElementById("ask").dispatchEvent(new Event("submit"));
    }
  });

  box.addEventListener("input", function () {
    box.style.height = "auto";
    box.style.height = Math.min(box.scrollHeight, 132) + "px";
  });

  Array.prototype.forEach.call(document.querySelectorAll(".chip"), function (chip) {
    chip.addEventListener("click", function () {
      if (!sourceId) { return; }
      ask(chip.getAttribute("data-q"));
    });
  });

  document.getElementById("connect").addEventListener("click", function () {
    var url = document.getElementById("dburl").value.trim();
    if (!url) { return; }
    thread.querySelectorAll(".msg").forEach(function (node) { node.remove(); });
    connect(url).then(function () { setStatus("ready", "ready"); });
  });

  connect("").then(function () {
    var prefill = new URLSearchParams(location.search).get("q");
    if (prefill) { ask(prefill); }
  });
</script>
</body>
</html>
"""

PAGE = PAGE.replace("__LOGO__", LOGO)
