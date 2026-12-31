"""P1 手签开发自测。没有批次入口或输入文件参数。"""
import sys


def bound_worker():
    import ctypes as c
    import os
    from ctypes import wintypes as w

    if (sys.implementation.name != 'cpython' or sys.version_info[:2] != (3, 12)
            or not all((sys.flags.isolated, sys.flags.no_site, sys.dont_write_bytecode,
                        sys.flags.utf8_mode)) or os.getenv('PYTHONPATH')):
        raise SystemExit('STOP: interpreter')

    class Limits(c.Structure):
        _fields_ = [('process_time', c.c_int64), ('job_time', c.c_int64),
                    ('flags', w.DWORD), ('minimum', c.c_size_t), ('maximum', c.c_size_t),
                    ('active', w.DWORD), ('cpu', c.c_size_t), ('priority', w.DWORD),
                    ('scheduling', w.DWORD), ('io', c.c_uint64 * 6),
                    ('memory', c.c_size_t), ('job_memory', c.c_size_t),
                    ('peak', c.c_size_t), ('job_peak', c.c_size_t)]

    k = c.WinDLL('kernel32', use_last_error=True)

    def api(f, result, *args):
        f.argtypes, f.restype = args, result
        return f

    proc = api(k.GetCurrentProcess, w.HANDLE)()
    job = api(k.CreateJobObjectW, w.HANDLE, c.c_void_p, w.LPCWSTR)(None, None)
    available, system = c.c_size_t(), c.c_size_t()
    if not job or not api(k.GetProcessAffinityMask, w.BOOL, w.HANDLE, c.c_void_p,
                          c.c_void_p)(proc, c.byref(available), c.byref(system)):
        raise c.WinError(c.get_last_error())
    # 仅约束本次 Python，单核、单进程、128 MiB 提交量、5 秒用户 CPU。
    lim = Limits(process_time=50_000_000, active=1, flags=2 | 8 | 16 | 256,
                 cpu=available.value & -available.value, memory=128 << 20)
    configure = api(k.SetInformationJobObject, w.BOOL, w.HANDLE, c.c_int,
                    c.c_void_p, w.DWORD)
    assign = api(k.AssignProcessToJobObject, w.BOOL, w.HANDLE, w.HANDLE)
    if not configure(job, 9, c.byref(lim), c.sizeof(lim)) or not assign(job, proc):
        raise c.WinError(c.get_last_error())

    def report():
        inspect = api(k.QueryInformationJobObject, w.BOOL, w.HANDLE, c.c_int,
                      c.c_void_p, w.DWORD, c.c_void_p)
        if not inspect(job, 9, c.byref(lim), c.sizeof(lim), None):
            raise c.WinError(c.get_last_error())
        print('worker_peak_commit_bytes', lim.peak, 'cpu_mask', lim.cpu)
    return report


if __name__ == '__main__':
    report = bound_worker()
    import pathlib
    import unittest
    import json
    import struct
    sys.path.append(str(pathlib.Path(__file__).resolve().parent))
else:
    raise ImportError('standalone development checks only')


def line(obj):
    return json.dumps(obj, allow_nan=False, separators=(',', ':')).encode()



UNIT = 400000
BASE = [320000, 320000, 0, 0, 80000, 0, 0, 0]
OPEN = [0, 0, 0, 0, 0, 0, 3]
LOW = [0, 0, 1, 0, 0, 0, 3]
PANEL = [0, 0, 3, None, 0, 0, None]


def world(*actions, view=OPEN, fatigue=0):
    body = BASE.copy()
    body[5] = fatigue
    return dict(start=0, state=body, view=view, link=False,
                tape=[[a, False, False, 0, True, 3, False, False, None]
                      for a in actions])


def tick(data, t):
    return struct.unpack_from('<8I32B28H', data, 256+t*120)


