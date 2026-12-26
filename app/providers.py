"""Model providers behind one interface.

Swapping provider is a settings change, never a code change:
    LLM_PROVIDER=groq LLM_MODEL=... LLM_API_KEY=...
Every provider speaks `complete(system, user) -> text`.
"""
import concurrent.futures
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import config


# Cloudflare in front of some providers rejects urllib's default user agent with a
# 403 and error code 1010, so every request identifies itself like a normal client.
USER_AGENT = "ekam-dbqa/1.0 (+https://github.com/) python-urllib"


class ProviderError(RuntimeError):
    pass


class QuotaError(ProviderError):
    """The provider answered 429. Another provider should take the question."""
    kind = "quota"


class DailyQuotaError(QuotaError):
    """Daily or monthly allowance spent. Will not clear today, so do not wait for it."""
    kind = "daily_quota"


class RateLimitError(QuotaError):
    """Per-minute limit. Clears in seconds, so a short wait is worth one retry."""
    kind = "rate_limit"


def _retry_after_seconds(headers, detail=""):
    """Retry-After, or the "try again in 6s" the provider puts in the body."""
    value = None
    if headers:
        value = headers.get("Retry-After") or headers.get("retry-after")
    if value:
        try:
            return float(value)
        except (TypeError, ValueError):
            pass
    match = re.search(r"try again in ([0-9.]+)\s*s", detail or "", re.IGNORECASE)
    return float(match.group(1)) if match else 0.0


def worth_waiting(retry_after_seconds):
    """A per-minute limit is worth one retry only if it clears inside the wait budget.

    Groq's RPM message says "try again in 6s"; waiting 6s for the primary is slower than
    letting the next provider answer, so past the budget we switch immediately instead.
    """
    return 0 < retry_after_seconds <= config.LLM_RATE_LIMIT_WAIT


def classify_429(headers, detail=""):
    """Daily/monthly exhaustion versus a per-minute limit.

    The distinction decides whether a caller waits or switches provider immediately:
    a spent day will not refill in seconds, so waiting on it only adds latency.
    """
    lowered = (detail or "").lower()
    normalised = {str(k).lower(): str(v) for k, v in (headers or {}).items()}

    for token in ("per day", "requests per day", "tokens per day", "(rpd)", "(tpd)",
                  "per month", "daily limit"):
        if token in lowered:
            return "daily"
    if any(k.startswith("x-ratelimit-reset-requests-day") or k.startswith("x-ratelimit-reset-tokens-day")
           for k in normalised):
        return "daily"
    for key in ("x-ratelimit-remaining-requests", "x-ratelimit-remaining-tokens"):
        remaining = normalised.get(key)
        if remaining is not None:
            try:
                if float(remaining) <= 0:
                    return "daily"
            except ValueError:
                pass
    if _retry_after_seconds(headers, detail) > 30:
        return "daily"
    return "minute"


_THROTTLE_LOCK = threading.Lock()
_LAST_CALL = [0.0]


def _throttle():
    """Keep calls under LLM_RPM by spacing them out."""
    if config.LLM_RPM <= 0:
        return
    interval = 60.0 / config.LLM_RPM
    with _THROTTLE_LOCK:
        wait = interval - (time.time() - _LAST_CALL[0])
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL[0] = time.time()


class Provider:
    name = "base"

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        raise NotImplementedError


