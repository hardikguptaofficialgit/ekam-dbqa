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
    --card: #FFFCF7;
    --ink: #392C25;
    --muted: #736257;
    --clay: #C2694A;
    --sand: #EADBC6;
    --gutter: max(16px, (100vw - 780px) / 2);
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
    padding: 16px var(--gutter) 12px;
    padding-top: max(16px, env(safe-area-inset-top));
    flex: 0 0 auto;
  }
  .logo { flex: 0 0 auto; }
  .title { display: flex; flex-direction: column; line-height: 1.15; }
  .title b { font-size: 21px; letter-spacing: -0.01em; }
  .title span { font-size: 14px; color: var(--muted); }
  .status {
    margin-left: auto;
    display: inline-flex; align-items: center; gap: 7px;
    font-size: 14px; font-weight: 600; color: var(--muted);
    background: var(--card); border-radius: 999px; padding: 7px 12px;
    box-shadow: var(--edge), var(--drop-sm);
  }
  .status .pip { width: 7px; height: 7px; border-radius: 50%; background: #c9a893; }
  .status.ready .pip { background: var(--clay); }
  .status.bad { background: var(--sand); }
  .status.bad .pip { background: var(--muted); }

  .thread {
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    -webkit-overflow-scrolling: touch;
    padding: 16px var(--gutter) 20px;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }
  .msg {
    flex: none;
    max-width: min(90%, 640px);
    padding: 14px 18px;
    font-size: 18px;
    overflow-wrap: anywhere;
    white-space: pre-wrap;
    box-shadow: var(--edge), var(--drop);
  }
  .msg.q {
    align-self: flex-end;
    background: var(--clay);
    color: #fff8f2;
    border-radius: 20px 20px 6px 20px;
    font-weight: 700;
  }
  .msg.a {
    align-self: flex-start;
    background: var(--card);
    border-radius: 20px 20px 20px 6px;
  }
  .msg.a.handoff { background: var(--sand); }
  .tag {
    display: block; font-size: 11.5px; font-weight: 700; letter-spacing: 0.06em;
    text-transform: uppercase; color: var(--ink); margin-bottom: 6px; opacity: 0.85;
  }
  .meta { font-size: 14px; color: var(--muted); margin-top: 7px; }
  .typing { display: inline-flex; gap: 5px; align-items: center; height: 20px; }
  .typing i { width: 6px; height: 6px; border-radius: 50%; background: var(--clay); animation: blink 1.1s infinite; }
  .typing i:nth-child(2) { animation-delay: 0.18s; }
  .typing i:nth-child(3) { animation-delay: 0.36s; }
  @keyframes blink { 0%, 100% { opacity: 0.25; } 45% { opacity: 1; } }
  @media (prefers-reduced-motion: reduce) { .typing i { animation: none; } }
  .intro { margin: auto; text-align: center; max-width: 420px; color: var(--muted); }
  .intro svg {
    display: block; margin: 0 auto 22px; padding: 16px;
    background: var(--card); color: var(--clay); border-radius: 30px;
    box-shadow: var(--edge), var(--drop);
  }
  h1 { margin: 0 0 10px; color: var(--ink); font: 500 clamp(32px, 8vw, 42px)/1.15 Georgia, serif; letter-spacing: -.035em; }
  .dock { flex: none; padding-bottom: max(16px, env(safe-area-inset-bottom)); }
  .chips {
    display: flex; gap: 10px; overflow-x: auto; padding: 10px var(--gutter) 16px;
    scrollbar-width: none;
  }
  button, input, textarea {
    border: 0; font: inherit; color: inherit; background: var(--card); min-width: 0;
  }
  button { cursor: pointer; }
  button, .ask, .dbrow input { box-shadow: var(--edge), var(--drop-sm); }
  .chip {
    flex: none; font-size: 16px; font-weight: 500; border-radius: 24px;
    padding: 10px 16px;
  }
  .ask {
    margin: 0 var(--gutter); display: flex; align-items: flex-end;
    background: var(--card); border-radius: 34px; padding: 8px;
    box-shadow: var(--edge), var(--drop);
  }
  textarea {
    flex: 1; min-height: 52px; max-height: 132px; resize: none;
    padding: 13px 12px; font-size: 18px; line-height: 26px; background: transparent;
  }
  textarea::placeholder { color: var(--muted); }
  .send {
    flex: none; border-radius: 50%; width: 52px; height: 52px;
    background: var(--clay); color: var(--card); padding: 0;
    display: grid; place-items: center;
  }
  .send:disabled { background: #E4DAD0; color: #928479; cursor: wait; box-shadow: var(--edge); }
  .db { padding: 0 var(--gutter); }
  .db summary {
    cursor: pointer; color: var(--muted); font-size: 14px;
    text-align: center; padding: 12px 0 2px;
  }
  .dbrow { display: flex; gap: 8px; padding-top: 10px; }
  .dbrow input { flex: 1; }
  .dbrow input, .dbrow button { border-radius: 18px; padding: 12px 14px; }
  .dbrow button { font-weight: 600; }
  @media (max-height: 560px) {
    .intro svg, .title span { display: none; }
    header { padding-block: 6px; }
    .dock { padding-bottom: env(safe-area-inset-bottom); }
    .chips { padding-block: 6px; }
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

<main class="thread" id="thread" role="log">
  <div class="intro" id="intro">
    <svg width="88" height="88" viewBox="0 0 56 56" fill="currentColor" aria-hidden="true">
      <path d="M9 24v-6q0-9 9-9h9v20H16q0-5-7-5Zm38 0v-6q0-9-9-9h-9v20h11q0-5 7-5Z"/>
      <path d="M5 30a4 4 0 0 1 8 0v2h30v-2a4 4 0 0 1 8 0v8q0 5-5 5h-1v4h-4v-4H15v4h-4v-4h-1q-5 0-5-5Z"/>
    </svg>
    <h1>How can I help?</h1>
    Ask about products, prices, stock, store hours, orders or returns.
  </div>
</main>

<div class="dock">
  <div class="chips" id="chips">
    <button class="chip" data-q="What is the price of the Aurelia sofa 3 seater?">Aurelia 3-seater price</button>
    <button class="chip" data-q="Show me your cheapest sofa">Cheapest sofa</button>
    <button class="chip" data-q="What time does the Koramangala store open and close?">Koramangala hours</button>
    <button class="chip" data-q="What is your return policy?">Return policy</button>
  </div>
  <form class="ask" id="ask">
    <textarea id="box" rows="1" aria-label="Question" placeholder="Ask Ekam anything…" autocomplete="off"></textarea>
    <button class="send" id="send" type="submit" aria-label="Send">
      <svg viewBox="0 0 24 24" width="29" height="29" aria-hidden="true">
        <path fill="currentColor" d="M2 9.5 21 2q1.4-.5 1 1L16 21q-.4 1.3-1.6.5L9 17l-2.5 2.5V15L18 5.5 5.7 12.8 2 11q-1.5-.8 0-1.5Z"/>
      </svg>
    </button>
  </form>
  <div class="db">
    <details>
      <summary>Use a different database</summary>
      <div class="dbrow">
        <input id="dburl" aria-label="Database URL" placeholder="postgresql://user:pass@host:5432/db">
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
