"""The page a person opens: ask the database a question and read the answer.

Deliberately one file and no build step. It talks to the same two endpoints the
grader uses (/connect and /chat), so what someone tries here is what gets scored.
Light, clay, no borders, big type, made for a 390-wide phone first.
"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Ekam - ask the store database</title>
<style>
  :root {
    --cream: #f7f1e8;
    --card: #fffdf9;
    --ink: #2c2420;
    --muted: #8a7a6d;
    --clay: #c2694a;
    --clay-deep: #a9512f;
    --clay-soft: #f0d9cd;
    --sage: #6f8f6a;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    background: var(--cream);
    color: var(--ink);
    font: 17px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, Helvetica, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    padding: 22px 18px 40px;
  }
  .wrap { max-width: 620px; margin: 0 auto; }
  header { margin-bottom: 18px; }
  .mark { display: flex; align-items: center; gap: 10px; }
  .dot { width: 30px; height: 30px; border-radius: 12px; background: var(--clay); }
  h1 { font-size: 30px; line-height: 1.1; letter-spacing: -0.02em; margin: 0; font-weight: 700; }
  .sub { color: var(--muted); font-size: 15px; margin: 10px 0 0; }
  .status {
    display: inline-flex; align-items: center; gap: 8px;
    background: var(--clay-soft); color: var(--clay-deep);
    border-radius: 999px; padding: 7px 14px; font-size: 14px; font-weight: 600;
    margin-top: 14px;
  }
  .status .pip { width: 8px; height: 8px; border-radius: 50%; background: var(--clay); }
  .status.ready { background: #e5ecdf; color: #4a6644; }
  .status.ready .pip { background: var(--sage); }
  .status.bad { background: #f6dcd6; color: #97331b; }
  .status.bad .pip { background: #c0392b; }
  .thread { display: flex; flex-direction: column; gap: 12px; margin: 22px 0 6px; }
  .msg { max-width: 92%; padding: 14px 16px; border-radius: 20px; font-size: 17px; }
  .msg.q { align-self: flex-end; background: var(--clay); color: #fff7f1; border-bottom-right-radius: 8px; }
  .msg.a { align-self: flex-start; background: var(--card); border-bottom-left-radius: 8px;
           box-shadow: 0 6px 18px rgba(120, 90, 70, 0.08); }
  .msg.a.handoff { background: #fbf3e6; }
  .tag { display: inline-block; font-size: 13px; font-weight: 700; letter-spacing: 0.02em;
         color: var(--clay-deep); background: var(--clay-soft); border-radius: 999px;
         padding: 4px 10px; margin-bottom: 8px; }
  .meta { font-size: 12.5px; color: var(--muted); margin-top: 8px; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 18px; }
  .chip {
    background: var(--card); color: var(--clay-deep); border: 0; border-radius: 999px;
    padding: 10px 14px; font-size: 15px; font-weight: 600; cursor: pointer;
    box-shadow: 0 4px 14px rgba(120, 90, 70, 0.07);
  }
  .chip:active { transform: scale(0.98); }
  form.ask { display: flex; gap: 10px; align-items: flex-end; }
  textarea {
    flex: 1; min-height: 66px; max-height: 140px; resize: none; border: 0; border-radius: 18px;
    padding: 16px 18px; font: inherit; color: var(--ink); background: var(--card);
    box-shadow: 0 6px 18px rgba(120, 90, 70, 0.08); outline: none;
  }
  textarea::placeholder { color: #b3a396; }
  button.send {
    border: 0; border-radius: 18px; background: var(--clay); color: #fff7f1;
    font: inherit; font-weight: 700; padding: 16px 20px; cursor: pointer;
    box-shadow: 0 8px 20px rgba(194, 105, 74, 0.28);
  }
  button.send[disabled] { opacity: 0.45; box-shadow: none; }
  details { margin-top: 26px; }
  summary { cursor: pointer; color: var(--muted); font-size: 15px; font-weight: 600; list-style: none; }
  summary::-webkit-details-marker { display: none; }
  .dbrow { display: flex; gap: 8px; margin-top: 12px; }
  .dbrow input {
    flex: 1; border: 0; border-radius: 16px; padding: 14px 16px; font: inherit; font-size: 15px;
    background: var(--card); box-shadow: 0 6px 18px rgba(120, 90, 70, 0.08); outline: none;
  }
  .dbrow button { border: 0; border-radius: 16px; background: var(--clay-soft); color: var(--clay-deep);
                  font: inherit; font-weight: 700; padding: 14px 16px; cursor: pointer; }
  .hint { color: var(--muted); font-size: 13.5px; margin: 10px 0 0; }
  footer { color: var(--muted); font-size: 13px; margin-top: 34px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="mark"><div class="dot"></div><h1>Ekam</h1></div>
    <p class="sub">Ask a store database a question. Answers come from its rows, and a person
      takes over when the data cannot answer.</p>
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
      var seconds = data.latency_ms ? (data.latency_ms / 1000).toFixed(1) + "s" : null;
      if (data.handoff) {
        bubble("a", data.answer, { handoff: true, tag: "Passed to a person",
                                   meta: seconds ? "answered in " + seconds : null });
      } else {
        bubble("a", data.answer, { meta: seconds ? "answered in " + seconds : null });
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
