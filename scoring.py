"""Rank contracts by how FAST they are moving, using YOUR weights and filters, size them with YOUR
daily rules, and flag ("!") contracts that look likely to drift into the stop instead of the target.

Nothing here is a prediction or a recommendation: it is a transparent formula over the numbers
visible on your screen. Every weight and filter is editable in the app.
"""
import math
import statistics
import time
from collections import defaultdict, deque


DEFAULT_SETTINGS = {
    # ---- what counts as "best moving" (weights are relative, 0 disables) ----
    "w_live_momentum": 100,  # MAIN: % move of the contract over the last N seconds
    "w_responsiveness": 25,  # expected % gain per $1 stock move (delta / price)
    "w_volume": 10,          # traded volume (log scaled)
    "w_spread": 10,          # tighter bid/ask spread scores higher
    "w_pct_change": 5,       # day % change column (vs yesterday's close - slow signal)
    "w_vol_oi": 0,           # volume / open interest (unusual activity)
    "momentum_window_s": 15,
    "momentum_dir": "up",    # up = rising fastest (you're buying) | either = biggest move either way
    # ---- "!" warnings ----
    "tp_move_target": 1.00,  # a stock move of this many $ should be enough to reach your TP
    "lag_ratio": 0.5,        # warn if contract moved < this fraction of what delta says it should
    "warn_volume": 1000,     # warn below this volume
    "flag_penalty": 10,      # score points removed per warning (0 = warnings don't affect ranking)
    # ---- filters ----
    "side": "both",          # calls / puts / both
    "min_volume": 100,
    "max_spread_pct": 15.0,  # (ask-bid)/mid in %
    "min_premium": 0.10,
    "max_premium": 0.0,      # 0 = no limit
    "min_abs_delta": 0.15,   # ATM/OTM only: ~0.50 = at the money, lower = further OTM
    "max_abs_delta": 0.60,   # (delta filter only applies when a Delta column is visible)
    # ---- today's sizing ----
    "sizing_dollars": 1500.0,  # $ put into each trade: contracts = sizing $ / (ask x 100)
    "stop_pct": 15.0,          # stop loss as % of entry premium
    "tp_pct": 25.0,            # take profit as % of entry premium
    # ---- app ----
    "interval_s": 1.0,
    "ocr_scale": 2.0,
    "region": None,
}

FEATURES = ("live_momentum", "responsiveness", "volume", "spread", "pct_change", "vol_oi")


def entry_premium(c):
    """Market buy orders fill at the ask (falls back to last if no ask column is visible)."""
    return c.get("ask") or c.get("last")


def size_position(premium, s):
    """Number of contracts for one trade under today's sizing rule (1 contract = 100 shares)."""
    if not premium or premium <= 0:
        return 0, "no price"
    cost = premium * 100
    n = max(0, math.floor(s["sizing_dollars"] / cost))
    return n, f"${s['sizing_dollars']:,.0f} / ${cost:,.0f} per contract"


def exit_plan(c, s):
    """Stop / target prices from the market-order entry, plus what the spread costs on exit."""
    e = c.premium
    c.stop_price = round(e * (1 - s["stop_pct"] / 100), 2)
    c.tp_price = round(e * (1 + s["tp_pct"] / 100), 2)
    c.risk_dollars = (e - c.stop_price) * 100 * c.contracts
    c.reward_dollars = (c.tp_price - e) * 100 * c.contracts
    # a market sell fills at the bid: right after buying at the ask you are already down this much
    bid = c.get("bid")
    c.exit_spread_pct = (e - bid) / e * 100 if bid is not None and e else None
    # warn when the spread alone uses up a third or more of the stop distance
    c.spread_warn = c.exit_spread_pct is not None and c.exit_spread_pct >= s["stop_pct"] / 3


