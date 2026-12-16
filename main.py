"""Flow-confirmed scalper for the pump.fun 6h paper replay (Dec 16).

Fresh coins usually fade. This bot only spends after the tape itself
confirms demand: many trades, several distinct buyers, buy flow at
least double sell flow, and a price already up from first sight but
not yet vertical. Candidates are ranked by a small deterministic
score (price rise plus capped flow imbalance), bought in tiny fixed
stakes, and sold whole on take-profit, stop-loss, a trailing exit, or
a time stop. A relaxed late mode secures enough distinct-coin round
trips for the guardrail. No clock, environment, or randomness is read,
so both replay executions emit identical orders. Paper money only.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
STAKE = 50_000_000            # 0.05 SOL per entry
MIN_STAKE = 20_000_000        # stay above the round-trip floor
BUY_SLIPPAGE_BPS = 800
SELL_SLIPPAGE_BPS = 1_000

# Entry confirmation: demand must be visible, not hoped for.
MIN_TRADES = 10
MIN_BUYERS = 5
MIN_RISE = 1.25               # at least +25% from first seen
MAX_RISE = 2.6                # past +160% we would be chasing
MIN_BUY_RATIO = 2.0           # buy SOL at least twice sell SOL
MAX_AGE_SLOTS = 2_400         # roughly 16 minutes after creation
MIN_REAL_SOL = 3 * SOL
MAX_REAL_SOL = 60 * SOL

# Exits, relative to the curve price when the buy was sent.
TAKE_PROFIT = 1.38
STOP_LOSS = 0.80
TRAIL_ARM = 1.22              # trailing exit arms after +22%
TRAIL_DROP = 0.85             # and fires 15% below the peak
TIME_STOP_SLOTS = 3_600       # roughly 24 minutes

# Late mode: guarantee the distinct-coin round-trip guardrail.
LATE_AFTER_SLOTS = 27_000     # about 3 hours into the window
LATE_TARGET_COINS = 28


class Coin:
    __slots__ = ("born_slot", "first_price", "trades", "buyers",
                 "buy_sol", "sell_sol", "last_slot")

    def __init__(self, slot, price):
        self.born_slot = slot
        self.first_price = price
        self.trades = 0
        self.buyers = set()
        self.buy_sol = 0
        self.sell_sol = 0
        self.last_slot = slot


coins = {}          # mint -> Coin
entries = {}        # mint -> [entry_price, entry_slot, peak_price]
traded = set()      # mints we have sent a buy for
first_slot = None


def curve_price(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def observe(state, batch):
    for event in batch["events"]:
        mint = event["mint"]
        price = curve_price(state.curves.get(mint))
        coin = coins.get(mint)
        if coin is None:
            coin = Coin(event["slot"], price)
            coins[mint] = coin
        if coin.first_price is None and price is not None:
            coin.first_price = price
        coin.last_slot = event["slot"]
        if event["event"] == "TradeEvent":
            coin.trades += 1
            amount = int(event.get("quote_amount") or event.get("sol_amount") or 0)
            if event.get("is_buy"):
                coin.buy_sol += amount
                if event.get("user"):
                    coin.buyers.add(event["user"])
            else:
                coin.sell_sol += amount


def exit_orders(state, batch, budget):
    orders = []
    for mint in list(entries):
        holding = state.positions.get(mint)
        if holding is None:
            if batch["slot"] - entries[mint][1] > 200:
                del entries[mint]
            continue
        entry_price, entry_slot, peak = entries[mint]
        price = curve_price(state.curves.get(mint))
        if price is None or entry_price is None:
            continue
        peak = max(peak, price)
        entries[mint] = [entry_price, entry_slot, peak]
        ratio = price / entry_price
        aged = batch["slot"] - entry_slot >= TIME_STOP_SLOTS
        trailing = peak >= entry_price * TRAIL_ARM and price <= peak * TRAIL_DROP
        if ratio >= TAKE_PROFIT or ratio <= STOP_LOSS or trailing or aged:
            if len(orders) >= budget:
                break
            orders.append({
                "side": "sell",
                "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            del entries[mint]
    return orders


def qualifies(coin, curve, price, slot, late):
    if curve is None or curve.complete or price is None:
        return False
    if not (MIN_REAL_SOL <= curve.real_quote_reserves <= MAX_REAL_SOL):
        return False
    if coin.first_price is None or coin.first_price <= 0:
        return False
    rise = price / coin.first_price
    if late:
        return coin.trades >= 4 and rise >= 0.75 and coin.buy_sol >= coin.sell_sol
    if slot - coin.born_slot > MAX_AGE_SLOTS:
        return False
    if coin.trades < MIN_TRADES or len(coin.buyers) < MIN_BUYERS:
        return False
    if rise < MIN_RISE or rise > MAX_RISE:
        return False
    return coin.buy_sol >= MIN_BUY_RATIO * max(coin.sell_sol, 1)


def score(coin, price):
    """Deterministic rank: log price rise, capped flow imbalance, and
    buyer diversity (many small buyers beat one whale)."""
    rise = price / coin.first_price
    flow = coin.buy_sol / max(coin.sell_sol, 1)
    diversity = min(len(coin.buyers), 20) / 20.0
    return math.log(rise) + 0.25 * math.log(min(flow, 8.0)) + 0.15 * diversity


def prune(slot):
    if len(coins) < 4_000:
        return
    for mint in [m for m, c in coins.items()
                 if slot - c.last_slot > MAX_AGE_SLOTS
                 and m not in entries and m not in traded]:
        del coins[mint]


def on_batch(state, batch):
    global first_slot
    if first_slot is None:
        first_slot = batch["slot"]
    observe(state, batch)
    prune(batch["slot"])

    caps = state.hello["caps"]
    budget = caps["max_orders_per_batch"]
    orders = exit_orders(state, batch, budget)

    slots = caps["max_open_positions"] - state.committed_position_count()
    free = state.free_cash_lamports()
    tx = state.tx_fee_lamports()
    late = (batch["slot"] - first_slot >= LATE_AFTER_SLOTS
            and len(traded) < LATE_TARGET_COINS)

    ranked = []
    for mint, coin in coins.items():
        if mint in traded or mint in entries or mint in state.positions:
            continue
        curve = state.curves.get(mint)
        price = curve_price(curve)
        if qualifies(coin, curve, price, batch["slot"], late):
            ranked.append((-score(coin, price), mint, price))
    ranked.sort()

    for _, mint, price in ranked:
        if slots <= 0 or len(orders) >= budget:
            break
        amount = min(STAKE, state.max_buy_lamports(mint))
        if amount < MIN_STAKE or free < amount + tx:
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": amount,
            "max_slippage_bps": BUY_SLIPPAGE_BPS,
        })
        entries[mint] = [price, batch["slot"], price]
        traded.add(mint)
        free -= amount + tx
        slots -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
