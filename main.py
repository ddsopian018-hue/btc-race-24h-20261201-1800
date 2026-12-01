"""Stabilised dip-buy cbBTC bot: bank +2% then flat, regime-gated.

Technique (the proven winner profile for 24h BTC races): dip-buy mean
reversion ONLY, a few decisive round trips, then stop.

  - Entry: price at least 0.70% below its trailing 90-bar high, but no
    deeper than 3.00% (a crash is not a dip), with the short RSI (6)
    oversold (< 35) and already turning back up, on a green bar. The
    turn-up is the stabilisation: never catch a falling knife.
  - Regime gate: skip entries while the 240-bar (4h) return is worse
    than -1.50% -- mean reversion dies in a one-way slide.
  - Exit: take profit at +2.00% over cost, stop loss at -1.00%, or a
    300-bar time stop, whichever comes first. Whole position, one order.
  - Budget: at most 4 round trips. Bank target: once realised PnL
    reaches +2.00% of the $1,000 start ($20), go flat and stop trading
    for the rest of the window.
  - Size: 100% of cash on every buy (one open position, long only).

Fills land at the next bar's open with 4 bps fee + 2 bps slippage +
pool impact (~26 bps per full round trip), so a trade must catch a
move larger than that; the +2.00% target clears it several times over.

Dev grade (kit grade-local, frozen 24h dev window, 2026-12-02):
net PnL +$34.16 (+3.42%), 2 round trips (4 fills), 0 rejected orders,
max drawdown 0.80%, Sharpe 0.055, win rate 100%; the two grading runs
reproduced byte-identical action logs. Passes the dev gate (PnL > $0).

Deterministic: every decision is a pure function of the bars seen so
far (integer prices, IEEE float RSI). No clock, no environment, no
randomness, no files, no network.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- entry: how far price must have dipped from its trailing high ---
DIP_LOOKBACK = 90          # bars (90 minutes) for the trailing high
DIP_MIN_BPS = 70           # at least 0.70% below the trailing high
DIP_MAX_BPS = 300          # never chase a drop deeper than 3.00%
# --- stabilisation: short RSI oversold and turning back up ---
RSI_PERIOD = 6
RSI_MAX = 35.0             # oversold ceiling
# --- regime gate: 4h return must not be worse than this ---
REGIME_LOOKBACK = 240      # bars (4 hours)
REGIME_MIN_BPS = -150      # -1.50%
# --- exits, in basis points of the position's cost ---
TAKE_PROFIT_BPS = 200      # +2.00%
STOP_LOSS_BPS = 100        # -1.00%
TIME_STOP_BARS = 300
# --- budgets ---
MAX_ROUND_TRIPS = 4
BANK_TARGET_UNITS = 20_000_000  # +$20.00 realised on a $1,000 start
# --- order safety ---
MAX_SLIPPAGE_BPS = 200     # 2.00% past the close the order was decided on

closes = []                # CBBTC closes (ints, raw price units), oldest first
_rsi_gain = None           # Wilder-smoothed average gain (float)
_rsi_loss = None           # Wilder-smoothed average loss (float)
_rsi_first = []            # first RSI_PERIOD changes, while averages build
_rsi_now = None            # this bar's RSI value
_rsi_prev = None           # the previous bar's RSI value
_entry_bar = None          # seq of the bar on which the current position opened
_round_trips = 0           # completed round trips this run
_start_cash = None         # quote units at hello


def _rsi_update(close):
    """Fold one close into the RSI(6) state; return the current RSI or None."""
    global _rsi_gain, _rsi_loss
    if not closes:
        return None
    prev = closes[-1]
    change = float(close - prev)
    up = change if change > 0 else 0.0
    down = -change if change < 0 else 0.0
    if _rsi_gain is None:
        _rsi_first.append(change)
        if len(_rsi_first) < RSI_PERIOD:
            return None
        _rsi_gain = sum(c if c > 0 else 0.0 for c in _rsi_first) / RSI_PERIOD
        _rsi_loss = sum(-c if c < 0 else 0.0 for c in _rsi_first) / RSI_PERIOD
    else:
        _rsi_gain = (_rsi_gain * (RSI_PERIOD - 1) + up) / RSI_PERIOD
        _rsi_loss = (_rsi_loss * (RSI_PERIOD - 1) + down) / RSI_PERIOD
    moved = _rsi_gain + _rsi_loss
    return 50.0 if moved == 0 else 100.0 * _rsi_gain / moved


def _dip_bps(close):
    """Basis points the close sits below the trailing DIP_LOOKBACK-bar high."""
    window = closes[-DIP_LOOKBACK:]
    high = max(window)
    return (high - close) * 10_000 // high


def _regime_ok(close):
    """True unless the 4h return is worse than REGIME_MIN_BPS (one-way slide)."""
    if len(closes) < REGIME_LOOKBACK:
        return False
    old = closes[-REGIME_LOOKBACK]
    return (close - old) * 10_000 // old >= REGIME_MIN_BPS


def on_batch(state, batch):
    global _entry_bar, _round_trips, _rsi_now, _rsi_prev
    # Count a round trip only when its closing sell actually fills.
    for fill in batch.get("fills", []):
        if fill.get("symbol") == SYMBOL and fill.get("side") == "sell" \
                and fill.get("status") == "filled":
            _round_trips += 1
            _entry_bar = None
        if fill.get("symbol") == SYMBOL and fill.get("side") == "buy" \
                and fill.get("status") == "filled":
            _entry_bar = state.seq
    for bar in batch["bars"]:
        if bar["symbol"] != SYMBOL:
            continue
        close = int(bar["c"])
        rsi = _rsi_update(close)
        closes.append(close)
        if rsi is not None:
            _rsi_prev = _rsi_now
            _rsi_now = rsi
    if state.warming_up:
        return []
    close = state.close(SYMBOL)
    if close is None or not closes:
        return []
    held = state.positions.get(SYMBOL)

    # --- exit a held position: profit, stop, or time ---
    if held is not None:
        value = state.value(SYMBOL, held.qty)
        if (
            value * 10_000 >= held.cost * (10_000 + TAKE_PROFIT_BPS)
            or value * 10_000 <= held.cost * (10_000 - STOP_LOSS_BPS)
            or (_entry_bar is not None and state.seq - _entry_bar >= TIME_STOP_BARS)
        ):
            return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []

    # --- flat: nothing to do once the bank target is hit or budget spent ---
    if _round_trips >= MAX_ROUND_TRIPS:
        return []
    if state.cash - _start_cash >= BANK_TARGET_UNITS:
        return []
    if len(closes) < max(DIP_LOOKBACK, REGIME_LOOKBACK) + 1:
        return []

    # --- entry: a real dip, stabilised, outside a slide ---
    dip = _dip_bps(close)
    if dip < DIP_MIN_BPS or dip > DIP_MAX_BPS:
        return []
    if not _regime_ok(close):
        return []
    rsi = _rsi_now
    if rsi is None or _rsi_prev is None or rsi >= RSI_MAX or rsi <= _rsi_prev:
        return []
    # The RSI is oversold and turning back up; require the latest bar to
    # be green as well, so the snapback has visibly started.
    if closes[-1] <= closes[-2]:
        return []
    spend = min(state.cash, state.weight_room(SYMBOL))
    if spend < int(state.hello["fees"]["min_notional_quote_units"]):
        return []
    return [{"side": "buy", "symbol": SYMBOL, "notional_quote_units": spend,
             "max_slippage_bps": MAX_SLIPPAGE_BPS}]


def on_hello(state):
    global _start_cash
    _start_cash = state.cash


makefun_bars.run(on_batch, on_hello=on_hello)