class Ranker:
    def __init__(self):
        self.history = defaultdict(lambda: deque(maxlen=600))  # key -> (t, price)
        self.und_history = deque(maxlen=600)                   # (t, stock price)

    def _key(self, c):
        return (c.side, c.get("strike"))

    @staticmethod
    def _oldest_in_window(hist, now, win):
        return next((p for t, p in hist if now - t <= win), None)

    def rank(self, contracts, s, underlying=None):
        now = time.time()
        win = s["momentum_window_s"]
        und_move = None
        if underlying:
            self.und_history.append((now, underlying))
            old_und = self._oldest_in_window(self.und_history, now, win)
            if old_und:
                und_move = underlying - old_und

        pool = []
        for c in contracts:
            prem = entry_premium(c)
            c.premium = prem or 0
            # midpoint moves on every tick; "Last" can sit stale between trades
            b, a = c.get("bid"), c.get("ask")
            mark = (b + a) / 2 if (b and a and a >= b) else (c.get("last") or prem)
            if mark and c.get("strike") is not None:
                self.history[self._key(c)].append((now, mark))
            # ---- filters ----
            if s["side"] == "calls" and c.side == "put":
                continue
            if s["side"] == "puts" and c.side == "call":
                continue
            if not prem or prem < s["min_premium"]:
                continue
            if s["max_premium"] and prem > s["max_premium"]:
                continue
            if c.get("volume") is not None and c.get("volume") < s["min_volume"]:
                continue  # (skipped entirely when no Volume column is visible)
            spread_pct = None
            if b is not None and a and a >= b:
                mid = (b + a) / 2
                spread_pct = (a - b) / mid * 100 if mid else None
                if spread_pct is not None and spread_pct > s["max_spread_pct"]:
                    continue
            d = c.get("delta")
            if d is not None and not (s["min_abs_delta"] <= abs(d) <= s["max_abs_delta"]):
                continue
            # ---- raw features ----
            pct = c.get("pct_change")
            if pct is None and c.get("change") is not None and c.get("last"):
                prev = c.get("last") - c.get("change")
                pct = c.get("change") / prev * 100 if prev > 0 else None
            live_raw = None
            old = self._oldest_in_window(self.history[self._key(c)], now, win)
            if old and mark:
                live_raw = (mark - old) / old * 100
            live = abs(live_raw) if (live_raw is not None and s.get("momentum_dir") == "either") else live_raw
            c.live_move = live_raw
            # how many % this contract should gain for a $1 stock move in its favour (delta / price)
            c.pct_per_dollar = abs(d) / prem * 100 if d else None
            c.move_for_tp = (s["tp_pct"] / 100 * prem / abs(d)) if d else None
            # did it actually keep up with the stock over the window?
            c.expected_move = None
            if d and und_move is not None and abs(und_move) >= 0.10:
                direction = 1 if c.side != "put" else -1
                c.expected_move = direction * abs(d) * und_move / prem * 100
            vol = c.get("volume")
            oi = c.get("oi")
            pool.append((c, {
                "live_momentum": live,
                "responsiveness": c.pct_per_dollar,
                "volume": math.log10(vol + 1) if vol is not None else None,
                "spread": -spread_pct if spread_pct is not None else None,
                "pct_change": pct,
                "vol_oi": (vol / oi) if (vol is not None and oi) else None,
            }))
        if not pool:
            return []

        weights = {k: s.get("w_" + k, 0) for k in FEATURES}
        ranges = {}
        for k in weights:
            vals = [f[k] for _, f in pool if f[k] is not None]
            ranges[k] = (min(vals), max(vals)) if vals else None
        ivs = [c.get("iv") for c, _ in pool if c.get("iv")]
        iv_median = statistics.median(ivs) if len(ivs) >= 3 else None

        out = []
        for c, f in pool:
            total = wsum = 0.0
            for k, w in weights.items():
                if not w or f[k] is None or not ranges[k]:
                    continue
                lo, hi = ranges[k]
                norm = (f[k] - lo) / (hi - lo) if hi > lo else 0.5
                total += w * norm
                wsum += w
            c.score = 100 * total / wsum if wsum else 0
            c.contracts, c.size_why = size_position(c.premium, s)
            exit_plan(c, s)
            c.flags = self._flags(c, s, iv_median)
            c.score = max(0.0, c.score - s.get("flag_penalty", 0) * len(c.flags))
            out.append(c)
        # contracts today's sizing can't afford (0 qty) rank below affordable ones
        out.sort(key=lambda c: (c.contracts > 0, c.score), reverse=True)
        return out

    @staticmethod
    def _flags(c, s, iv_median):
        """Short reasons this contract may drift to the stop instead of the target."""
        flags = []
        # stock moved in this contract's favour enough that it should be up >= 3%, but it isn't keeping up
        exp = c.expected_move
        if exp is not None and exp >= 3 and c.live_move is not None and c.live_move < exp * s["lag_ratio"]:
            flags.append(f"lagging {c.live_move:+.0f}% vs {exp:+.0f}% exp")
        if c.move_for_tp is not None and c.move_for_tp > s["tp_move_target"]:
            flags.append(f"needs ${c.move_for_tp:.2f} move for TP")
        if c.live_move is not None and c.live_move <= 0 and s.get("momentum_dir") == "up":
            flags.append("not moving up")
        vol = c.get("volume")
        if vol is not None and vol < s["warn_volume"]:
            flags.append("low volume")
        if iv_median and c.get("iv") and c.get("iv") > iv_median * 1.5:
            flags.append("IV high")
        if c.spread_warn:
            flags.append("wide spread")
        return flags
