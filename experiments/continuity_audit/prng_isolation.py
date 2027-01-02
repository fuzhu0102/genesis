"""Per-entity counter-based PRNG isolation and global-PRNG coupling counterexample.

Offline synthetic audit fixture for Genesis Track 4 (systems J + O, D06 / Pitfall 7).
Pure CPython 3.12+ standard library only; no live world runner or Frame 01 imports.

Design basis:
- Counter-based keyed-function PRNG (Salmon et al., SC '11, DOI 10.1145/2063384.2063405)
- Cryptographic-hash splittable PRNG (Claessen & Palka, Haskell '13, DOI 10.1145/2503778.2503784)

Each random sample is a pure deterministic function of:
    (world_seed, domain_tag, scope_kind, scope_id, logical_tick, stream_channel, draw_index, sub_block)
encoded with unambiguous length-prefixed canonical framing and evaluated via HMAC-SHA256.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import random
import struct
from typing import Any

DOMAIN_TAG = b'genesis.continuity_audit.scoped_prng.v1'
VALID_SCOPE_KINDS = frozenset({'entity', 'region', 'world_event'})
_UINT64_MASK = (1 << 64) - 1
_FLOAT_SCALE = float(1 << 53)


def _require_non_empty_str(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be a non-empty string')
    return value


def _require_non_negative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a non-negative integer')
    return value


def _require_uint64(value: Any, name: str) -> int:
    val = _require_non_negative_int(value, name)
    if val > _UINT64_MASK:
        raise ValueError(f'{name} must fit in uint64 (< 2**64)')
    return val


def _require_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f'{name} must be an integer')
    return value


def _encode_lp_utf8(text: str) -> bytes:
    raw = text.encode('utf-8')
    return struct.pack('>I', len(raw)) + raw


def _validate_coordinates(scope: Any, tick: Any, draw_index: Any) -> None:
    if not isinstance(scope, PRNGScope):
        raise TypeError('scope must be a PRNGScope')
    _require_uint64(tick, 'tick')
    _require_uint64(draw_index, 'draw_index')


@dataclass(frozen=True)
class PRNGScope:
    """Ownership identity for an isolated deterministic random stream."""

    scope_kind: str
    scope_id: str
    channel: str

    def __post_init__(self) -> None:
        if self.scope_kind not in VALID_SCOPE_KINDS:
            raise ValueError(f'scope_kind must be one of {sorted(VALID_SCOPE_KINDS)}')
        _require_non_empty_str(self.scope_id, 'scope_id')
        _require_non_empty_str(self.channel, 'channel')

    def key_tuple(self) -> tuple[str, str, str]:
        return (self.scope_kind, self.scope_id, self.channel)


@dataclass(frozen=True)
class PRNGCursor:
    """Minimal exact serializable cursor for one isolated PRNG stream."""

    scope_kind: str
    scope_id: str
    channel: str
    tick: int
    draw_index: int

    def __post_init__(self) -> None:
        if self.scope_kind not in VALID_SCOPE_KINDS:
            raise ValueError(f'scope_kind must be one of {sorted(VALID_SCOPE_KINDS)}')
        _require_non_empty_str(self.scope_id, 'scope_id')
        _require_non_empty_str(self.channel, 'channel')
        _require_uint64(self.tick, 'tick')
        _require_uint64(self.draw_index, 'draw_index')

    @property
    def scope(self) -> PRNGScope:
        return PRNGScope(
            scope_kind=self.scope_kind,
            scope_id=self.scope_id,
            channel=self.channel,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            'scope_kind': self.scope_kind,
            'scope_id': self.scope_id,
            'channel': self.channel,
            'tick': self.tick,
            'draw_index': self.draw_index,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(',', ':'), allow_nan=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PRNGCursor:
        if not isinstance(data, dict):
            raise ValueError('cursor payload must be a dict')
        expected_keys = {'scope_kind', 'scope_id', 'channel', 'tick', 'draw_index'}
        if set(data.keys()) != expected_keys:
            raise ValueError(f'cursor keys mismatch: expected {sorted(expected_keys)}')
        return cls(
            scope_kind=data['scope_kind'],
            scope_id=data['scope_id'],
            channel=data['channel'],
            tick=data['tick'],
            draw_index=data['draw_index'],
        )

    @classmethod
    def from_json(cls, payload: str) -> PRNGCursor:
        return cls.from_dict(json.loads(payload))


class ScopedPRNG:
    """Counter-based keyed-HMAC PRNG with zero cross-entity interference."""

    def __init__(self, world_seed: str | bytes) -> None:
        if isinstance(world_seed, str):
            if not world_seed:
                raise ValueError('world_seed must be non-empty')
            seed_bytes = world_seed.encode('utf-8')
        elif isinstance(world_seed, (bytes, bytearray)):
            if not world_seed:
                raise ValueError('world_seed must be non-empty')
            seed_bytes = bytes(world_seed)
        else:
            raise ValueError('world_seed must be str or bytes')
        self._key = hashlib.sha256(DOMAIN_TAG + b'\x00' + seed_bytes).digest()

    @property
    def seed_digest(self) -> str:
        """Public non-reversible fingerprint of the world seed key."""
        return hashlib.sha256(b'seed-fingerprint\x00' + self._key).hexdigest()

    def _block(self, scope: PRNGScope, tick: int, draw_index: int, sub_block: int = 0) -> bytes:
        _validate_coordinates(scope, tick, draw_index)
        _require_uint64(sub_block, 'sub_block')
        msg = b''.join((
            DOMAIN_TAG,
            _encode_lp_utf8(scope.scope_kind),
            _encode_lp_utf8(scope.scope_id),
            _encode_lp_utf8(scope.channel),
            struct.pack('>QQQ', tick, draw_index, sub_block),
        ))
        return hmac.new(self._key, msg, hashlib.sha256).digest()

    def bytes_at(self, scope: PRNGScope, tick: int, draw_index: int, nbytes: int) -> bytes:
        """Return exactly `nbytes` deterministic bytes at (scope, tick, draw_index)."""
        _validate_coordinates(scope, tick, draw_index)
        _require_non_negative_int(nbytes, 'nbytes')
        if nbytes == 0:
            return b''
        chunks: list[bytes] = []
        remaining = nbytes
        sub = 0
        while remaining > 0:
            digest = self._block(scope, tick, draw_index, sub_block=sub)
            chunks.append(digest[:remaining])
            remaining -= len(digest)
            sub += 1
        return b''.join(chunks)

    def uint64_at(self, scope: PRNGScope, tick: int, draw_index: int) -> int:
        """O(1) deterministic 64-bit unsigned integer at (scope, tick, draw_index)."""
        _validate_coordinates(scope, tick, draw_index)
        digest = self._block(scope, tick, draw_index, sub_block=0)
        return struct.unpack('>Q', digest[:8])[0]

    def unit_float_at(self, scope: PRNGScope, tick: int, draw_index: int) -> float:
        """O(1) deterministic IEEE-754 uniform float in [0.0, 1.0) using 53 random bits."""
        u64 = self.uint64_at(scope, tick, draw_index)
        return (u64 >> 11) / _FLOAT_SCALE

    def randint_at(self, scope: PRNGScope, tick: int, draw_index: int, low: int, high: int) -> int:
        """O(1) unbiased deterministic integer in [low, high] via rejection on sub_block.

        Using `sub_block` for rejection retries ensures `draw_index` advances by exactly 1
        for the caller, keeping subsequent `draw_index + 1` completely invariant.
        """
        _validate_coordinates(scope, tick, draw_index)
        _require_int(low, 'low')
        _require_int(high, 'high')
        if low > high:
            raise ValueError('low must be <= high')
        span = high - low + 1
        if span == 1:
            return low
        # Support arbitrary positive span without modulo bias.
        nbytes = max(8, (span.bit_length() + 7) // 8)
        bit_width = nbytes * 8
        limit = (1 << bit_width) - ((1 << bit_width) % span)
        sub = 0
        while True:
            raw_chunks: list[bytes] = []
            needed = nbytes
            block_idx = sub
            while needed > 0:
                digest = self._block(scope, tick, draw_index, sub_block=block_idx)
                raw_chunks.append(digest[:needed])
                needed -= len(digest)
                block_idx += 1
            candidate = int.from_bytes(b''.join(raw_chunks), 'big')
            if candidate < limit:
                return low + (candidate % span)
            sub = block_idx

    def stream(self, scope: PRNGScope, tick: int = 0, draw_index: int = 0) -> ScopedStream:
        """Create a cursor-tracked stream bound strictly to one (scope, tick) owner."""
        if not isinstance(scope, PRNGScope):
            raise TypeError('scope must be a PRNGScope')
        cursor = PRNGCursor(
            scope_kind=scope.scope_kind,
            scope_id=scope.scope_id,
            channel=scope.channel,
            tick=tick,
            draw_index=draw_index,
        )
        return ScopedStream(self, cursor)

    def restore_stream(self, cursor: PRNGCursor | dict[str, Any] | str) -> ScopedStream:
        """Restore a ScopedStream from an explicit PRNGCursor, dict, or JSON string."""
        if isinstance(cursor, str):
            parsed = PRNGCursor.from_json(cursor)
        elif isinstance(cursor, dict):
            parsed = PRNGCursor.from_dict(cursor)
        elif isinstance(cursor, PRNGCursor):
            parsed = cursor
        else:
            raise TypeError('cursor must be PRNGCursor, dict, or JSON str')
        return ScopedStream(self, parsed)


class ScopedStream:
    """Cursor-tracked deterministic stream for a single scope owner and channel.

    Cursor advances atomically ONLY after a draw succeeds; validation failures never mutate
    `draw_index`. The final valid uint64 draw (`draw_index == 2**64 - 1`) succeeds cleanly
    and marks the stream `exhausted` for the current tick until `advance_to_tick()` is called.
    """

    def __init__(self, prng: ScopedPRNG, cursor: PRNGCursor) -> None:
        self._prng = prng
        self._cursor = cursor
        self._exhausted = False

    @property
    def cursor(self) -> PRNGCursor:
        return self._cursor

    @property
    def exhausted(self) -> bool:
        return self._exhausted

    def advance_to_tick(self, new_tick: int) -> None:
        """Advance logical tick monotonically and reset per-tick draw_index to 0."""
        _require_uint64(new_tick, 'new_tick')
        if new_tick < self._cursor.tick:
            raise ValueError(
                f'cannot move PRNG stream backward from tick {self._cursor.tick} to {new_tick}'
            )
        if new_tick == self._cursor.tick:
            return
        self._cursor = PRNGCursor(
            scope_kind=self._cursor.scope_kind,
            scope_id=self._cursor.scope_id,
            channel=self._cursor.channel,
            tick=new_tick,
            draw_index=0,
        )
        self._exhausted = False

    def _current_coords(self) -> tuple[PRNGScope, int, int]:
        if self._exhausted:
            raise OverflowError(
                f'PRNG stream draw_index exhausted at tick {self._cursor.tick}; call advance_to_tick()'
            )
        c = self._cursor
        return c.scope, c.tick, c.draw_index

    def _commit_draw(self) -> None:
        c = self._cursor
        if c.draw_index == _UINT64_MASK:
            self._exhausted = True
            return
        self._cursor = PRNGCursor(
            scope_kind=c.scope_kind,
            scope_id=c.scope_id,
            channel=c.channel,
            tick=c.tick,
            draw_index=c.draw_index + 1,
        )

    def next_uint64(self) -> int:
        scope, tick, idx = self._current_coords()
        value = self._prng.uint64_at(scope, tick, idx)
        self._commit_draw()
        return value

    def next_float(self) -> float:
        scope, tick, idx = self._current_coords()
        value = self._prng.unit_float_at(scope, tick, idx)
        self._commit_draw()
        return value

    def next_randint(self, low: int, high: int) -> int:
        scope, tick, idx = self._current_coords()
        value = self._prng.randint_at(scope, tick, idx, low, high)
        self._commit_draw()
        return value

    def next_bytes(self, nbytes: int) -> bytes:
        scope, tick, idx = self._current_coords()
        value = self._prng.bytes_at(scope, tick, idx, nbytes)
        self._commit_draw()
        return value


@dataclass(frozen=True)
class PRNGCursorLedger:
    """Whole-world canonical manifest of every stream's PRNGCursor at a snapshot cut."""

    cursors: tuple[PRNGCursor, ...]

    def __post_init__(self) -> None:
        seen: set[tuple[str, str, str]] = set()
        for c in self.cursors:
            if not isinstance(c, PRNGCursor):
                raise TypeError('cursors must contain PRNGCursor instances')
            key = c.scope.key_tuple()
            if key in seen:
                raise ValueError(f'duplicate PRNG cursor scope: {key}')
            seen.add(key)

    def canonical_json(self) -> str:
        ordered = sorted(self.cursors, key=lambda c: c.scope.key_tuple())
        return json.dumps(
            [c.to_dict() for c in ordered],
            sort_keys=True,
            separators=(',', ':'),
            allow_nan=False,
        )

    def digest(self) -> str:
        return hashlib.sha256(self.canonical_json().encode('utf-8')).hexdigest()