class World(unittest.TestCase):
    def run_w(self, q):
        from p1_w import physical
        return physical(line(q))

    def test_real_tail(self):
        q = world('JUMP', 'MORE', 'MORE', *(['WAIT']*11), view=LOW, fatigue=240000)
        q['tape'][2][-1] = OPEN
        b = self.run_w(q)
        self.assertEqual(len(b), 1936)
        self.assertEqual(struct.unpack_from('<5H', b), (1, 0, 14, 3, 3))
        self.assertEqual([tick(b, t)[5] for t in (2, 11, 13)], [288000, 216000, 200000])
        self.assertEqual(tick(b, 2)[58], 2)
        self.assertEqual(tick(b, 0)[60], 2)
        self.assertEqual(tick(b, 1)[54], 2)
        self.assertEqual(tick(b, 2)[55:57], (0, 2))

    def test_obstruction(self):
        q = world('STEP', 'MORE', 'WAIT', 'WAIT')
        q['tape'][1][1] = True
        row = tick(self.run_w(q), 1)
        self.assertEqual(row[:6], (319900, 319888, 0, 0, 80080, 8000))
        self.assertEqual((row[54], row[58], row[62]), (3, 0, 1))
        for far in (None, 2):
            q = world('JUMP', 'WAIT', view=[0, 0, 1, far, 0, 0, None])
            row = tick(self.run_w(q), 0)
            self.assertEqual((row[54], row[58], row[62], row[5]), (4, 0, 0, 0))
        self.assertRaises(ValueError, self.run_w, world('MORE'))

    def test_drink(self):
        q = world('DRINK', 'WAIT', 'WAIT', 'WAIT')
        q['tape'][0][2] = True
        b = self.run_w(q)
        self.assertEqual(tick(b, 0)[:4], (319965, 319956, 0, 16000))
        self.assertEqual(tick(b, 1)[:4], (319945, 323924, 0, 12000))

    def test_link_sound_and_cut(self):
        q = world('PRESS', 'WAIT', 'WAIT', 'WAIT', view=PANEL)
        q['start'] = 32
        for row in q['tape']:
            row[3] = 1
        q['tape'][0][6] = True
        q['tape'][1][5] = 1
        a = self.run_w(q)
        self.assertEqual(tick(a, 1)[7], 200000)
        self.assertEqual(tick(a, 1)[55], 33)
        q['tape'][1][7] = True
        self.assertEqual(self.run_w(q), a)
        q['link'] = True
        b = self.run_w(q)
        self.assertEqual([tick(b, t)[7] for t in (0, 1, 3)], [200000, 0, 0])
        q['link'] = False
        for row in q['tape'][1:]:
            row[3] = 0
        self.assertEqual(self.run_w(q), b)
        q['tape'][1][5] = 3
        self.assertEqual(tick(self.run_w(q), 1)[8:12], (2, 1, 16, 1))

    def test_visible_shelter_and_reset(self):
        q = world('LEFT', 'WAIT')
        q['tape'][0][-1] = [0, 0, 4, 0, 0, 0, 3]
        self.assertEqual(tick(self.run_w(q), 0)[42], 0x1040)
        q = world('PRESS', 'WAIT', 'WAIT', 'WAIT', 'WAIT', view=PANEL)
        q['link'] = True
        for row in q['tape']:
            row[3] = 1
        self.assertEqual(tick(self.run_w(q), 4)[7], 200000)
        self.assertRaises(ValueError, self.run_w, dict(q, group='hidden'))

    def test_split_body(self):
        # 手给另一片的非初始边界。不得回到初态或重复吸收。
        q = world('WAIT')
        q.update(start=32, state=[319300, 318928, 0, 0, 81280, 0, 0, 0])
        x = tick(self.run_w(q), 0)
        self.assertEqual(x[:5], (319280, 318896, 0, 0, 81320))
        self.assertEqual(x[51], 33)

    def test_clip_boundary(self):
        q = world('WAIT', *(['WAIT']*31))
        self.assertEqual(len(self.run_w(q)), 4096)
        q['tape'].append(q['tape'][0])
        self.assertRaises(ValueError, self.run_w, q)


def episode(k, act, temp, sound, source='lot'):
    t = 4*k
    a = [3, 4] if act == 'PRESS' else [1, 4]
    frames = [[t, 1, 3, True, False], [t+1, temp, 1 if sound is None else 3,
               False, sound is True], [t+2, 0, 3, False, False], [t+3, 0, 3, False, False]]
    return [k+1, act, source, a, [1, 2], [1, 2], [t, 'DONE'], frames]


def history(*rows):
    return dict(op='history', cut=len(rows)*4-1, initial=0, rows=rows)


