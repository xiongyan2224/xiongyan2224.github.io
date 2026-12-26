"""The Lecture 5 model in Python: the same rows as the Valuation sheet. Used for the reverse DCF, the slides and the monitor page.
Revenue and margins for single years can be replaced through `growth` and `margins` ({year: value}), as in the Update block."""
def value(x, growth=None, margins=None, detail=False):
    growth, margins = growth or {}, margins or {}
    g, gT, rf = x['g'], x['gT'], x['rf']
    r1, rT = rf + x['beta'] * x['mrp'], rf + x['betaT'] * x['mrp']
    fade = lambda a, b, t: a if t <= 5 else a + (b - a) / 5 * (t - 5) if t <= 10 else b
    G = lambda t: growth[t] if t in growth else fade(g, gT, t)
    M = lambda t: margins[t] if t in margins else x['m'] if t >= x['conv'] else x['m0'] - (x['m0'] - x['m']) * t / x['conv']
    T = lambda t: fade(x['tax'], x['taxT'], t)
    R = lambda t: fade(r1, rT, t)
    rev = [x['rev0']]
    for t in range(1, 12): rev.append(rev[-1] * (1 + G(t)))
    df, pv = 1.0, 0.0
    for t in range(1, 11):
        df /= 1 + R(t)
        pv += df * (rev[t] * M(t) * (1 - T(t)) - max(0, rev[t + 1] - rev[t]) / x['s2c'])
    tv = rev[11] * M(11) * (1 - T(11)) * (1 - gT / rT) / (rT - gT)
    v = (pv + tv * df + x['net_cash']) / x['shares']
    return dict(value=v, revenue=rev, pv=pv, pv_tv=tv * df) if detail else v

def solve(f, target, lo, hi):
    """Find z in [lo, hi] with f(z) = target; f must be increasing or decreasing."""
    up = f(hi) > f(lo)
    if not min(f(lo), f(hi)) <= target <= max(f(lo), f(hi)): return None
    for _ in range(100):
        z = (lo + hi) / 2
        if (f(z) < target) == up: lo = z
        else: hi = z
    return (lo + hi) / 2