@dataclass(frozen=True)
class CouplingCounterexampleResult:
    """Structured outcome contrasting shared global PRNG vs isolated ScopedPRNG."""

    baseline_c_draws: tuple[float, ...]
    perturbed_c_draws: tuple[float, ...]
    order_swapped_c_draws: tuple[float, ...]
    corrupted_by_extra_draw: bool
    corrupted_by_eval_order: bool


def demonstrate_global_prng_coupling(
    seed: int = 20270102,
    extra_draws_for_a: int = 1,
    c_draw_count: int = 3,
) -> CouplingCounterexampleResult:
    """Counterexample proving a single shared random.Random(seed) violates non-interference.

    Entity A (upstream) and Entity C (downstream, 50 tiles away, never meets A) share one
    global sequential PRNG:
    1. Baseline: A draws 1 value, then C draws `c_draw_count` values.
    2. Perturbed: A takes `extra_draws_for_a` additional draws; C's stream shifts completely.
    3. Order-swapped: C is evaluated before A; C's stream shifts completely again.
    """
    _require_int(seed, 'seed')
    _require_non_negative_int(extra_draws_for_a, 'extra_draws_for_a')
    _require_non_negative_int(c_draw_count, 'c_draw_count')
    if extra_draws_for_a == 0 or c_draw_count == 0:
        raise ValueError('extra_draws_for_a and c_draw_count must be >= 1')

    rng_base = random.Random(seed)
    _ = rng_base.random()  # A draws once
    baseline_c = tuple(rng_base.random() for _ in range(c_draw_count))

    rng_pert = random.Random(seed)
    for _ in range(1 + extra_draws_for_a):  # A draws extra times
        _ = rng_pert.random()
    perturbed_c = tuple(rng_pert.random() for _ in range(c_draw_count))

    rng_swap = random.Random(seed)
    swapped_c = tuple(rng_swap.random() for _ in range(c_draw_count))  # C evaluated before A
    _ = rng_swap.random()

    return CouplingCounterexampleResult(
        baseline_c_draws=baseline_c,
        perturbed_c_draws=perturbed_c,
        order_swapped_c_draws=swapped_c,
        corrupted_by_extra_draw=(baseline_c != perturbed_c),
        corrupted_by_eval_order=(baseline_c != swapped_c),
    )