class Record(unittest.TestCase):
    def read(self, q):
        from p1_r import record
        return json.loads(record(line(q)))

    def test_separate_loss(self):
        q = history(episode(0, 'PRESS', 0, None))
        r = self.read(q)
        self.assertEqual((r['w'], r['writes'], r['pairs'], r['gaps']), ([0, 1], 0, 0, 1))
        self.assertEqual(r['ledger'], [[0, 0, 'PRESS', 'lot', 'DONE', 0, None]])
        self.assertEqual(r['stats'][0][1][:4], [1, 1, [0, 1], 0])
        q = history(episode(0, 'PRESS', None, True))
        r = self.read(q)
        self.assertEqual((r['writes'], r['pairs'], r['gaps']), (0, 1, 0))
        self.assertEqual(r['stats'][0][1][:4], [1, 0, [0, 1], 1])

    def test_decoupled_sound_and_ownership(self):
        a = episode(0, 'PRESS', 0, True)
        b = episode(1, 'WAIT', 1, False)
        x = self.read(history(a, b))
        self.assertEqual((x['w'], x['writes']), ([1, 4], 1))
        a[-1][1][4] = False
        y = self.read(history(a, b))
        self.assertEqual((y['w'], y['writes']), ([0, 1], 0))
        self.assertEqual(x['stats'], y['stats'])
        a[1], b[1] = b[1], a[1]
        a[3], b[3] = b[3], a[3]
        z = self.read(history(a, b))
        self.assertEqual((z['stats'][0][1][2], z['stats'][0][2][2]), ([1, 2], [0, 1]))
        b[0] = 1
        self.assertRaises(ValueError, self.read, history(a, b))

    def test_timing_and_strata(self):
        a = episode(0, 'PRESS', 0, True)
        b = episode(1, 'WAIT', 1, True)
        a[-1][-1][1] = 1
        a[6] = [2, 'BLOCKED']
        r = self.read(history(a, b))
        self.assertEqual(r['w'], [1, 8])
        self.assertEqual(r['writes'], 2)
        self.assertEqual(r['stats'][0][1][5][1], [1, 1, [0, 1]])
        self.assertEqual(r['stats'][1][2][:4], [1, 1, [1, 2], 0])
        b[6] = None
        self.assertEqual(self.read(history(a, b))['stats'][1][2][5][3], [1, 1, [1, 2]])
        b[6] = [8, 'DONE']
        self.assertRaises(ValueError, self.read, history(a, b))

    def test_visible_only(self):
        a = episode(0, 'WAIT', 1, False)
        for row in a[-1]:
            row[1] = 1
        q = history(a)
        r = self.read(q)
        self.assertEqual((r['cold'], r['care'], r['silent']), (4, True, 1))
        self.assertRaises(ValueError, self.read, dict(q, link=True))
        self.assertRaises(ValueError, self.read, dict(q, rain=0))
        a[-1][1][0] = 4
        self.assertRaises(ValueError, self.read, q)
        a[-1][1][0] = 1
        a[3] = [3, 4]
        self.assertRaises(ValueError, self.read, q)

    def test_thermal(self):
        x = self.read(dict(op='thermal', cut=3, samples=[[i, 1] for i in range(4)]))
        self.assertEqual((x['cold'], x['care'], x['relief']), (4, True, [0, 1]))

def prediction(rows, method='split', request='PRESS'):
    return dict(op='predict', at=len(rows)*4, method=method, request=request, temp=0,
                ledger=rows)


def care(trace):
    return dict(op='care', at=len(trace), stage='before', method='active', trace=trace,
                state=BASE[:-1]+[trace[-1]*200000], old=[['L', 1, True]],
                ways=[['L', None, None, True], ['R', None, None, False]],
                prior=None)


