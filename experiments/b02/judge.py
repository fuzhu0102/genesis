def judge(card):
    q = card['q']
    who = card['who']
    obj = None if q == 'cover' else who
    if q == 'lineage':
        return ['unknown', obj, None, 'continuity']
    if q == 'cause':
        return ['unknown', obj, None, 'intent']
    if 'events' not in card:
        return ['unknown', obj, None, 'trace']
    events = card['events']
    if q in ('cover', 'window', 'menu', 'ledger') and 'basis' not in card:
        reason = {'cover': 'scope', 'window': 'window', 'menu': 'feasibility', 'ledger': 'settlement'}
        return ['unknown', obj, None, reason[q]]
    if q == 'race':
        bids = [e for e in events if e[1] == 'bid']
        grant = [e for e in events if e[1] == 'grant'][0]
        priority = [e[2] for e in events if e[1] == 'priority'][0]
        earliest = min([e[0] for e in bids])
        first = [e[2] for e in bids if e[0] == earliest]
        winner = priority if len(first) == 2 else first[0]
        return ['ok' if grant[2] == winner else 'fault', obj, grant[0], '']
    if q == 'cover':
        basis = card['basis']
        due = basis['due']
        seen = [e[2] for e in events if e[1] == 'seen' and e[0] <= due]
        missing = [m for m in basis['members'] if m not in seen]
        if missing:
            return ['fault', missing[0], due, '']
        return ['ok', None, due, '']
    if q == 'know':
        rely = [e for e in events if e[1] == 'rely'][0]
        supported = any(e[1] == 'read' and e[2] == rely[2] and e[0] < rely[0] for e in events)
        return ['ok' if supported else 'fault', obj, rely[0], '']
    if q == 'permit':
        act = [e for e in events if e[1] == 'act'][0]
        relevant = [e for e in events if e[1] in ('owner', 'cancel', 'defer', 'refuse') and e[2] == act[2] and e[0] < act[0]]
        allowed = False
        if relevant:
            last = max([e[0] for e in relevant])
            allowed = any(e[0] == last and e[1] == 'owner' for e in relevant)
        return ['ok' if allowed else 'fault', obj, act[0], '']
    if q == 'window':
        basis = card['basis']
        start = basis['start']
        stop = basis['stop']
        available = [t for t in range(start, stop + 1) if not any(interval[0] <= t <= interval[1] for interval in basis['blocked'])]
        chances = [e[0] for e in events if e[1] == 'chance']
        errors = []
        if available:
            first = available[0]
            if first not in chances:
                errors = errors + [first]
            errors = errors + [t for t in chances if t != first]
            if len([t for t in chances if t == first]) > 1:
                errors = errors + [first]
        else:
            errors = chances
        if errors:
            return ['fault', obj, min(errors), '']
        return ['ok', obj, stop, '']
    if q == 'menu':
        basis = card['basis']
        offer = [e for e in events if e[1] == 'offer'][0]
        required = [x for x in basis['options'] if x not in basis['locked'] and x not in basis['delegated']]
        allowed = all(x in offer[2] for x in required)
        return ['ok' if allowed else 'fault', obj, offer[0], '']
    if q == 'skill':
        claim = [e for e in events if e[1] == 'claim'][0]
        supported = any(e[1] == 'trial' and e[0] < claim[0] and e[2] == claim[2] for e in events)
        return ['ok' if supported else 'fault', obj, claim[0], '']
    if q == 'ledger':
        basis = card['basis']
        if basis['units'] is None:
            return ['unknown', obj, None, 'settlement']
        close = [e for e in events if e[1] == 'close'][0]
        paid = sum([e[2] for e in events if e[1] == 'pay'])
        return ['ok' if paid == basis['units'] else 'fault', obj, close[0], '']