class OpenAICompatProvider(Provider):
    """Any /chat/completions endpoint: Groq, OpenRouter, Together, vLLM, OpenAI."""

    def __init__(self, base_url, model, api_key, name=None, extra_headers=None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.name = name or base_url
        self.extra_headers = extra_headers or {}

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        body = {
            "model": self.model,
            "temperature": temperature,
            "max_tokens": max_tokens or config.LLM_MAX_TOKENS,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if config.LLM_REASONING_EFFORT:
            # gpt-oss models reason before answering; the budget is shared with the answer.
            body["reasoning_effort"] = config.LLM_REASONING_EFFORT
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer %s" % self.api_key,
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        headers.update(self.extra_headers)
        raw = _post_json(self.base_url + "/chat/completions", body, headers)
        try:
            message = raw["choices"][0]["message"]
        except (KeyError, IndexError) as exc:
            raise ProviderError("unexpected completion shape: %s" % exc)
        content = message.get("content") or ""
        if not content.strip():
            finish = raw["choices"][0].get("finish_reason")
            used = (raw.get("usage") or {}).get("completion_tokens")
            raise ProviderError("empty completion (finish_reason=%s, completion_tokens=%s); "
                                "raise LLM_MAX_TOKENS" % (finish, used))
        return content


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, model, api_key):
        self.model = model
        self.api_key = api_key

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        url = ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s"
               % (self.model, self.api_key))
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens or config.LLM_MAX_TOKENS,
            },
        }
        raw = _post_json(url, body, {"Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            parts = raw["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError) as exc:
            raise ProviderError("unexpected gemini shape: %s" % exc)


class MockProvider(Provider):
    """No network. Used by the tests and by anyone who runs without a key."""

    name = "mock"

    def __init__(self, reply=None):
        self.reply = reply

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        if self.reply is not None:
            return self.reply
        return json.dumps({"sql": "", "reasoning": "mock provider: no model configured"})


def _post_json(url, body, headers, attempts=None):
    attempts = attempts or (config.LLM_RETRIES + 1)
    payload = json.dumps(body).encode("utf-8")
    last = None
    for attempt in range(attempts):
        _throttle()
        request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=config.LLM_TIMEOUT) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            last = ProviderError("HTTP %s from model provider: %s" % (exc.code, detail))
            if exc.code == 429:
                window = classify_429(exc.headers, detail)
                where = url.split("/v1")[0]
                if window == "daily":
                    # The allowance is spent for the day. Waiting cannot help.
                    raise DailyQuotaError("daily quota exhausted at %s: %s" % (where, detail[:160]))
                retry_after = _retry_after_seconds(exc.headers, detail)
                if attempt == 0 and worth_waiting(retry_after):
                    time.sleep(retry_after)
                    continue
                raise RateLimitError("rate limited at %s (resets in %.0fs): %s"
                                     % (where, retry_after, detail[:140]))
            if exc.code in (500, 502, 503, 504) and attempt < attempts - 1:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    wait = float(retry_after) if retry_after else 0.0
                except (TypeError, ValueError):
                    wait = 0.0
                time.sleep(max(wait, min(5 * (attempt + 1), 20)))
                continue
            raise last
        except urllib.error.URLError as exc:
            last = ProviderError("model provider unreachable: %s" % exc.reason)
            if attempt < attempts - 1:
                time.sleep(min(2 ** attempt, 8))
                continue
            raise last
    raise last or ProviderError("model provider failed")


class ChainProvider(Provider):
    """Tries providers in order, and hedges when the first one is slow.

    Behaviour:
      - daily/monthly quota spent  -> switch to the next provider immediately, no wait
      - per-minute rate limit      -> one short wait (LLM_RATE_LIMIT_WAIT), then switch
      - primary still working after LLM_HEDGE_WINDOW seconds -> start the next provider in
        parallel and take whichever answers first, discarding the loser
      - every provider failed      -> raise, and the caller falls back to the keyword planner

    `name` reports the provider that actually answered, and `last_reason` says why it was
    not the primary, so a response never claims the primary served it.
    """

    def __init__(self, members, hedge_window=None):
        self.members = [(name, provider) for name, provider in members if provider is not None]
        self.hedge_window = config.LLM_HEDGE_WINDOW if hedge_window is None else hedge_window
        self.last_used = None
        self.last_reason = None
        self.attempts = []

    @property
    def name(self):
        return self.last_used or ("chain(%s)" % ",".join(n for n, _ in self.members))

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        started = time.time()
        self.attempts = []
        self.last_reason = None
        members = list(self.members)
        if not members:
            raise ProviderError("no usable model provider is configured")

        if len(members) == 1:
            name, provider = members[0]
            try:
                text = provider.complete(system, user, temperature, max_tokens)
            except ProviderError as exc:
                self._note(name, exc, started)
                raise
            self.last_used = name
            self.attempts.append({"provider": name, "outcome": "answered", "at_ms": int((time.time() - started) * 1000)})
            return text

        pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(members))
        running = {}
        queued = members[1:]
        primary = members[0][0]
        primary_failure = None
        hedged = False
        try:
            running[pool.submit(members[0][1].complete, system, user, temperature, max_tokens)] = primary
            hedge_at = started + self.hedge_window
            while running or queued:
                if queued and not hedged and time.time() >= hedge_at:
                    hedged = True
                    for name, provider in queued:
                        running[pool.submit(provider.complete, system, user, temperature, max_tokens)] = name
                    queued = []
                timeout = None if hedged else max(0.0, hedge_at - time.time())
                done, _ = concurrent.futures.wait(list(running), timeout=timeout,
                                                  return_when=concurrent.futures.FIRST_COMPLETED)
                if not done:
                    continue
                for future in done:
                    name = running.pop(future)
                    try:
                        text = future.result()
                    except ProviderError as exc:
                        self._note(name, exc, started)
                        if name == primary:
                            primary_failure = exc
                        if queued:
                            # The primary has failed; there is nothing left to wait for,
                            # so start the next provider now rather than at the hedge window.
                            hedged = True
                            for next_name, next_provider in queued:
                                running[pool.submit(next_provider.complete, system, user,
                                                    temperature, max_tokens)] = next_name
                            queued = []
                        continue
                    if name == primary:
                        self.last_reason = None
                    elif primary_failure is not None:
                        self.last_reason = "switch:%s" % getattr(primary_failure, "kind", "error")
                    else:
                        self.last_reason = "hedged_slow"
                    self.last_used = name
                    self.attempts.append({"provider": name, "outcome": "answered",
                                          "at_ms": int((time.time() - started) * 1000)})
                    return text
        finally:
            pool.shutdown(wait=False)
        raise ProviderError("every provider failed: %s"
                            % "; ".join("%s: %s" % (a["provider"], a.get("error", "")) for a in self.attempts))

    def _note(self, name, exc, started):
        self.attempts.append({"provider": name, "outcome": "failed",
                              "kind": getattr(exc, "kind", "error"),
                              "error": str(exc)[:180], "at_ms": int((time.time() - started) * 1000)})