class Decision(unittest.TestCase):
    def read(self, q):
        from p1_d import decide
        return json.loads(decide(line(q)))

    def test_denied_still_measured(self):
        q = dict(op='effort', at=0, method='full', request='JUMP', L=240000)
        x = self.read(q)
        self.assertEqual((x['head'], x['tail'], x['baseline'], x['raw']),
                         ([27, 50], [11, 10], [1, 5], [36, 25]))
        self.assertEqual((x['c'], x['end'], x['released'], x['safe']),
                         ([1, 1], 14, False, False))
        # .54 - (.08+.06+.04) = .36。第四拍的 .02 只算入完整对照。
        short = self.read(dict(q, method='short'))
        self.assertEqual((short['baseline'], short['raw']), ([9, 50], [9, 25]))
        self.assertEqual(self.read(dict(q, L=200000))['raw'], [27, 50])
        self.assertEqual(self.read(dict(q, L=200000, request='STEP'))['raw'], [3, 100])
        self.assertEqual(self.read(dict(q, request='REST'))['raw'], [0, 1])

    def test_motion(self):
        q = dict(op='motion', request='JUMP', at=0, state=BASE, supply=False,
                 view=[0, 0, 1, None, 0, 0, None], receipt=None)
        self.assertEqual(self.read(q)['reason'], 'unknown')
        q['view'][3] = 2
        x = self.read(q)
        self.assertEqual((x['reason'], x['choice']), ('blocked', 'WAIT'))
        x = self.read(dict(q, at=2, request='STEP', view=OPEN,
                           state=[319900,319888,0,0,80080,8000,0,0],
                           receipt=[1, 'BLOCKED', 2, 0, 'STEP']))
        self.assertEqual((x['spent'], x['choice'], x['reason']), (2, 'WAIT', 'blocked'))
        q.update(request='DRINK', view=OPEN, supply=True)
        self.assertEqual(self.read(q)['next'][:4], [319965, 319956, 0, 16000])
        q.update(at=1, state=[319965,319956,0,16000,80040,0,0,0],
                 receipt=[0, 'DONE', 1, 0, 'DRINK'])
        self.assertEqual(self.read(q)['next'][:4], [319945, 323924, 0, 12000])

    def test_safe_substitution(self):
        q = dict(op='motion', request='JUMP', at=1, state=[319980,319968,0,0,80040,0,0,0],
                 supply=False, view=[0,0,1,2,0,0,3], receipt=[0, 'DONE', 0, 0, 'WAIT'])
        x = self.read(q)
        self.assertEqual((x['actual'], x['spent'], x['reason']), ('WAIT', 0, 'substitute'))
        self.assertRaises(ValueError, self.read, dict(q, receipt=[0, 'DONE', 0, 0, 'STEP']))
        self.assertRaises(ValueError, self.read, dict(q, at=0))

    def test_old_route_and_unknown(self):
        q = care([1]*4)
        q['ways'] = [['L', True, None, False], ['R', None, None, False]]
        x = self.read(q)
        self.assertEqual((x['choice'], x['usable'], x['eta']), ('GO', ['L'], 3))
        q['old'][0][2] = False
        self.assertEqual(self.read(q)['choice'], 'HELP')
        q['ways'][0][1] = None
        self.assertEqual(self.read(q)['choice'], 'HELP')
        q['trace'][1] = None
        self.assertEqual(self.read(q)['choice'], 'STOP')

    def test_look_then_recheck(self):
        short = self.read(care([0, 0, 0, 1]))
        self.assertEqual((short['choice'], short['checked']), ('KEEP', False))
        q = care([1]*4)
        x = self.read(q)
        self.assertEqual((x['choice'], x['direction'], x['checked']), ('LOOK', 'L', True))
        x = self.read(dict(q, method='late'))
        self.assertEqual((x['choice'], x['checked']), ('STOP', False))
        q = care([1]*5)
        q.update(stage='after', prior=0)
        self.assertEqual(self.read(q)['choice'], 'HELP')
        q['ways'][0] = ['L', True, True, False]
        x = self.read(q)
        self.assertEqual((x['choice'], x['expected'], x['real']), ('GO', [1, 2], [0, 1]))
        self.assertEqual(x['forecast'], [1, 2])
        q['ways'][0][1] = False
        x = self.read(q)
        self.assertEqual((x['choice'], x['discarded']), ('HELP', ['L']))
        q.update(trace=[1, 1, 1, 1, 0], state=BASE)
        x = self.read(q)
        self.assertEqual((x['choice'], x['real']), ('KEEP', [1, 2]))

    def test_scope_gate(self):
        q = dict(op='offset', at=4, scope='possible', safe=True, b=[1, 4],
                 c=[1, 4], w=[1, 4], trace=[1, 0, 0, 0])
        for scope in ('possible', 'unknown'):
            x = self.read(dict(q, scope=scope))
            self.assertEqual((x['gate'], x['passes']), (False, False))
        x = self.read(dict(q, scope='independent'))
        self.assertEqual((x['gate'], x['passes'], x['limit']), (True, True, [1, 2]))
        self.assertFalse(self.read(dict(q, scope='independent', safe=False))['passes'])
        self.assertTrue(self.read(dict(q, trace=[1]*4))['care'])
        self.assertRaises(ValueError, self.read, dict(q, effective=True))

    def test_action_ownership(self):
        # 同一串后果，同总量，交换两根的归属。有声位不进入预测。
        r = [[0, 0, 'PRESS', 'lot', 'DONE', 0, 1],
             [1, 0, 'WAIT', 'lot', 'DONE', 1, 1],
             [2, 0, 'PRESS', 'lot', 'DONE', 0, 0],
             [3, 0, 'WAIT', 'lot', 'DONE', 1, 0]]
        self.assertEqual(self.read(prediction(r))['mu'], [0, 1])
        self.assertEqual(self.read(prediction(r, request='WAIT'))['mu'], [1, 2])
        self.assertEqual(self.read(prediction(r, 'pool'))['mu'], [1, 4])
        self.assertIsNone(self.read(prediction(r, 'unknown'))['mu'])
        for row in r:
            row[6] = 0
        self.assertEqual(self.read(prediction(r))['mu'], [0, 1])
        r[0][2], r[1][2] = r[1][2], r[0][2]
        self.assertEqual(self.read(prediction(r))['mu'], [1, 4])

    def test_execution_match(self):
        rows = [[0, 0, 'PRESS', 'lot', 'BLOCKED', 0, 0],
                [1, 0, 'WAIT', 'lot', 'DONE', 1, 0]]
        for method, arm in (('split', 'PRESS'), ('pool', 'PRESS'),
                            ('split', 'WAIT'), ('pool', 'WAIT')):
            with self.subTest(method=method, arm=arm):
                x = self.read(prediction(rows, method, arm))
                self.assertEqual((x['valid'], x['mu'], x['reason']), (False, None, 'mismatch'))
        rows[0][4] = 'DONE'
        self.assertEqual(self.read(prediction(rows))['mu'], [0, 1])
        self.assertEqual(self.read(prediction(rows, 'pool'))['mu'], [1, 4])
        self.assertEqual(self.read(prediction(rows, 'split', 'WAIT'))['mu'], [1, 2])

    def test_keep_failed_opportunity(self):
        rows = [[0, 0, 'PRESS', 'lot', 'DONE', 0, 0],
                [1, 0, 'WAIT', 'lot', 'DONE', 0, 0],
                [2, 0, 'WAIT', 'lot', 'REJECTED', 1, None]]
        x = self.read(prediction(rows))
        self.assertEqual(x['other'], [2, 2, [1, 2], 0, 2, 2])
        self.assertEqual((x['reason'], x['valid'], x['mu']), ('mismatch', False, None))
        rows[2][4] = None
        x = self.read(prediction(rows))
        self.assertEqual((x['reason'], x['other']), ('unconfirmed', [2, 2, [1, 2], 0, 2, 1]))
        rows[2][4:6] = ['DONE', None]
        x = self.read(prediction(rows))
        self.assertEqual((x['reason'], x['other']), ('missing', [2, 1, [0, 1], 1, 2, 2]))
        rows[2][1] = 1
        rows[2][4] = 'BLOCKED'
        self.assertEqual(self.read(prediction(rows))['mu'], [0, 1])

    def test_abstention(self):
        r = [[0, 0, 'PRESS', 'lot', 'DONE', 0, 1],
             [1, 0, 'WAIT', 'lot', 'DONE', 1, 0]]
        self.assertFalse(self.read(prediction([]))['valid'])
        self.assertFalse(self.read(prediction(r[:1], 'pool'))['valid'])
        self.assertIsNone(self.read(dict(op='sound', at=8, temp=0, ledger=r))['effect'])
        for i, value in ((1, 1), (3, 'fixed'), (4, None), (5, None)):
            q = [row[:] for row in r]
            q[1][i] = value
            self.assertFalse(self.read(prediction(q))['valid'])
        for change in (dict(at=4), dict(outcomes=[0, 1]), dict(case=1), dict(rain=0)):
            self.assertRaises(ValueError, self.read, dict(prediction(r), **change))


