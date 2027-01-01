"""只读输出字典：元组定长，列表为同型序列，? 为可缺值。"""
import p4_schema as s


def _opt(spec):
    return ('?', spec)


def _seq(n, spec):
    return [n, n, spec]


P, B, ROOT = 'p', 'b', 'r'
F = _opt(P)
H = (P, P)
REF = (26, ROOT, 3, 3)
GAPS = [0, 3, ('j', 'j')]
A = _seq(4, 27)
ACCOUNT = _seq(3, A)
PLAN = (4, 'wait cost gap advantage pay', F, P, ACCOUNT, _seq(2, (27, F, F)))
READ = 'stale isolation coverage seen unread'
BAD = 'unsafe isolation coverage time absent basis zero stale'
HOLD = (0, 'denied idle released busy')
PICK = (_opt(63), 4, _opt(3), 4)
RECALL = ([0, 4, 27], _opt((3, 26)), _opt(REF))
CONTENT = (REF, (F, F), (P, P), F, _opt('share'), 15)
ADOPT = (15, _opt(H), _opt(B))
CONFIRM = (4, 'prepare issue cancel stale fallback', P, _opt(PLAN))
D = {
    'pick': PICK, 'reserve': PICK, 'recall': RECALL, 'wrecall': RECALL,
    'content': CONTENT, 'wcontent': CONTENT, 'adopt': ADOPT, 'wadopt': ADOPT,
    'chance': (129, _opt(128), P), 'hold': HOLD, 'whold': HOLD,
    'pay': (10, 'probe off short changed side late unsafe cost wait known gap advantage blocked tried support',
            15, A, [0, 6, (10, A, 20, F, F, B)], P),
    'review': (10, 'occupy basis margin permit cancel changed'), 'first': (4, 'first cancel'),
    'second': (4, 'failed changed lock second'),
    'compare': (6, BAD+' wait cost gap advantage pay look tie lower', F, F, P, 2, F,
                [0, 2, 27], PLAN, [0, 3, PLAN], 15),
    'check': (6, BAD+' look'), 'read': (_opt(1), READ, P),
    'again': (4, BAD+' wait cost gap advantage pay', P, P, READ, PLAN, 15),
    'prepare': CONFIRM, 'issue': CONFIRM,
}
R = {
    'catalog': ([0, 129, (255, 128)], 129, 32, 97, 129),
    'repeat': (128, 128, 128, P, [0, 128, ROOT]),
    'forecast': (12, _seq(3, _opt(12)), _seq(3, _opt(_seq(5, P)))),
    'score': (_seq(5, _seq(3, _seq(8, 27))), _seq(2, (7, 63, 63)), _seq(3, 12),
              _seq(3, _opt('err')), _seq(3, B), _opt(2), A, H, _seq(5, _seq(3, 27)),
              _opt((26, 4, _opt(4))), [0, 27, (ROOT, 6, _opt(1), 15)]),
    'pair': ([0, 20, (79, 79, 15, B)], [0, 40, (79, 'edge')], [0, 3, (79, 'edge')],
             [1, 20, (ROOT, 3, 10, 4, _opt(4))], [0, 4, (3, A, (20, 20), F)],
             _opt('share'), (H, H), [0, 11, (10, 20, 20, 20, _seq(5, 20), A, 20, 20)],
             _seq(2, _opt((ROOT, 'edge', 3))), B),
}


def _walk(x, spec, path, out):
    if type(spec) is tuple and spec[0] == '?':
        if x is None:
            out[path] = None
            return
        spec = spec[1]
    if type(spec) is tuple:
        for i, sub in enumerate(s.arr(x, len(spec))):
            _walk(sub, spec[i], path+(i,), out)
        return
    if type(spec) is list:
        for i, sub in enumerate(s.arr(x, spec[0], spec[1])):
            _walk(sub, spec[2], path+(i,), out)
        if not x:
            out[path] = ()
        return
    if type(spec) is int:
        s.num(x, spec)
    elif spec is None:
        s.need(x is None)
    elif spec == B:
        s.flag(x)
    elif spec == ROOT:
        s.root(x)
    elif spec == 'j':
        s.num(x, 3, 1)
    elif spec == 'edge':
        s.num(x, 4, 1)
    elif spec in (P, 'share', 'err'):
        s.fraction(x, 1 << 192, {'p': 1, 'err': 2, 'share': 1 << 64}[spec])
        x = tuple(x)
    else:
        s.enum(x, spec)
    out[path] = (type(x), x) if x is not None else None


def _work(x):
    stage, reason, _ = s.arr(x, 3)
    s.num(stage, 4)
    names = ('off changed conflict', 'offsets', 'roles', 'gaps', 'sketch')
    payload = (None, (3, 3), (4, 3, 3, 3), GAPS, (3, ROOT, 4, 3, GAPS, P, None))
    return (4, names[stage], payload[stage])


def _summary(op, x):
    if op == 'pair':
        return [len(x[3]), len(x[0]), len(x[2]), [r[1:3] for r in x[7]]]
    if op == 'score':
        return [x[2], [r[:2] for r in x[0][0]], len(x[10])]
    if op == 'catalog':
        return x[1:]
    if op == 'repeat':
        return x[:3]
    if op == 'forecast':
        return x[:2]
    if op == 'chance':
        return [x[0]]
    if op in ('recall', 'wrecall'):
        return x[0]
    if op in ('pick', 'reserve'):
        return [x[1]]
    if op == 'pay':
        return [x[3][:2], [a[1][:2] for a in x[4]]]
    if op == 'compare':
        return [[[a[0], a[1]] for a in plan[4]] for plan in [x[8]]+x[9]]
    if op == 'again':
        return [a[:2] for a in x[5][4]]
    return None


def positions(port, data):
    q = s.card(data)
    op, at, v, x = q['op'], q['at'], q['v'], q['x']
    k, f = divmod(at, 4)
    if port == b'R':
        s.need(op in R)
        spec = R[op]
        s.need(f == (1 if op == 'forecast' else 3))
        s.need(k < {'catalog': 129, 'repeat': 128, 'pair': 20, 'score': 27, 'forecast': 27}[op])
    else:
        s.need(op in D or op == 'work')
        spec = _work(x) if op == 'work' else D[op]
        if op not in ('hold', 'whold', 'review', 'second'):
            expected = (1 if op in ('content', 'wcontent', 'read', 'issue') else
                        2 if op in ('adopt', 'wadopt') else
                        3 if op in ('work', 'pay', 'compare', 'again') else 0)
            s.need(f == expected)
        if op == 'second':
            s.need(f > 0)
        if op in ('check', 'read', 'again'):
            s.need(k >= s.PUBLISH+1 and v in ('base', 'left'))
    if op in ('chance', 'catalog'):
        s.enum(v, s.CAT)
    elif op == 'repeat':
        s.enum(v, 'base')
    elif op in ('score', 'forecast', 'reserve', 'wrecall', 'wcontent', 'wadopt', 'compare',
                'check', 'read', 'again', 'prepare', 'issue', 'whold'):
        s.enum(v, s.WINDOW)
        s.need(k <= 27)
    else:
        s.enum(v, s.COMBO)
        s.need(k <= 20)
    out = {(0,): op, (1,): v, (2,): at}
    _walk(x, spec, (3,), out)
    return out, [sum(a is None for a in out.values()), _summary(op, x)]
