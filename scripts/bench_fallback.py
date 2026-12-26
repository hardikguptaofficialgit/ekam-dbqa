"""Measure the fallback paths. Numbers, not adjectives.

    python3 scripts/bench_fallback.py

Uses stand-in providers, so it needs no keys and makes no network calls. What it measures is
the chain's own behaviour: how long a switch costs on a spent daily quota, on a per-minute
limit, and how often the hedge fires when the primary is slow.
"""
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config, providers  # noqa: E402

RUNS = 20


class DailyQuota(providers.Provider):
    name = "groq"

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        raise providers.DailyQuotaError("daily quota exhausted")


class PerMinuteLimit(providers.Provider):
    name = "groq"

    def __init__(self, wait):
        self.wait = wait

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        time.sleep(self.wait)
        raise providers.RateLimitError("rate limited")


class Slow(providers.Provider):
    name = "groq"

    def __init__(self, delay):
        self.delay = delay

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        time.sleep(self.delay)
        return "primary"


class Good(providers.Provider):
    name = "meta"

    def __init__(self, delay=0.0):
        self.delay = delay
        self.calls = 0

    def complete(self, system, user, temperature=0.0, max_tokens=None):
        self.calls += 1
        time.sleep(self.delay)
        return "secondary"


def time_chain(chain, runs=RUNS):
    samples = []
    for _ in range(runs):
        started = time.time()
        chain.complete("sys", "user")
        samples.append((time.time() - started) * 1000)
    return samples


def report(label, samples, extra=""):
    ordered = sorted(samples)
    p95 = ordered[max(0, int(len(ordered) * 0.95) - 1)]
    print("%-34s median %6.1f ms   p95 %6.1f ms   %s"
          % (label, statistics.median(samples), p95, extra))


def main():
    print("hedge window %.2fs, rate-limit wait %.2fs, %d runs each\n"
          % (config.LLM_HEDGE_WINDOW, config.LLM_RATE_LIMIT_WAIT, RUNS))

    daily = providers.ChainProvider([("groq", DailyQuota()), ("meta", Good())])
    samples = time_chain(daily)
    report("daily quota spent -> switch", samples, "reason=%s" % daily.last_reason)

    minute = providers.ChainProvider([("groq", PerMinuteLimit(0.0)), ("meta", Good())])
    samples = time_chain(minute)
    report("per-minute, 6s reset -> switch", samples, "reason=%s" % minute.last_reason)

    short = providers.ChainProvider([("groq", PerMinuteLimit(1.0)), ("meta", Good())])
    samples = time_chain(short, runs=5)
    report("per-minute, 1s reset -> wait", samples, "reason=%s" % short.last_reason)

    slow = providers.ChainProvider([("groq", Slow(3.0)), ("meta", Good())])
    samples = time_chain(slow)
    report("slow primary (3.0s) -> hedge", samples, "reason=%s" % slow.last_reason)

    fast = providers.ChainProvider([("groq", Slow(0.05)), ("meta", Good())])
    samples = time_chain(fast)
    report("fast primary -> no hedge", samples, "reason=%s" % fast.last_reason)

    hedges, no_hedges, latencies = 0, 0, []
    for index in range(RUNS):
        primary = Slow(3.0 if index % 2 == 0 else 0.05)
        secondary = Good()
        chain = providers.ChainProvider([("groq", primary), ("meta", secondary)])
        started = time.time()
        chain.complete("sys", "user")
        latencies.append((time.time() - started) * 1000)
        if chain.last_reason == "hedged_slow":
            hedges += 1
        elif chain.last_reason is None:
            no_hedges += 1
    print("\nhedge fired on %d/%d calls whose primary was slow; the other %d were fast and"
          " correctly did not hedge" % (hedges, RUNS // 2, no_hedges))
    report("mixed workload", latencies)


if __name__ == "__main__":
    main()