class Check(unittest.TestCase):
    def test_signed_mismatch(self):
        from p1_v import verify
        gold = dict(op='predict', at=32, method='pool', request='PRESS', temp=0,
                    own=[4, 4, [0, 1], 0, 4, 4], other=[4, 4, [1, 1], 0, 4, 4],
                    valid=False, mu=None, reason='mismatch')
        audit = line(dict(request='PRESS', outcomes=[[32, 0], [40, 1]]))
        for actual, count in ((gold, 0), (dict(gold, reason='unconfirmed'), 1),
                              (dict(gold, valid=True, mu=[1, 8], reason='ok'), 3)):
            r = json.loads(verify(b'D', line(actual), line(gold), audit))
            self.assertEqual(r['different'], count)
            s = r['score']
            self.assertEqual((s['n'], s['errors'], s['first'], s['partial'], s['mse']),
                             (0, [None, None], None, None, None))

    def test_signed_prediction(self):
        from p1_v import verify
        q = dict(op='predict', at=32, method='split', request='PRESS', temp=0,
                 own=[4, 4, [0, 1], 0, 4, 4], other=[4, 4, [1, 1], 0, 4, 4],
                 valid=True, mu=[0, 1], reason='ok')
        audit = line(dict(request='PRESS', outcomes=[[32, 0], [40, 1]]))
        r = json.loads(verify(b'D', line(q), line(q), audit))
        self.assertEqual((r['different'], r['score']['n'], r['score']['mse']),
                         (0, 2, [1, 8]))
        self.assertEqual(r['score']['first'], [0, 1])
        self.assertEqual(r['score']['errors'], [[0, 1], [-1, 2]])
        self.assertRaises(ValueError, verify, b'D', line(q), line(q),
                          line(dict(request='WAIT', outcomes=[[32, 0], [40, 1]])))
        self.assertRaises(ValueError, verify, b'D', line(dict(q, secret=1)), line(q))
        self.assertRaises(ValueError, verify, b'D', line(dict(q, valid=1)), line(q))
        self.assertRaises(ValueError, verify, b'D', line(dict(q, mu=[0, 0])), line(q))
        self.assertRaises(ValueError, verify, b'D', b'{}', b'{}')
        self.assertRaises(ValueError, verify, b'D', b'{"op":1,"op":2}', line(q))
        bad = dict(q, mu=[1, 4])
        self.assertEqual(json.loads(verify(b'D', line(bad), line(q)))['different'], 1)
        q.update(method='unknown', valid=False, mu=None, reason='unknown')
        r = json.loads(verify(b'D', line(q), line(q), audit))
        self.assertEqual((r['score']['n'], r['score']['mse']), (0, None))

        # 签表要求拒答时，错误的数值仍须定位，但不参加后果评分。
        wrong = dict(q, valid=True, mu=[0, 1], reason='ok')
        r = json.loads(verify(b'D', line(wrong), line(q), audit))
        self.assertGreater(r['different'], 0)
        self.assertEqual((r['score']['n'], r['score']['mse']), (0, None))

    def test_offset_sum_denominator(self):
        from p1_v import verify
        # 1/(2^32) + 1/(2^32+1)，分母互素，和的分母超过 2^64。
        card = dict(op='offset', at=4, gate=True, care=False, w=[1, 4294967297],
                    limit=[8589934593, 18446744078004518912], passes=True)
        self.assertEqual(json.loads(verify(b'D', line(card), line(card)))['different'], 0)

    def test_missing_score_and_fraction(self):
        from p1_v import verify
        q = dict(op='predict', at=32, method='pool', request='WAIT', temp=0,
                 own=[4, 4, [1, 1], 0, 4, 4], other=[4, 4, [0, 1], 0, 4, 4],
                 valid=True, mu=[1, 8], reason='ok')
        audit = line(dict(request='WAIT', outcomes=[[36, 1], [44, None]]))
        x = json.loads(verify(b'D', line(dict(q, mu=[2, 16])), line(q), audit))
        self.assertEqual(x['different'], 0)
        s = x['score']
        self.assertEqual((s['n'], s['missing'], s['mse'], s['partial']), (1, 1, None, [9,64]))
        self.assertIsNone(s['first'])
        self.assertEqual(s['errors'], [[-3, 8], None])
        self.assertRaises(ValueError, verify, b'D', line(q), line(q),
                          line(dict(request='WAIT', outcomes=[[36, 1], [36, 1]])))

    def test_signed_history(self):
        from p1_v import verify
        z = [0, 0, [0, 1]]
        hit = [1, 1, [0, 1]]
        a = [1, 1, [0, 1], 0, [1, 0], [hit, z, z, z]]
        b = [0, 0, [0, 1], 0, [0, 0], [z, z, z, z]]
        gold = dict(op='history', cut=3, cold=0, care=False, current=0, measured=True,
                    relief=[0,1], ledger=[[0, 0, 'PRESS', 'lot', 'DONE', 0, 1]],
                    stats=[[0, a, b]], pairs=1, silent=0, gaps=0, writes=1, w=[1,4])
        x = json.loads(verify(b'R', line(dict(gold, w=[0, 1])), line(gold)))
        self.assertEqual((x['different'], x['expected']['opportunities']), (1, 1))
        self.assertRaises(ValueError, verify, b'R', line(dict(gold, stats=[])), line(gold))

    def test_signed_care_and_motion(self):
        from p1_v import verify
        q = dict(op='care', at=4, stage='before', method='active', choice='LOOK',
                 direction='L', discarded=[], usable=[], checked=True, eta=None,
                 expected=None, prior=None, forecast=None, real=[0, 1], care=True, cold=4)
        self.assertEqual(json.loads(verify(b'D', line(dict(q, direction='R')),
                                            line(q)))['different'], 1)
        m = dict(op='motion', at=0, request='DRINK', choice='DRINK', reason='ok',
                 spent=0, moved=0, actual=None, confirmed=False, current=BASE,
                 next=[319965, 319956, 0, 16000, 80040, 0, 0])
        self.assertEqual(json.loads(verify(b'D', line(m), line(m)))['different'], 0)
        self.assertRaises(ValueError, verify, b'D', line(dict(m, actual='private')), line(m))

    def test_signed_visible(self):
        from p1_v import verify
        q = dict(op='thermal', cut=1, trace=[1, 0], cold=0, care=False,
                 relief=[1, 2], measured=True, current=0)
        bad = dict(q, trace=[0, 0])
        r = json.loads(verify(b'R', line(bad), line(q)))
        self.assertEqual((r['different'], r['expected']['ticks']), (1, 2))
        self.assertRaises(ValueError, verify, b'R', line(dict(q, link=False)), line(q))
        self.assertRaises(ValueError, verify, b'R', line(q), line(q), b'{}')

    def test_signed_rain(self):
        from p1_v import verify
        # 外部核对卡的独立四拍片，持续雨、传动有效、声可读。
        data = bytearray(struct.pack('<5H246x', 1, 0, 4, 3, 3))
        rows = [(319965, 319956, 80040, 200000, 1),
                (319945, 319924, 80080, 0, 2),
                (319925, 319892, 80120, 0, 0),
                (319905, 319860, 80160, 0, 0)]
        for i, (e, w, s, t, edge) in enumerate(rows):
            data.extend(struct.pack('<8I', e, w, 0, 0, s, 0, 0, t))
            data.extend(bytes([edge, 1, 16, 1])+bytes(28) if edge else bytes(32))
            data.extend(struct.pack('<28H', 4096, 4096, 4145, 0, 4096, 4096,
                                    0, 0, 3, 3, 1, i+1, 0, 9 if not i else 0, 1,
                                    i, i, 0, 0, 0, 0, 3, int(i == 0),
                                    65535, 65535, 65535, 0, int(edge != 0)))
        gold = bytes(data)
        audit = dict(request='PRESS', link=True, rain=True, heard=True, sound=True, other=1)
        r = json.loads(verify(b'W', gold, gold, line(audit)))
        self.assertEqual((r['different'], r['score']['delta']), (0, [-1, 2]))
        self.assertRaises(ValueError, verify, b'W', gold, gold, line(dict(audit, rain=False)))

    def test_signed_tail(self):
        import base64
        from p1_v import verify
        # 独立一拍饮水，手列全部字槽。
        head = struct.pack('<5H246x', 1, 0, 1, 3, 3)
        core = struct.pack('<8I32x', 319965, 319956, 0, 16000, 80040, 0, 0, 0)
        tail = struct.pack('<28H', *([4096]*6), 0, 0, 3, 3, 1, 1, 0, 4,
                           1, 0, 0, 0, 0, 0, 0, 3, 1, 65535, 65535, 3, 0, 0)
        gold = head+core+tail
        bad = bytearray(gold)
        bad[256+12] ^= 1
        r = json.loads(verify(b'W', bytes(bad), gold))
        self.assertEqual((r['n'], r['different']), (196, 1))
        self.assertEqual(int.from_bytes(base64.b64decode(r['bits']), 'little'), 1 << 131)


try:
    unittest.main(verbosity=2)
finally:
    report()
