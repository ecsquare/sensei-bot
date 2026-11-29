"""In-process scheduler: once a minute, fetch new merges if the interval set in Settings is due.

It does not keep the Sprite awake. While the Sprite sleeps nothing runs; when it wakes,
the next tick catches up, because the last fetch time is kept in Supabase.
"""
import threading
import time

from . import watcher

TICK_SECONDS = 60


def tick():
    watcher.sync()  # no-op unless the configured interval has passed


def run_forever():
    while True:
        try:
            tick()
        except Exception as e:  # a failed tick must not kill the scheduler; sync() records fetch errors itself
            print(f"scheduler tick failed: {e}", flush=True)
        time.sleep(TICK_SECONDS)


def start():
    threading.Thread(target=run_forever, daemon=True, name="sensei-scheduler").start()
