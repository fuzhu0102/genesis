"""Scheduling and observation at whole-frame boundaries; no loader or restart API."""
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
from threading import Event

from frame import Choice, Scene
from effects import Effect
from invariants import check_delta

TRIAL_PATH = Path(__file__).resolve().with_name('trial.sqlite3')


def roster(scene: Scene) -> tuple[str, ...]:
    return tuple(sorted(p.body.key for p in scene.people if p.body.health))


def summary(scene: Scene) -> dict[str, int]:
    living = sum(p.body.health > 0 for p in scene.people)
    return dict(tick=scene.tick, living=living, fallen=len(scene.people) - living,
                fruit=sum(row.count('*') for row in scene.rows))


class Stop:
    """Out-of-band one-way request. No mutation of a person, clock, or ledger."""
    def __init__(self):
        self._stop = Event()

    def request(self):
        self._stop.set()

    def requested(self):
        return self._stop.is_set()


def encode(scene: Scene) -> str:
    return json.dumps(asdict(scene), sort_keys=True, allow_nan=False)


class Journal:
    """Exclusive new ledger. A failed write aborts the caller; never select another save."""
    def __init__(self, path: Path, initial: Scene):
        if initial.tick != 0:
            raise ValueError('expected origin')
        path.touch(exist_ok=False)
        self._db = sqlite3.connect(path, isolation_level=None)
        try:
            self._db.execute('PRAGMA synchronous=FULL')
            with self._db:
                self._db.execute('BEGIN IMMEDIATE')
                self._db.execute('CREATE TABLE history(tick INTEGER PRIMARY KEY, '
                                 'snapshot TEXT NOT NULL, events TEXT NOT NULL)')
                self._db.execute('INSERT INTO history VALUES(0, ?, ?)',
                                 (encode(initial), '{"rules":"frame01-v1"}'))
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
            elif before[key] != after[key]:
                raise ValueError('inactive record changed')
        check_delta(previous, following, before, after, orders, effects)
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