def demonstrate_scoped_prng_non_interference(
    world_seed: str = 'genesis-synth-seed-2027',
    extra_draws_for_a: int = 100,
    c_draw_count: int = 3,
    tick: int = 42,
) -> CouplingCounterexampleResult:
    """Control showing ScopedPRNG preserves exact bit-identical draws for Entity C."""
    _require_non_negative_int(extra_draws_for_a, 'extra_draws_for_a')
    _require_non_negative_int(c_draw_count, 'c_draw_count')
    _require_uint64(tick, 'tick')

    scope_a = PRNGScope('entity', 'entity_a', 'thought')
    scope_c = PRNGScope('entity', 'entity_c', 'thought')

    prng_base = ScopedPRNG(world_seed)
    stream_a1 = prng_base.stream(scope_a, tick=tick)
    stream_c1 = prng_base.stream(scope_c, tick=tick)
    _ = stream_a1.next_float()
    baseline_c = tuple(stream_c1.next_float() for _ in range(c_draw_count))

    prng_pert = ScopedPRNG(world_seed)
    stream_a2 = prng_pert.stream(scope_a, tick=tick)
    stream_c2 = prng_pert.stream(scope_c, tick=tick)
    for _ in range(1 + extra_draws_for_a):
        _ = stream_a2.next_float()
    perturbed_c = tuple(stream_c2.next_float() for _ in range(c_draw_count))

    prng_swap = ScopedPRNG(world_seed)
    stream_c3 = prng_swap.stream(scope_c, tick=tick)
    stream_a3 = prng_swap.stream(scope_a, tick=tick)
    swapped_c = tuple(stream_c3.next_float() for _ in range(c_draw_count))
    _ = stream_a3.next_float()

    return CouplingCounterexampleResult(
        baseline_c_draws=baseline_c,
        perturbed_c_draws=perturbed_c,
        order_swapped_c_draws=swapped_c,
        corrupted_by_extra_draw=(baseline_c != perturbed_c),
        corrupted_by_eval_order=(baseline_c != swapped_c),
    )
