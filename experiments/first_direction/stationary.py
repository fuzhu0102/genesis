"""Exact, static contrasts of two-dimensional anonymous pairs. No state evolution."""
from dataclasses import dataclass
from fractions import Fraction


Vector = tuple[int, int]
Moment = tuple[Fraction, Fraction]


@dataclass(frozen=True)
class Pair:
    owner: str
    context: str
    seen: int
    preparation: Vector
    sensation: Vector


@dataclass(frozen=True)
class Contrast:
    cross: tuple[Moment, Moment]
    trace: Fraction
    axis_terms: Moment
    unforced: str
    intensity_cross: Moment
    intensity_delta: Fraction | None
    forcing: Moment | None
    alignment: str | None


def _vector(value):
    return type(value) is tuple and len(value) == 2 and all(type(x) is int for x in value)


def _dot(x, y):
    return x[0] * y[0] + x[1] * y[1]


def inspect_pairs(rows: dict[int, Pair], *, owner: str, context: str, cut: int,
                  now: Vector | None, damping: Fraction) -> Contrast | None:
    """Describe one table. The forcing omits its arbitrary positive scale factor."""
    if (type(rows) is not dict or type(owner) is not str or not owner
            or type(context) is not str or not context or type(cut) is not int or cut < 0
            or (now is not None and not _vector(now))
            or type(damping) is not Fraction or damping <= 0):
        raise ValueError('invalid scope, present observation or damping')
    for date, row in rows.items():
        if (type(date) is not int or type(row) is not Pair or type(row.seen) is not int
                or not 0 <= date <= row.seen < cut
                or type(row.owner) is not str or row.owner != owner
                or type(row.context) is not str or row.context != context
                or not _vector(row.preparation) or not _vector(row.sensation)):
            raise ValueError('incompatible or unavailable pair')
    n = len(rows)
    if n < 2:
        return None

    def mean(values):
        return Fraction(sum(values), n)

    p_mean = tuple(mean(r.preparation[j] for r in rows.values()) for j in range(2))
    s_mean = tuple(mean(r.sensation[j] for r in rows.values()) for j in range(2))

    def centered(p):
        return (p[0] - p_mean[0], p[1] - p_mean[1])

    pairs = [(centered(r.preparation), (r.sensation[0] - s_mean[0], r.sensation[1] - s_mean[1]))
             for r in rows.values()]
    cross = tuple(tuple(mean(s[i] * p[j] for p, s in pairs) for j in range(2))
                  for i in range(2))

    # A = M M^T. 2 A - tr(A) I = [[u, v], [v, -u]]. No signed eigenvector.
    a, b = cross
    trace = _dot(a, a) + _dot(b, b)
    u, v = _dot(a, a) - _dot(b, b), 2 * _dot(a, b)
    gap_squared = u * u + v * v
    # Compare sqrt(gap_squared) with h, checking the sign before squaring.
    h = 2 * damping ** 2 - trace
    if h < 0 or h * h < gap_squared:
        unforced = 'repeated' if gap_squared == 0 else 'simple'
    elif h * h == gap_squared:
        unforced = 'critical'
    else:
        unforced = 'below'

    energy = mean(_dot(p, p) for p, s in pairs)
    coupling = tuple(mean(s[i] * (_dot(p, p) - energy) for p, s in pairs) for i in range(2))
    delta = forcing = alignment = None
    if now is not None:
        p = centered(now)
        delta = _dot(p, p) - energy
        forcing = tuple(value * delta for value in coupling)
        # Is this vector confined to the weaker eigenspace? Use no angle tolerance.
        x, y = forcing
        if x == y == 0:
            alignment = 'zero'
        elif gap_squared == 0:
            alignment = 'isotropic'
        else:
            r, t = u * x + v * y, v * x - u * y
            if x * t != y * r:
                alignment = 'mixed'
            else:
                alignment = 'parallel' if x * r + y * t > 0 else 'orthogonal'

    return Contrast(cross, trace, (u, v), unforced, coupling, delta, forcing, alignment)
