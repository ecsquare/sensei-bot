import pytest

from sensei import scheduler, watcher


def test_tick_fetches_only_if_due(monkeypatch):
    calls = []
    monkeypatch.setattr(watcher, "sync", lambda force=False: calls.append(force))
    scheduler.tick()
    assert calls == [False]  # never forced: the interval in Settings decides


def test_scheduler_survives_a_failing_tick(monkeypatch):
    ticks, sleeps = [], []

    def flaky():
        ticks.append(1)
        if len(ticks) == 1:
            raise RuntimeError("Supabase unreachable")

    def sleep(_):
        sleeps.append(1)
        if len(sleeps) == 2:
            raise KeyboardInterrupt  # stop the endless loop after two ticks

    monkeypatch.setattr(scheduler, "tick", flaky)
    monkeypatch.setattr(scheduler.time, "sleep", sleep)
    with pytest.raises(KeyboardInterrupt):
        scheduler.run_forever()
    assert len(ticks) == 2  # the failure didn't stop the next tick
