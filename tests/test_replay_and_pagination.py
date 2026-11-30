from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from apexprime.engine import gemini_retry_policy
from apexprime.market import BinanceFutures, Candle

ROOT = Path(__file__).resolve().parents[1]


def make_candle(index: int) -> Candle:
    opened = datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(minutes=index)
    return Candle(
        open_time=opened,
        close_time=opened + timedelta(minutes=1) - timedelta(milliseconds=1),
        open=90000 + index, high=90010 + index, low=89990 + index,
        close=90005 + index, volume=10 + index, quote_volume=900000,
        trades=10, taker_buy_volume=5,
    )


def test_extended_history_paginates_without_exceeding_exchange_page_limit(monkeypatch):
    market = BinanceFutures()
    all_rows = [make_candle(i) for i in range(3200)]
    calls = []

    def fake_klines(symbol, interval, limit=100, start_time=None, end_time=None):
        calls.append((limit, end_time))
        matching = [c for c in all_rows if end_time is None or c.open_time <= end_time]
        return matching[-limit:]

    monkeypatch.setattr(market, "klines", fake_klines)
    reference = all_rows[-1].close_time + timedelta(seconds=1)
    result = market.historical_closed_klines_count("BTCUSDT", "1m", reference, 2000)

    assert len(result) == 2000
    assert result[0].open_time == all_rows[-2000].open_time
    assert result[-1].open_time == all_rows[-1].open_time
    assert len(calls) >= 2
    assert all(limit <= 1500 for limit, _ in calls)


def test_range_history_paginates_forward_without_duplicate_candles(monkeypatch):
    market = BinanceFutures()
    all_rows = [make_candle(i) for i in range(3100)]
    calls = []

    def fake_klines(symbol, interval, limit=100, start_time=None, end_time=None):
        calls.append(limit)
        matching = [c for c in all_rows
                    if (start_time is None or c.open_time >= start_time)
                    and (end_time is None or c.close_time <= end_time)]
        return matching[:limit]

    monkeypatch.setattr(market, "klines", fake_klines)
    result = market.klines_between("BTCUSDT", "1m", all_rows[0].open_time,
                                   all_rows[-1].close_time, max_candles=3000)
    assert len(result) == 3000
    assert len({c.open_time for c in result}) == 3000
    assert result[0].open_time == all_rows[0].open_time
    assert result[-1].open_time == all_rows[2999].open_time
    assert len(calls) >= 2 and all(limit <= 1500 for limit in calls)


def test_gemini_retry_policy_changes_when_openrouter_fallback_is_disabled():
    assert gemini_retry_policy(True) == (5, 120)
    assert gemini_retry_policy(False) == (15, 120)


def test_replay_and_theme_ui_are_present_and_cache_bumped():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    migration = (ROOT / "supabase" / "migrations" / "012_candle_replay_theme_gemini_retry.sql").read_text(encoding="utf-8")
    assert 'id="setting-theme"' in html
    assert 'id="setting-openrouter-fallback"' in html
    assert 'id="replay-candle-canvas"' in app
    assert "requestAnimationFrame(replayAnimationFrame)" in app
    assert 'id="download-text-chart-extended"' in html
    assert "trade_replay_candles" in migration
    assert "theme_mode" in migration
    assert "openrouter_fallback_enabled" in migration
    assert "apexprime-pwa-v9" in sw


def test_deep_export_requests_the_requested_candle_counts():
    engine = (ROOT / "apexprime" / "engine.py").read_text(encoding="utf-8")
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    for marker in ('"1D": 1000', '"4H": 2000', '"1H": 5000', '"15M": 10000', '"5M": 20000'):
        assert marker in engine
    assert "{ depth: 'extended' }" in app


def test_deepest_requested_export_window_paginates_exact_20000_rows(monkeypatch):
    market = BinanceFutures()
    all_rows = [make_candle(i) for i in range(20000)]
    calls = []

    def fake_klines(symbol, interval, limit=100, start_time=None, end_time=None):
        calls.append(limit)
        matching = [c for c in all_rows if end_time is None or c.open_time <= end_time]
        return matching[-limit:]

    monkeypatch.setattr(market, "klines", fake_klines)
    monkeypatch.setattr("apexprime.market.time.sleep", lambda *_args, **_kwargs: None)
    reference = all_rows[-1].close_time + timedelta(seconds=1)
    result = market.historical_closed_klines_count("BTCUSDT", "5m", reference, 20000)

    assert len(result) == 20000
    assert result[0].open_time == all_rows[0].open_time
    assert result[-1].open_time == all_rows[-1].open_time
    assert len({c.open_time for c in result}) == 20000
    assert len(calls) == 14
    assert all(1 <= limit <= 1500 for limit in calls)


def test_replay_canvas_only_resizes_when_physical_dimensions_change():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "if (canvas.width !== pixelWidth) canvas.width = pixelWidth;" in app
    assert "if (canvas.height !== pixelHeight) canvas.height = pixelHeight;" in app
    assert "state.candles.slice(firstIndex, visibleEnd)" in app
    assert "state.candles.slice(0, visibleEnd)" not in app
    assert "TP2 · SAÍDA" in app and "TP1 · 50%" in app and "ENTRADA" in app


def test_closed_trade_replay_includes_exit_minute_candle():
    from apexprime.engine import ApexEngine

    opened = datetime(2026, 11, 29, 10, 0, 31, tzinfo=timezone.utc)
    closed = datetime(2026, 11, 29, 10, 7, 22, tzinfo=timezone.utc)

    class FakeDB:
        def __init__(self):
            self.saved = []
        def select(self, table, filters, limit=1):
            assert table == "trades"
            return [{"id": "trade-1", "symbol": "BTCUSDT",
                     "opened_at": opened.isoformat(), "closed_at": closed.isoformat()}]
        def upsert(self, table, rows, on_conflict=None):
            self.saved.extend(rows)
            return rows

    class FakeMarket:
        def __init__(self):
            self.args = None
        def klines_between(self, symbol, interval, start, end, max_candles=50000):
            self.args = (symbol, interval, start, end, max_candles)
            return []

    engine = ApexEngine.__new__(ApexEngine)
    engine.db = FakeDB()
    engine.market = FakeMarket()
    result = engine.build_trade_replay("trade-1")

    assert engine.market.args[0:2] == ("BTCUSDT", "1m")
    assert engine.market.args[2] == datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    assert engine.market.args[3] == closed + timedelta(minutes=1)
    assert result["candles_saved"] == 0
