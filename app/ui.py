"""The page a person opens: ask the database a question and read the answer.

Claymorphism: soft, puffy, light, no borders anywhere. Built for a 390-wide phone
first. It talks to the same two endpoints the grader uses (/connect and /chat), so
what someone tries here is exactly what gets scored.
"""

LOGO = """<svg class="logo" width="48" height="48" viewBox="0 0 48 48" role="img" aria-label="Ekam">
  <defs>
    <linearGradient id="clay" x1="0.1" y1="0" x2="0.9" y2="1">
      <stop offset="0" stop-color="#e7926c"/>
      <stop offset="0.55" stop-color="#d07450"/>
      <stop offset="1" stop-color="#b1502d"/>
    </linearGradient>
  </defs>
  <rect x="1.5" y="1.5" width="45" height="45" rx="16" fill="url(#clay)"/>
  <rect x="5.5" y="5.5" width="37" height="37" rx="12.5" fill="#ffffff" opacity="0.13"/>
  <path d="M15 19.5c0-2.5 2-4.5 4.5-4.5h9c2.5 0 4.5 2 4.5 4.5v6.5c0 2.5-2 4.5-4.5 4.5h-6.2l-4.1 3.3c-.6.5-1.4 0-1.4-.7v-2.9c-1.1-.6-1.8-1.8-1.8-3.2z"
        fill="#fff8f2" opacity="0.96"/>
  <circle cx="19.5" cy="22.8" r="1.7" fill="#c2694a"/>
  <circle cx="24" cy="22.8" r="1.7" fill="#c2694a"/>
  <circle cx="28.5" cy="22.8" r="1.7" fill="#c2694a"/>
</svg>"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Ekam - ask the store database</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48'%3E%3Crect width='48' height='48' rx='16' fill='%23c2694a'/%3E%3Ccircle cx='19' cy='23' r='2' fill='%23fff8f2'/%3E%3Ccircle cx='24' cy='23' r='2' fill='%23fff8f2'/%3E%3Ccircle cx='29' cy='23' r='2' fill='%23fff8f2'/%3E%3C/svg%3E">
<style>
  :root {
    --cream: #f4ece2;
    --cream-deep: #ece0d2;
    --ink: #33261f;
    --muted: #8d7a6c;
    --clay: #c2694a;
    --clay-deep: #a44e30;
    --clay-light: #e7926c;
    --clay-soft: #f2d8c9;
    --sage: #7d9a72;
    --lift: 10px 10px 24px rgba(163, 126, 104, 0.28), -8px -8px 20px rgba(255, 255, 255, 0.92);
    --lift-sm: 6px 6px 14px rgba(163, 126, 104, 0.22), -5px -5px 12px rgba(255, 255, 255, 0.9);
    --press: inset 4px 4px 10px rgba(163, 126, 104, 0.28), inset -4px -4px 10px rgba(255, 255, 255, 0.85);
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  html, body { margin: 0; padding: 0; }
  body {
    background:
      radial-gradient(120% 80% at 15% -10%, #fbf5ee 0%, rgba(251,245,238,0) 60%),
      radial-gradient(100% 70% at 110% 0%, #f7ded0 0%, rgba(247,222,208,0) 55%),
      var(--cream);
    color: var(--ink);
    font: 17px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, Helvetica, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    padding: 26px 18px 44px;
    min-height: 100vh;
  }
  .wrap { max-width: 620px; margin: 0 auto; }
  header { margin-bottom: 20px; }
  .mark { display: flex; align-items: center; gap: 13px; }
  .logo { filter: drop-shadow(4px 6px 10px rgba(163, 110, 84, 0.34)); flex: 0 0 auto; }
  h1 { font-size: 31px; line-height: 1; letter-spacing: -0.025em; margin: 0; font-weight: 800; }
  .tagline { color: var(--muted); font-size: 14px; margin: 3px 0 0; letter-spacing: 0.01em; }
  .sub { color: #6f5f54; font-size: 16px; margin: 16px 0 0; max-width: 34ch; }
  .status {
    display: inline-flex; align-items: center; gap: 9px;
    background: var(--cream); color: var(--clay-deep);
    border-radius: 999px; padding: 9px 16px; font-size: 14px; font-weight: 700;
    margin-top: 16px; box-shadow: var(--press);
  }
  .status .pip { width: 9px; height: 9px; border-radius: 50%; background: var(--clay);
                 box-shadow: 0 0 0 4px rgba(194, 105, 74, 0.18); }
  .status.ready { color: #4f6a48; }
  .status.ready .pip { background: var(--sage); box-shadow: 0 0 0 4px rgba(125, 154, 114, 0.2); }
  .status.bad { color: #9a3320; }
  .status.bad .pip { background: #c0392b; box-shadow: 0 0 0 4px rgba(192, 57, 43, 0.18); }
  .thread { display: flex; flex-direction: column; gap: 14px; margin: 26px 0 8px; }
  .msg { max-width: 92%; padding: 16px 18px; border-radius: 24px; font-size: 17px; }
  .msg.q {
    align-self: flex-end; color: #fff8f3; border-bottom-right-radius: 10px;
    background: linear-gradient(145deg, var(--clay-light), var(--clay-deep));
    box-shadow: 8px 10px 22px rgba(163, 90, 62, 0.34), inset 1px 1px 0 rgba(255,255,255,0.35);
  }
  .msg.a {
    align-self: flex-start; background: var(--cream); border-bottom-left-radius: 10px;
    box-shadow: var(--lift);
  }
  .msg.a.handoff { background: #fbf1e2; }
  .tag { display: inline-block; font-size: 12.5px; font-weight: 800; letter-spacing: 0.04em;
         text-transform: uppercase; color: var(--clay-deep); background: rgba(194, 105, 74, 0.14);
         border-radius: 999px; padding: 5px 11px; margin-bottom: 9px; }
  .meta { font-size: 12.5px; color: var(--muted); margin-top: 9px; }
  .chips { display: flex; flex-wrap: wrap; gap: 9px; margin: 10px 0 20px; }
  .chip {
    background: var(--cream); color: var(--clay-deep); border: 0; border-radius: 999px;
    padding: 11px 15px; font-size: 15px; font-weight: 700; cursor: pointer;
    box-shadow: var(--lift-sm);
  }
  .chip:active { box-shadow: var(--press); }
  form.ask { display: flex; gap: 12px; align-items: flex-end; }
  textarea {
    flex: 1; min-height: 68px; max-height: 150px; resize: none; border: 0; border-radius: 22px;
    padding: 18px 19px; font: inherit; color: var(--ink); background: var(--cream);
    box-shadow: var(--press); outline: none;
  }
  textarea::placeholder { color: #b7a396; }
  button.send {
    border: 0; border-radius: 22px; color: #fff8f3; font: inherit; font-weight: 800;
    padding: 18px 21px; cursor: pointer;
    background: linear-gradient(145deg, var(--clay-light), var(--clay-deep));
    box-shadow: 8px 10px 22px rgba(163, 90, 62, 0.34), inset 1px 1px 0 rgba(255,255,255,0.35);
  }
  button.send:active { transform: translateY(1px); }
  button.send[disabled] { opacity: 0.45; box-shadow: none; }
  details { margin-top: 30px; }
  summary { cursor: pointer; color: var(--muted); font-size: 15px; font-weight: 700; list-style: none; }
  summary::-webkit-details-marker { display: none; }
  summary::after { content: " +"; color: var(--clay); }
  details[open] summary::after { content: " -"; }
  .dbrow { display: flex; gap: 10px; margin-top: 14px; }
  .dbrow input {
    flex: 1; border: 0; border-radius: 18px; padding: 15px 17px; font: inherit; font-size: 15px;
    background: var(--cream); box-shadow: var(--press); outline: none; color: var(--ink);
  }
  .dbrow button { border: 0; border-radius: 18px; background: var(--clay-soft); color: var(--clay-deep);
                  font: inherit; font-weight: 800; padding: 15px 17px; cursor: pointer;
                  box-shadow: var(--lift-sm); }
  .hint { color: var(--muted); font-size: 13.5px; margin: 12px 0 0; }
  footer { color: var(--muted); font-size: 13px; margin-top: 38px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="mark">
      __LOGO__
      <div>
        <h1>Ekam</h1>
        <p class="tagline">ask the store database</p>
      </div>
    </div>
    <p class="sub">Answers come from the rows themselves, and a person takes over when the data
      cannot answer.</p>
    <div class="status" id="status"><span class="pip"></span><span id="statusText">Connecting to the practice database...</span></div>
  </header>

  <div class="thread" id="thread"></div>

  <div class="chips" id="chips">
    <button class="chip" data-q="What is the price of the Aurelia sofa 3 seater?">Aurelia 3-seater price</button>
    <button class="chip" data-q="Show me your cheapest sofa">Cheapest sofa</button>
    <button class="chip" data-q="What time does the Koramangala store open and close?">Koramangala hours</button>
    <button class="chip" data-q="What is your return policy?">Return policy</button>
  </div>

  <form class="ask" id="ask">
    <textarea id="box" rows="1" placeholder="Ask about prices, stores, orders..." autocomplete="off"></textarea>
    <button class="send" id="send" type="submit">Ask</button>
  </form>

  <details>
    <summary>Use a different database</summary>
    <div class="dbrow">
      <input id="dburl" placeholder="postgresql://user:pass@host:5432/db">
      <button id="connect" type="button">Connect</button>
    </div>
    <p class="hint">The practice database is loaded already. Paste a Postgres URL only if you want
      to try your own tables.</p>
  </details>

  <footer>Ekam reads the schema, writes one read-only query, and answers in a sentence.</footer>
</div>

<script>
  var sourceId = null;
  var sessionId = "s" + Math.random().toString(36).slice(2, 10);
  var thread = document.getElementById("thread");
  var statusEl = document.getElementById("status");
  var statusText = document.getElementById("statusText");
  var box = document.getElementById("box");
  var send = document.getElementById("send");

  function setStatus(text, kind) {
    statusText.textContent = text;
    statusEl.className = "status" + (kind ? " " + kind : "");
  }

  function bubble(kind, text, opts) {
    var el = document.createElement("div");
    el.className = "msg " + kind + (opts && opts.handoff ? " handoff" : "");
    if (opts && opts.tag) {
      var tag = document.createElement("div");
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
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    return el;
  }

  function connect(dbUrl) {
    setStatus("Connecting...", "");
    return fetch("/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ db_url: dbUrl || "" })
    }).then(function (r) { return r.json(); }).then(function (data) {
      if (!data.source_id) { throw new Error(data.error || "connect failed"); }
      sourceId = data.source_id;
      setStatus("Practice database ready", "ready");
      return sourceId;
    }).catch(function (err) {
      sourceId = null;
      setStatus("Could not connect: " + err.message, "bad");
      throw err;
    });
  }

  function ask(question) {
    if (!question || !sourceId) { return; }
    bubble("q", question);
    var pending = bubble("a", "Thinking...");
    send.disabled = true;
    fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_id: sourceId, session_id: sessionId, message: question })
    }).then(function (r) { return r.json(); }).then(function (data) {
      pending.remove();
      var seconds = data.latency_ms >= 200 ? (data.latency_ms / 1000).toFixed(1) + "s" : null;
      var meta = [];
      if (seconds) { meta.push("answered in " + seconds); }
      if (data.provider) { meta.push(data.provider); }
      if (data.handoff) {
        bubble("a", data.answer, { handoff: true, tag: "Passed to a person", meta: meta.join(" - ") });
      } else {
        bubble("a", data.answer, { meta: meta.join(" - ") });
      }
    }).catch(function (err) {
      pending.remove();
      bubble("a", "Something went wrong: " + err.message, { handoff: true });
    }).then(function () { send.disabled = false; box.focus(); });
  }

  document.getElementById("ask").addEventListener("submit", function (event) {
    event.preventDefault();
    var question = box.value.trim();
    box.value = "";
    ask(question);
  });

  box.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      document.getElementById("ask").dispatchEvent(new Event("submit"));
    }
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
    thread.innerHTML = "";
    connect(url).then(function () { setStatus("Connected to your database", "ready"); });
  });

  connect("").then(function () {
    var prefill = new URLSearchParams(location.search).get("q");
    if (prefill) { box.value = prefill; ask(prefill); }
  });
</script>
</body>
</html>
"""

PAGE = PAGE.replace("__LOGO__", LOGO)
