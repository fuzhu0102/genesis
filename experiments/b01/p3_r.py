"""已归并、已结清、逐段一根的近灯声可见投影。"""
from fractions import Fraction
import p3_schema as s


def _visible(row):
    root, place, action, directed, ack, masks, light, sound, before, after = s.array(row, 10)
    s.root(root)
    s.site(place)
    s.command(action, directed)
    s.require(s.num(ack, 3, 1) == 1 or (ack == 3 and action != 0))
    for mask in s.array(masks, 4):
        s.num(mask, 3)
    for i, side in enumerate((light, sound)):
        if side is not None:
            s.num(side, 1)
            s.require(masks[i] & (1 << i))
    for temp in (before, after):
        if temp is not None:
            s.num(temp, 2)
    # 只有 f0、f1 有成对机会；任一拍断点就不跨过它配对。
    pair = None
    if masks[:2] == [3, 3]:
        pair = 4 if light is None or sound is None else 2 * light + sound
    change = None
    if pair not in (None, 4) and before is not None and after is not None:
        change = Fraction(before - after, 2)
    return pair, change, pair is not None and masks[2:] == [3, 3]


def record(raw):
    q = s.load(raw)
    s.keys(q, 'version cut site shape rows')
    version = s.enum(q['version'], s.VERSIONS)
    place, target = s.site(q['site']), s.num(q['shape'], 3)
    rows = s.array(q['rows'], 1, s.HISTORY)
    s.require(s.num(q['cut'], 511) == 4 * len(rows) - 1)
    roots, ledger, directory = set(), [], {}
    m = [0] * 4
    accounts = [[0, 0, 0, 0, 0, 0, []] for _ in range(5)]
    low = high = w = local = trend = Fraction(0)
    last = None
    writes = []
    for row in rows:
        pair, change, complete = _visible(row)
        root, here, action, directed, ack = row[:5]
        s.require(root not in roots)
        roots.add(root)
        vote = pair not in (None, 4) and (not directed or (version == 'include' and ack == 1))
        if vote:
            directory.setdefault(here, []).append(root)
            if here == place:
                m[pair] += 1
        if here == place:
            a = accounts[action]
            a[0] += 1
            a[1] += int(complete)
            a[2] += int(complete and pair == target)
            a[3] += int(not complete)
            a[4] += int(ack == 1)
            a[5] += int(complete and pair == target and ack == 1)
            a[6].append(root)
        low = (low + int(pair == target)) / 2
        high = (high + int(pair is None or pair == target)) / 2
        if pair == target and change is not None:
            writes.append(root)
            w = (w + change) / 2
            if here == place:
                local = (local + change) / 2
            if last is not None:
                trend = (trend + change - last) / 2
            last = change
        ledger.append([root, here, action, directed, ack, pair, complete, vote,
                       None if change is None else s.ratio(change)])
    out = dict(version=version, cut=q['cut'], site=place, shape=target, ledger=ledger,
               keys=list(directory.items()), k=accounts, h=[s.ratio(low), s.ratio(high)],
               writes=writes, w=s.ratio(w), local=s.ratio(local), trend=s.ratio(trend),
               last=None if last is None else s.ratio(last))
    out['used'] = s.ratio(s.offset(version, w, local, last, trend))
    out.update(s.evidence(m, target))
    return s.emit(out)
