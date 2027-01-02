"""Scheduling and observation at whole-frame boundaries; no loader or restart API."""
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
from threading import Condition, Event

from frame import Choice, Person, Scene
from effects import Effect
from invariants import check_delta

TRIAL_PATH = Path(__file__).resolve().with_name('trial.sqlite3')


def roster(scene: Scene) -> tuple[str, ...]:
    return tuple(sorted(p.body.key for p in scene.people if p.body.health))


def summary(scene: Scene) -> dict[str, int]:
    living = sum(p.body.health > 0 for p in scene.people)
    return dict(tick=scene.tick, living=living, fallen=len(scene.people) - living,
                fruit=sum(row.count('*') for row in scene.rows))


def observe(snapshot: str, events: str) -> dict:
    """Read a committed post-frame pair as data only. Never reconstruct a Person."""
    state = json.loads(snapshot)
    effects = json.loads(events)['effects']
    tick = state['tick'] - 1
    people = {p['body']['key']: p for p in state['people']}
    if tick < 0 or len(people) != len(state['people']) or effects.keys() - people.keys():
        raise ValueError('unbound frame')
    result = {}
    for key, p in people.items():
        thread = p['thread']
        record = thread['record'] if thread else None
        if key not in effects:
            if p['body']['health'] or (record and record['motion']['tick'] >= tick):
                raise ValueError('missing receipt')
            result[key] = {'active': False}
            continue
        e = effects[key]
        if not record or e['tick'] != tick or e['body'] != p['body']:
            raise ValueError('mismatched receipt')
        motion, thought, review = record['motion'], record['thought'], record['review']
        if (motion['owner'], motion['tick'], motion['order']) != (key, tick, e['order']):
            raise ValueError('mismatched motion')
        resistance = thread['resistance']
        result[key] = dict(active=True, tick=tick, alive_after=bool(p['body']['health']),
                           impulse=record['impulse']['proposal'], routine=record['impulse']['routine'],
                           flinch=record['impulse']['flinch'], prepared=record['prepared'],
                           review=review, plan=thought['plan'], bypassed=thought.get('bypassed'),
                           decision=thought['decision'],
                           held=thought['held']['goal'] if thought['held'] else None,
                           rejected=thought['rejected'], veto=thought['veto'], permission=record['permission'],
                           attempted=resistance['attempted'] if resistance else None,
                           action=e['order'], reason=motion['reason'], expected=record['expected'],
                           outcome=e['outcome'], heard=e['heard'], pending=[w['goal'] for w in thread['tasks']])
    return result


class Stop:
    """Out-of-band one-way request. No mutation of a person, clock, or ledger."""
    def __init__(self):
        self._stop = Event()
        self._gate = Condition()
        self._paused = False
        self._arrived = None

    def pause(self):
        with self._gate:
            self._paused = True

    def release(self):
        with self._gate:
            self._paused = False
            self._gate.notify_all()

    def paused_at(self, timeout=0):
        """Observer timeouts have no effect on the waiting process."""
        with self._gate:
            self._gate.wait_for(lambda: self._arrived is not None or not self._paused or self.requested(), timeout)
            return self._arrived if self._paused and not self.requested() else None

    def checkpoint(self, tick=0):
        with self._gate:
            if self._paused and not self.requested():
                self._arrived = tick
                self._gate.notify_all()
                try:
                    self._gate.wait_for(lambda: not self._paused or self.requested())
                finally:
                    self._arrived = None
            return not self.requested()

    def request(self):
        with self._gate:
            self._stop.set()
            self._gate.notify_all()

    def requested(self):
        return self._stop.is_set()


def encode(scene: Scene | Person) -> str:
    return json.dumps(asdict(scene), sort_keys=True, allow_nan=False)


class Journal:
    """Exclusive new ledger. A failed write aborts the caller; never select another save."""
    rules = 'cognition-05'

    def __init__(self, path: Path, initial: Scene):
        if initial.tick != 0:
            raise ValueError('expected origin')
        if self.rules == 'cognition-05' and any(p.thread is not None or p.mind.past or p.mind.inbox
                                                for p in initial.people):
            raise ValueError('origin cannot import a history')
        path.touch(exist_ok=False)
        self._db = sqlite3.connect(path, isolation_level=None)
        try:
            self._db.execute('PRAGMA synchronous=FULL')
            with self._db:
                self._db.execute('BEGIN IMMEDIATE')
                self._db.execute('CREATE TABLE history(tick INTEGER PRIMARY KEY, '
                                 'snapshot TEXT NOT NULL, events TEXT NOT NULL)')
                self._db.execute('INSERT INTO history VALUES(0, ?, ?)',
                                 (encode(initial), json.dumps({'rules': self.rules})))
        except BaseException:
            self._db.close()
            raise

    def append(self, previous: Scene, following: Scene, orders: dict[str, Choice],
               effects: dict[str, Effect]) -> None:
        active = set(roster(previous))
        if following.tick != previous.tick + 1 or orders.keys() != active or effects.keys() != active:
            raise ValueError('incomplete frame')
        if (len(previous.rows), len(previous.rows[0])) != (len(following.rows), len(following.rows[0])):
            raise ValueError('changed grid dimensions')
        before = {p.body.key: p for p in previous.people}
        after = {p.body.key: p for p in following.people}
        if before.keys() != after.keys():
            raise ValueError('changed population')
        for key in before:
            if key in active:
                if effects[key].body != after[key].body or orders[key].verb in before[key].mind.veto:
                    raise ValueError('invalid decision or receipt')
            # Even an equal replacement can change a saved boolean to 1.
            # The normal inactive path keeps the original immutable person.
            elif before[key] is not after[key] and (before[key] != after[key] or
                                                    encode(before[key]) != encode(after[key])):
                raise ValueError('inactive record changed')
        check_delta(previous, following, before, after, orders, effects, self.rules)
        events = json.dumps({'orders': {k: asdict(v) for k, v in orders.items()},
                             'effects': {k: asdict(v) for k, v in effects.items()}},
                            sort_keys=True, allow_nan=False)
        with self._db:
            self._db.execute('BEGIN IMMEDIATE')
            head = self._db.execute('SELECT tick, snapshot FROM history ORDER BY tick DESC LIMIT 1').fetchone()
            if head != (previous.tick, encode(previous)):
                raise ValueError('stale or mismatched parent')
            self._db.execute('INSERT INTO history VALUES(?, ?, ?)',
                             (following.tick, encode(following), events))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._db.close()
