"""All runtime settings in one place, read from the environment.

Nothing here is required except a database: the service degrades to a
keyword planner when no model key is set, so a grader can always call it.
"""
import os


def _env(name, default=None):
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else default


# --- model layer -----------------------------------------------------------
# provider order, tried left to right: groq, meta, openrouter, gemini, openai, mock
# LLM_PROVIDER stays as the primary for compatibility; LLM_PROVIDERS is the fallback chain.
LLM_PROVIDER = _env("LLM_PROVIDER", "mock").lower()
LLM_PROVIDERS = _env("LLM_PROVIDERS", "")
LLM_MODEL = _env("LLM_MODEL", "")
LLM_API_KEY = _env("LLM_API_KEY", "")
LLM_BASE_URL = _env("LLM_BASE_URL", "")          # only for provider=openai
LLM_TIMEOUT = float(_env("LLM_TIMEOUT", "45"))
LLM_MAX_TOKENS = int(_env("LLM_MAX_TOKENS", "1200"))
LLM_REASONING_EFFORT = _env("LLM_REASONING_EFFORT", "")   # gpt-oss: low | medium | high


def provider_names():
    """The ordered chain. Each name may carry its own key/model via LLM_<NAME>_*."""
    raw = LLM_PROVIDERS or LLM_PROVIDER or "mock"
    names = [n.strip().lower() for n in raw.split(",") if n.strip()]
    return names or ["mock"]
LLM_RETRIES = int(_env("LLM_RETRIES", "3"))
# Free tiers are request-per-minute limited (Groq free: 10 RPM). Pace calls client-side
# so a burst does not turn into a 429 storm mid-eval. 0 disables pacing.
LLM_RPM = int(_env("LLM_RPM", "0"))
# Hedge: if the primary has not answered within this many seconds, start the secondary
# in parallel and take whichever answers first. 0 disables hedging (strict queueing).
LLM_HEDGE_WINDOW = float(_env("LLM_HEDGE_WINDOW", "2.5"))
# A per-minute rate limit is worth waiting for, but only briefly.
LLM_RATE_LIMIT_WAIT = float(_env("LLM_RATE_LIMIT_WAIT", "1.5"))
PHRASE_WITH_MODEL = _env("PHRASE_WITH_MODEL", "0") == "1"

# --- database --------------------------------------------------------------
def _bundled_practice_db():
    """The practice dataset that ships with the image, so the page works with nothing pasted."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "demo", "practice.db")
    return path if os.path.exists(path) else ""


DEFAULT_DB_URL = _env("DEFAULT_DB_URL", "") or _bundled_practice_db()


def _bundled_video():
    """The demo video, served inline so a judge can click and watch it."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for relative in ("media/ekam-demo.mp4", "demo/ekam-demo.mp4"):
        path = os.path.join(root, relative)
        if os.path.exists(path):
            return path
    return ""


DEMO_VIDEO_PATH = _env("DEMO_VIDEO_PATH", "") or _bundled_video()
SQL_TIMEOUT_MS = int(_env("SQL_TIMEOUT_MS", "8000"))
MAX_ROWS = int(_env("MAX_ROWS", "200"))
SAMPLE_ROWS = int(_env("SAMPLE_ROWS", "2"))

# --- service ---------------------------------------------------------------
PORT = int(_env("PORT", "8000"))
HOST = _env("HOST", "0.0.0.0")
LOG_LEVEL = _env("LOG_LEVEL", "info")
