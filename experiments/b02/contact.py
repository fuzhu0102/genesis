"""匿名的有限对照。机械、光路和测量是三个分开的例子。"""


def read(permit, grip, transferred):
    """在给定的交接规则下审计；不替人动作。握持按截点，移交按此前是否发生。"""
    return grip, transferred, transferred and not permit


def step(state, delta):
    """两侧相同的线性元件，对称拉动支点。存当前张力和刚度即可递推。"""
    return {**state, 'load': state['load'] + state['k'] * delta}


def sample(side, reverse, clear, separate, calibration, lag, screen_open, x=1):
    """固定板移动、乙同意并握板。比较相容接线，不能用真实侧别代解。"""
    def cells(which, wiring, visible):
        pair = tuple(int(visible and i == (which ^ wiring)) for i in (0, 1))
        return pair if separate else (sum(pair),)

    def readings(which, wiring):
        return cells(0, wiring, calibration), cells(which, wiring, clear)

    baseline, now = readings(side, reverse)
    possible = {s for s in (0, 1) for r in (0, 1) if readings(s, r) == (baseline, now)}
    distinct = now != cells(1-side, reverse, clear)
    unique = len(possible) == 1
    return any(now), distinct, unique, unique and not lag, bool(screen_open and x == 1)


def predict(subtotal, last):
    """仅读取此前的部分和；None 表示没有这次测量。"""
    return None if subtotal is None else subtotal + last <= 6
