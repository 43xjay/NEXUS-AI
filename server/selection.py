"""Cost-aware paper selection from completed one-minute bars. Rates are percentages."""

from math import log1p, sqrt
from statistics import fmean, stdev

MIN_CASES = 8
MARGIN = 0.10
HORIZON = 15


def context(bars, i):
    """Use only observations available through the close at i."""
    here = bars[i]
    prior = bars[i - 10 : i]
    avg = sum(b[5] for b in prior) / 10
    if not avg or not here[5]:
        return None
    momentum = 100 * (here[4] / prior[0][4] - 1)
    volatility = 10 * sum(b[2] - b[3] for b in prior) / here[4]
    return momentum, volatility, log1p(here[5] / avg)


def outcome(path, rules):
    """Start at the next open. On ambiguous candles assume the stop fires first."""
    entry = peak = path[0][1]
    target = entry * (1 + rules.target / 100)
    for _, opening, high, low, close, _ in path:
        stop = max(entry * (1 - rules.stop / 100), peak * (1 - rules.trail / 100))
        if low <= stop:
            return 100 * (min(stop, opening) / entry - 1)
        if high >= target:
            return rules.target
        peak = max(peak, high)
    return 100 * (close / entry - 1)


def estimate(closed, spread, rules):
    # Disjoint forward returns. Leave the current feature window out of outcomes.
    bars = closed[-500:]
    minutes = min(HORIZON, rules.expiry)
    cost = spread + 2 * (rules.fee + rules.slippage)
    result = dict(
        minutes=minutes, cost=cost, samples=0, gross=None, net=None, adjusted=None
    )
    if len(bars) < 21 + MIN_CASES * minutes:
        return result
    current = context(bars, len(bars) - 1)
    if not current:
        return result
    m, vol, volume = current
    # Ignore everything preceding the most recent gap.
    start = 10
    for i in range(len(bars) - 1, 0, -1):
        if bars[i][0] - bars[i - 1][0] != 60:
            start = i + 10
            break
    candidates = []
    for i in range(start, len(bars) - 11 - minutes):
        prior = context(bars, i)
        if not prior or prior[0] * m < 0:
            continue
        distance = max(
            abs(m - prior[0]) / max(0.25, abs(m) * 0.6),
            abs(vol - prior[1]) / max(0.05, vol * 0.75),
            abs(volume - prior[2]) / 0.8,
        )
        if distance <= 1:
            candidates.append((distance, -i))
    outcomes = []
    chosen = []
    for _, idx in sorted(candidates):
        i = -idx
        if any(abs(i - j) < minutes for j in chosen):
            continue
        path = bars[i + 1 : i + 1 + minutes]
        if not all(b[5] > 0 for b in path):
            continue
        chosen.append(i)
        outcomes.append(outcome(path, rules))
        if len(chosen) == 20:
            break
    n = len(outcomes)
    result["samples"] = n
    if n >= MIN_CASES:
        gross = fmean(outcomes)
        net = gross - cost
        result.update(gross=gross, net=net, adjusted=net - stdev(outcomes) / sqrt(n))
    return result


def select(signal, closed, rules):
    edge = estimate(closed, signal["spread"], rules)
    signal.update(edge=edge, cost=edge["cost"])
    adjusted = edge["adjusted"]
    if adjusted is None:
        signal.update(
            decision="HOLD",
            reason=f"Auto-pick · {edge['samples']}/{MIN_CASES} comparable periods",
        )
        return
    reason = (
        f"Auto-pick · {adjusted:+.2f}% adjusted after costs · {edge['samples']} periods"
    )
    if adjusted <= MARGIN:
        signal.update(decision="HOLD", reason=reason + " · below entry margin")
    else:
        signal["reason"] = reason


def priority(item):
    symbol, signal = item
    adjusted = signal.get("edge", {}).get("adjusted")
    return (-(adjusted if adjusted is not None else 0), -signal["score"], symbol)