def _env(name, default=""):
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else default


def _spec(name):
    """Per-provider key/model, so a chain can hold several credentials at once."""
    upper = name.upper()
    key = _env("LLM_%s_API_KEY" % upper) or ""
    model = _env("LLM_%s_MODEL" % upper) or ""
    base = _env("LLM_%s_BASE_URL" % upper) or ""
    if not key and name == config.LLM_PROVIDER:
        key = config.LLM_API_KEY
    if not model and name == config.LLM_PROVIDER:
        model = config.LLM_MODEL
    if not base and name == config.LLM_PROVIDER:
        base = config.LLM_BASE_URL
    return key, model, base


def _one(name):
    """Construct a single provider, or None when it has no credentials."""
    key, model, base = _spec(name)
    if name == "mock":
        return MockProvider()
    if not key or not model:
        return None
    if name == "groq":
        return OpenAICompatProvider("https://api.groq.com/openai/v1", model, key, "groq")
    if name == "meta":
        return OpenAICompatProvider(base or "https://api.meta.ai/v1", model, key, "meta")
    if name == "openrouter":
        return OpenAICompatProvider("https://openrouter.ai/api/v1", model, key, "openrouter",
                                    {"HTTP-Referer": "https://github.com/", "X-Title": "ekam-dbqa"})
    if name == "gemini":
        return GeminiProvider(model, key)
    if name == "openai":
        return OpenAICompatProvider(base or "https://api.openai.com/v1", model, key, "openai")
    raise ProviderError("unknown provider %r" % name)


def build_chain(names=None):
    """Build the configured fallback chain. Raises only if nothing is usable."""
    names = names or config.provider_names()
    members = []
    for name in names:
        try:
            provider = _one(name)
        except ProviderError:
            provider = None
        if provider is not None:
            members.append((name, provider))
    if not members:
        raise ProviderError("no provider has both a key and a model: %s" % ", ".join(names))
    if len(members) == 1:
        return members[0][1]
    return ChainProvider(members)


def build(provider=None, model=None, api_key=None):
    """Construct the configured provider. Raises ProviderError if unusable."""
    provider = (provider or config.LLM_PROVIDER or "mock").lower()
    model = model or config.LLM_MODEL
    api_key = api_key or config.LLM_API_KEY

    if provider == "mock":
        return MockProvider()
    if not api_key:
        raise ProviderError("LLM_API_KEY is not set for provider %r" % provider)
    if not model:
        raise ProviderError("LLM_MODEL is not set for provider %r" % provider)

    if provider == "groq":
        return OpenAICompatProvider("https://api.groq.com/openai/v1", model, api_key, "groq")
    if provider == "openrouter":
        return OpenAICompatProvider("https://openrouter.ai/api/v1", model, api_key, "openrouter",
                                    {"HTTP-Referer": "https://github.com/", "X-Title": "ekam-dbqa"})
    if provider == "gemini":
        return GeminiProvider(model, api_key)
    if provider == "openai":
        base = config.LLM_BASE_URL or "https://api.openai.com/v1"
        return OpenAICompatProvider(base, model, api_key, "openai")
    raise ProviderError("unknown LLM_PROVIDER %r" % provider)


def describe():
    chain = []
    for name in config.provider_names():
        key, model, _ = _spec(name)
        chain.append({"provider": name, "model": model, "key_present": bool(key)})
    return {"provider": config.LLM_PROVIDER, "model": config.LLM_MODEL,
            "key_present": bool(config.LLM_API_KEY), "chain": chain}
