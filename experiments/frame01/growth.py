"""Private, finite memory update from a supplied personal receipt only."""
from dataclasses import replace
from frame import Choice, Mind, Person, Trace
from effects import Effect


def revise(tick: int, person: Person, order: Choice, receipt: Effect) -> Mind:
    before, mind = person.body, person.mind
    after, result = receipt.body, receipt.outcome
    if (before.key != after.key or receipt.tick != tick or receipt.order != order
            or (mind.past and mind.past[-1].tick >= tick)):
        raise ValueError('foreign or out-of-order receipt')
    past = (*mind.past[-3:], Trace(tick, after.at, order.verb, result, order.peer))
    # Details expire before habits. A failed transfer is not proof of hostility.
    places = dict(mind.places)
    affinity = dict(mind.affinity)
    if order.target is not None:
        gain = {'picked': 2, 'drank': 2, 'built': 1, 'blocked': -2}.get(result, 0)
        if after.health < before.health:
            gain = -4
        point = order.target
        places[point] = max(-5, min(5, places.get(point, 0) + gain))
    if order.peer and result in ('received', 'gave'):
        affinity[order.peer] = min(6, affinity.get(order.peer, 0) + 2)
    interest = min(7, mind.interest + 1) if result not in ('received', 'gave') else 0
    curiosity = max(0, min(7, mind.curiosity + (-2 if result == 'moved' else 1)))
    focus = mind.focus
    if (focus == '休息' and not after.tired) or (focus == '果子' and result == 'ate'):
        focus = ''
    return replace(mind, past=past, focus=focus, curiosity=curiosity, interest=interest,
                   inbox=receipt.heard, places=tuple(sorted(places.items())),
                   affinity=tuple(sorted(affinity.items())))
