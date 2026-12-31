"""独立、无参数的开发小例；每口仅使用手填常量。"""
import sys
import os
import ctypes as ct
from ctypes import wintypes as wt
import time


class Limits(ct.Structure):
    _fields_ = [('process_time', ct.c_int64), ('job_time', ct.c_int64),
                ('flags', wt.DWORD), ('minimum', ct.c_size_t), ('maximum', ct.c_size_t),
                ('active', wt.DWORD), ('cpu', ct.c_size_t), ('priority', wt.DWORD),
                ('scheduling', wt.DWORD), ('io', ct.c_uint64 * 6),
                ('memory', ct.c_size_t), ('job_memory', ct.c_size_t),
                ('peak', ct.c_size_t), ('job_peak', ct.c_size_t)]


class Counters(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('faults', wt.DWORD), ('peak_ws', ct.c_size_t),
                ('ws', ct.c_size_t), ('pools', ct.c_size_t * 4), ('commit', ct.c_size_t),
                ('peak_commit', ct.c_size_t), ('private', ct.c_size_t)]


def limit_self():
    if (sys.platform != 'win32' or sys.implementation.name != 'cpython'
            or sys.version_info[:2] != (3, 12) or ct.sizeof(ct.c_void_p) != 8
            or not all((sys.flags.isolated, sys.flags.no_site, sys.dont_write_bytecode,
                        sys.flags.utf8_mode)) or os.getenv('PYTHONPATH') or len(sys.argv) != 1):
        raise SystemExit('STOP: environment')
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    handle, ptr, size, dw = wt.HANDLE, ct.c_void_p, ct.c_size_t, wt.DWORD

    def api(name, restype, *args):
        f = getattr(kernel, name)
        f.restype, f.argtypes = restype, args
        return f

    def check(ok):
        if not ok:
            raise SystemExit(('STOP: limits', ct.get_last_error()))

    ref = ct.byref
    process = api('GetCurrentProcess', handle)()
    job = api('CreateJobObjectW', handle, ptr, ptr)(None, None)
    check(job)
    affinity = api('GetProcessAffinityMask', wt.BOOL, handle, ptr, ptr)
    available, system = size(), size()
    check(affinity(process, ref(available), ref(system)))
    cpu = available.value & -available.value
    check(cpu)
    cap = 128 << 20
    flags = 2 | 8 | 16 | 256 | 512
    lim = Limits(process_time=50_000_000, flags=flags, active=1, cpu=cpu,
                 memory=cap, job_memory=cap)
    check(api('SetInformationJobObject', wt.BOOL, handle, dw, ptr, dw)(
        job, 9, ref(lim), ct.sizeof(lim)))
    check(api('AssignProcessToJobObject', wt.BOOL, handle, handle)(job, process))
    check(api('SetProcessWorkingSetSizeEx', wt.BOOL, handle, size, size, dw)(
        process, 1 << 20, cap, 4))
    query = api('QueryInformationJobObject', wt.BOOL, handle, dw, ptr, dw, ptr)
    read_ws = api('GetProcessWorkingSetSizeEx', wt.BOOL, handle, ptr, ptr, ptr)
    read_mem = api('K32GetProcessMemoryInfo', wt.BOOL, handle, ptr, dw)

    def report():
        low, high, mode = size(), size(), dw()
        now, mem = Limits(), Counters(size=ct.sizeof(Counters))
        check(query(job, 9, ref(now), ct.sizeof(now), None))
        check(read_ws(process, ref(low), ref(high), ref(mode)))
        check(affinity(process, ref(available), ref(system)))
        check(read_mem(process, ref(mem), mem.size))
        check(now.flags & flags == flags and now.active == 1 and available.value == cpu
              and now.cpu == cpu and now.memory == now.job_memory == cap
              and now.process_time == lim.process_time and mode.value & 4 and high.value == cap)
        peak = max(now.peak, now.job_peak, mem.peak_commit, mem.commit, mem.private)
        print('cpu_mask', cpu, 'limit', cap, 'peak_ws', mem.peak_ws, 'ws', mem.ws,
              'peak_commit', peak, 'cpu_s', time.process_time(),
              'wall_s', round(time.monotonic() - START, 6), flush=True)
        check(0 < mem.ws <= mem.peak_ws < cap and 0 < peak < cap)
    report()
    return report


if __name__ != '__main__':
    raise ImportError('standalone only')
START = time.monotonic()
report = limit_self()
import unittest
import json
import struct
import base64
sys.path.append(os.path.dirname(os.path.abspath(__file__)))


def raw(obj):
    return json.dumps(obj, separators=(',', ':')).encode('ascii')


class World(unittest.TestCase):
    def test_slice(self):
        try:
            from p2_w import physical
        except ModuleNotFoundError as err:
            self.fail(str(err))
        q = dict(pos=[4, 4, 0], start=32, body=[319360, 318976, 81280],
                 tape=[[2, 0, 1, 255], [3, 1, 0, 247], [0, None, None, 255]])
        blob = physical(raw(q))
        print('W short', len(raw(q)), len(blob))
        self.assertEqual(struct.unpack_from('<5H', blob), (1, 32, 12, 3, 2))
        self.assertEqual(struct.unpack_from('<8I', blob, 256),
                         (319325, 318932, 0, 0, 81320, 0, 0, 0))
        self.assertEqual(blob[288:292], bytes([1, 1, 16, 1]))
        self.assertEqual(blob[408:412], bytes([2, 1, 17, 1]))
        self.assertEqual(blob[888:920], bytes(32))
        tail = lambda t: struct.unpack_from('<28H', blob, 320 + 120*t)
        self.assertEqual(tail(0)[11:16], (9, 0, 2, 1, 32))
        self.assertEqual([tail(t)[22] for t in (0, 1, 4, 5, 8)], [1, 1, 1, 0, 0])
        self.assertEqual(tail(5)[9], 1)
        self.assertEqual(tail(8)[27], 0)
        self.assertEqual(len(physical(raw(dict(q, tape=[[0, None, None, 255]]*8)))), 4096)
        for bad in (dict(q, start=31), dict(q, tape=[[0, 0, None, 255]]),
                    dict(q, tape=[[True, 1, 1, 255]]), dict(q, body=[320000]*3),
                    dict(q, label=1), dict(q, tape=[[1, 0, 0, 255]]*9)):
            self.assertRaises(ValueError, physical, raw(bad))


class History(unittest.TestCase):
    def test_last_start(self):
        from p2_r import record
        quiet = [0, 0, 0, 255, None, None]
        operation = [3, 0, 1, 255, 1, 0]
        q = dict(k=3, at='last_start', rows=[quiet, operation, quiet])
        req = raw(q)
        out = record(req)
        a = json.loads(out)
        self.assertEqual((a['k'], a['stats_k'], a['trace']), (3, 2, [8160, 57315, 8160]))
        self.assertEqual(a['K'][0][:3], [1, 1, 0])
        self.assertEqual(a['m'], [0, 0, 1, 0])
        self.assertEqual(a['h'][2], [[1, 2]]*2)
        print('R frozen', len(req), len(out))
        # 另一份普通卡以已完等待结账。
        end = json.loads(record(raw(dict(k=2, rows=[operation, quiet]))))
        self.assertEqual((end['k'], end['stats_k']), (2, 2))
        self.assertEqual(end['K'][0][:3], [1, 1, 0])
        self.assertEqual(end['h'][2], [[1, 4]]*2)
        for bad in (dict(q, k=0, rows=[]), dict(q, rows=[quiet, quiet, operation]),
                    dict(q, k=1, rows=[[0, 0, 0, 247, None, None]]),
                    dict(q, at=True), dict(q, at='earlier'), dict(q, stats_k=2),
                    dict(q, k=2), dict(q, k=True)):
            self.assertRaises(ValueError, record, raw(bad))

    def test_repeated_one_side(self):
        from p2_r import record
        # 一边持续出同一声，最后一次为定向。单个长前缀检查两个不同窗口。
        rows = [[2, 0, 1, 255, 1, 0]]*32 + [[1, 0, 1, 255, 0, 0], [2, 1, 1, 255, 1, 0]]
        req = raw(dict(k=34, rows=rows))
        out = record(req)
        r = json.loads(out)
        self.assertEqual((r['roots'][0], r['roots'][-1]), (2, 33))
        self.assertEqual(r['m'], [1, 0, 31, 0])
        self.assertEqual(r['eligible'], [False]*4)
        self.assertEqual(r['K'][2][0], 32)
        self.assertEqual(r['Q'], [[0, 1]]*2)
        print('R repeated', len(req), len(out))

    def test_visible(self):
        try:
            from p2_r import record
        except ModuleNotFoundError as err:
            self.fail(str(err))
        rows = [[0, 0, 0, 255, None, None], [4, 0, 1, 255, 1, 0],
                [1, 0, 1, 255, 0, 1]]
        req = raw(dict(k=3, rows=rows))
        out = record(req)
        print('R short', len(req), len(out))
        r = json.loads(out)
        self.assertEqual(r['pairs'], [6, 9])
        self.assertEqual(r['roots'], [2, 3])
        self.assertEqual((r['m'], r['support']), ([0, 1, 1, 0], [1, 1]))
        self.assertEqual(r['eligible'], [False, True, True, False])
        self.assertEqual([r[x] for x in ('L0', 'L1', 'rho')], [[1, 6], [1, 4], [1, 5]])
        self.assertEqual(r['h'][2], [[1, 4], [1, 4]])
        self.assertEqual(r['tau'][2], [[3, 20], [3, 20]])
        self.assertEqual(r['Q'], [[1, 8], [1, 8]])
        self.assertEqual(r['K'][0][:6], [1, 1, 0, 1, 0, [0, 0, 0, 0, 1]])
        self.assertEqual(r['K'][4][-1], [0, 0, 1, 0, 0])
        extended = rows + [[3, 1, 1, 255, 1, 0], [2, 0, 1, 255, 1, None],
                           [2, 0, 1, 247, 1, None]]
        r = json.loads(record(raw(dict(k=6, rows=extended))))
        self.assertEqual(r['pairs'], [6, 9, 14])
        self.assertEqual(r['roots'], [2, 3])
        self.assertEqual(r['K'][2][:6], [2, 1, 1, 2, 0, [0, 0, 0, 0, 1]])
        self.assertEqual(r['K'][3][-1], [0, 0, 1, 0, 0])
        self.assertEqual(r['h'][2], [[5, 32], [21, 32]])
        self.assertEqual(json.loads(record(b'{"k":0,"rows":[]}'))['Q'], None)
        for bad in (dict(k=2, rows=rows), dict(k=3, rows=rows, route=0),
                    dict(k=1, rows=[[4, 0, 1, 247, 1, 0]]),
                    dict(k=1, rows=[[0, 1, 0, 255, None, None]])):
            self.assertRaises(ValueError, record, raw(bad))


class Decision(unittest.TestCase):
    def ask(self, **q):
        try:
            from p2_d import decide
        except ModuleNotFoundError as err:
            self.fail(str(err))
        return json.loads(decide(raw(q)))

    def test_empty_base(self):
        # 无近对：没有方向、没有可投的目标，随机位不产生采纳资格。
        q = dict(k=2, f=1, mode='base', piece=None, m=[0, 0, 0, 0])
        a = self.ask(**q)
        self.assertEqual(a, dict(q, comparable=False, result=False, why='empty',
                                 totals=[0, 0], raw=[None, None], smooth=[None, None]))
        p = dict(q, f=2, v=[0, 1])
        b = self.ask(**p)
        self.assertEqual(b, dict(p, comparable=False, result=False, why='empty',
                                 n=0, rho=[0, 1], threshold=None))
        print('D empty', len(raw(q)), len(raw(a))+1, len(raw(p)), len(raw(b))+1)
        for bad in (dict(q, m=[0, 0, False, 0]), dict(q, m=[1, 0, 0, 0]),
                    dict(q, piece=0), dict(q, wait=[0, 0, 0]), dict(p, h=None),
                    dict(p, passed=False), dict(p, mode='flat'), dict(p, f=3),
                    dict(p, piece=1, h=[[0, 1]]*2), dict(p, v=[False, 1])):
            self.assertRaises(ValueError, self.ask, **bad)

    def test_adopt(self):
        q = dict(k=3, f=2, mode='base', piece=6, m=[0, 1, 1, 0],
                 h=[[1, 4], [1, 4]], v=[3, 20])
        a = self.ask(**q)
        self.assertEqual(a['threshold'], [[3, 20], [3, 20]])
        self.assertFalse(a['result'])
        self.assertTrue(self.ask(**dict(q, v=[3067, 20480]))['result'])
        self.assertFalse(self.ask(**dict(q, v=[3077, 20480]))['result'])
        self.assertIsNone(self.ask(**dict(q, v=[1, 8], h=[[1, 4], [3, 8]]))['result'])
        self.assertFalse(self.ask(**dict(q, m=[0, 0, 1, 0], v=[0, 1]))['result'])
        self.assertRaises(ValueError, self.ask, **dict(q, passed=True))
        self.assertRaises(ValueError, self.ask, **dict(q, h=[[1, 4], [1, 3]]))
        flat = dict(k=6, f=2, mode='flat', piece=9, m=[2, 1, 0, 2], v=[1, 8],
                    h=[[[3, 64]]*2, [[1, 16]]*2, [[0, 1]]*2, [[3, 8]]*2])
        ans = self.ask(**flat)
        self.assertEqual(ans['threshold'], [[101, 640]]*2)
        self.assertTrue(ans['result'])
        print('D flat', len(raw(flat)), len(raw(ans))+1)

    def test_control(self):
        q = dict(k=4, f=2, mode='control', piece=4, wait=[1, 0, 0],
                 methods=[[0, 0, 0, 0], [1, 0, 1, 1], [1, 0, 0, 0], [0, 0, 0, 0]])
        self.assertTrue(self.ask(**q)['result'])
        self.assertFalse(self.ask(**dict(q, wait=[1, 0, 1]))['result'])
        self.assertIsNone(self.ask(**dict(q, wait=[0, 0, 0]))['result'])
        self.assertRaises(ValueError, self.ask, **dict(q, rho=[1, 2]))
        self.assertRaises(ValueError, self.ask, **dict(q, wait=[3, 0, 1]))

    def test_payment(self):
        q = dict(k=4, f=3, mode='base', piece=4, action=4, wait=[1, 0, 0],
                 method=[1, 0, 1, 1], z=[1, 2], b=[3, 8])
        a = self.ask(**q)
        self.assertEqual(a['d'], [1, 2])
        self.assertEqual(a['c'], [1, 4])
        self.assertFalse(a['result'])
        self.assertFalse(self.ask(**dict(q, z=[2049, 4096]))['result'])
        p = dict(q, z=[2047, 4096])
        self.assertTrue(self.ask(**p)['result'])
        self.assertFalse(self.ask(**dict(p, b=[1, 4]))['result'])
        self.assertFalse(self.ask(**dict(p, b=[1023, 4096]))['result'])
        self.assertTrue(self.ask(**dict(p, b=[1025, 4096]))['result'])
        self.assertEqual(self.ask(**dict(p, action=2))['c'], [1, 2])
        self.assertEqual(self.ask(**dict(p, wait=[0, 0, 0]))['why'], 'no_wait')
        self.assertIsNone(self.ask(**dict(p, wait=[1, 1, 0]))['result'])
        self.assertFalse(self.ask(**dict(p, method=[1, 0, 1, 0]))['result'])
        self.assertRaises(ValueError, self.ask, **dict(p, w=[0, 1]))
        self.assertRaises(ValueError, self.ask, **dict(p, method=[1, 0, 0, 1]))

    def test_lookup(self):
        card = dict(k=4, f=0, mode='base', book=[3, 4, 11], g=[0, 1], u=[1, 3])
        self.assertEqual(self.ask(**card)['piece'], 4)
        self.assertEqual(self.ask(k=3, f=0, mode='recent', done=[[1, 4], [2, 2]])['action'], 2)
        self.assertEqual(self.ask(k=3, f=0, mode='off')['why'], 'off')
        self.assertEqual(self.ask(**dict(card, book=[]))['why'], 'empty')
        for bad in (dict(card, book=[3, 4, 16]), dict(card, book=[3, 4, 5]),
                    dict(card, u=[2, 6]), dict(card, g=[1, 1]), dict(card, case=1)):
            self.assertRaises(ValueError, self.ask, **bad)

    def test_rows(self):
        q = dict(k=7, f=1, mode='base', piece=0, m=[1, 0, 4, 2])
        # 1 > 4/6，平滑后 2/3 > 5/8。换成 5/7 后平滑打平。
        self.assertTrue(self.ask(**q)['result'])
        self.assertFalse(self.ask(**dict(q, k=8, m=[1, 0, 5, 2]))['result'])
        self.assertFalse(self.ask(**dict(q, m=[1, 1, 1, 1]))['result'])
        self.assertEqual(self.ask(**dict(q, m=[1, 0, 0, 0]))['why'], 'one_row')
        self.assertRaises(ValueError, self.ask, **dict(q, wait=[1, 0, 0]))
        self.assertRaises(ValueError, self.ask, **dict(q, mode='off'))


class Check(unittest.TestCase):
    def check_pair(self, port, sealed, signed):
        try:
            from p2_v import verify
        except ModuleNotFoundError as err:
            self.fail(str(err))
        blob = verify(port, sealed, signed)
        self.assertLessEqual(len(blob), 4096)
        return json.loads(blob)

    def test_frozen_schema(self):
        # 独立手填：A0 见 00，末次等待已交付，统计只取首段。
        none = [0, 0, 0, 0, 0, [0]*5, [0]*5]
        op = [1, 1, 0, 1, 0, [1, 0, 0, 0, 0], [1, 0, 0, 0, 0]]
        wait = [1, 1, 0, 1, 0, [0, 0, 0, 0, 1], [0, 0, 0, 0, 1]]
        zero = [[0, 1]]*2
        q = dict(k=2, stats_k=1, trace=[49121, 8160], pairs=[0], roots=[1],
                 m=[1, 0, 0, 0], support=[1, 0], eligible=[False]*4,
                 L0=[1, 2], L1=[1, 2], rho=[0, 1], h=[[[1, 2]]*2]+[zero]*3,
                 tau=[zero]*4, Q=zero, K=[none, op]+[none]*3)
        end = dict(q, stats_k=2, h=[[[1, 4]]*2]+[zero]*3, K=[wait, op]+[none]*3)
        v = self.check_pair(b'R', raw(q), raw(end))
        self.assertEqual((v['observed']['k'], v['observed']['stats_k']), (2, 1))
        self.assertEqual(v['expected']['stats_k'], 2)
        self.assertEqual(v['observed']['complete'], [0, 1, 0, 0, 0])
        self.assertEqual(v['expected']['complete'], [1, 1, 0, 0, 0])
        self.assertGreater(v['different'], 0)
        print('V R frozen/end', len(raw(q)), len(raw(end)), len(raw(v))+1)
        for bad in (dict(q, stats_k=True), dict(q, stats_k=0), dict(q, stats_k=3),
                    dict(q, trace=[49121]), dict(q, trace=[49121, 7904]),
                    dict(q, trace=[49121, 16354]), dict(q, roots=[2]),
                    dict(q, m=[0, 1, 0, 0]), dict(q, support=[0, 1]),
                    dict(q, K=end['K']), dict(q, K=[op]+[none]*4),
                    dict(q, h=end['h']), dict(end, K=q['K'])):
            self.assertRaises(ValueError, self.check_pair, b'R', raw(bad), raw(bad))

    def test_record_schema(self):
        empty = [0, 0, 0, 0, 0, [0]*5, [0]*5]
        idle = [1, 1, 0, 1, 0, [0, 0, 0, 0, 1], [0, 0, 0, 0, 1]]
        zero = [[0, 1]]*2
        q = dict(k=1, stats_k=1, trace=[8160], pairs=[], roots=[], m=[0]*4, support=[0, 0],
                 eligible=[False]*4, L0=[1, 1], L1=[1, 1], rho=[0, 1], h=[zero]*4,
                 tau=[zero]*4, Q=None, K=[idle]+[empty]*4)
        same = self.check_pair(b'R', raw(q), raw(q))
        self.assertEqual(same['different'], 0)
        self.assertEqual(same['expected']['complete'], [1, 0, 0, 0, 0])
        other = dict(q, k=0, stats_k=0, trace=[], K=[empty]*5)
        v = self.check_pair(b'R', raw(other), raw(q))
        self.assertEqual(v['missing'], 1)
        self.assertEqual(v['extra'], 1)
        for bad in (dict(q, eligible=[0]*4), dict(q, rho=[0, 2]), dict(q, trace=[7]),
                    dict(q, Q=zero), dict(q, h=[zero]*3), dict(q, extra=1)):
            self.assertRaises(ValueError, self.check_pair, b'R', raw(bad), raw(q))

    def test_empty_projection(self):
        direction = dict(k=1, f=1, mode='base', piece=None, m=[0]*4, totals=[0, 0],
                         raw=[None, None], smooth=[None, None], comparable=False,
                         result=False, why='empty')
        adoption = dict(k=1, f=2, mode='base', piece=None, m=[0]*4, n=0, v=[1, 4],
                        rho=[0, 1], threshold=None, comparable=False, result=False, why='empty')
        one = dict(direction, piece=2, m=[0, 0, 1, 0], totals=[1, 0], raw=[[1, 1], None],
                   smooth=[[2, 3], [1, 2]], why='one_row')
        for card in (direction, adoption):
            v = self.check_pair(b'D', raw(card), raw(card))
            self.assertEqual(v['different'], 0)
            self.assertEqual(v['observed']['support'], [0, 0])
            self.assertEqual(v['expected']['n'], 0)
        self.assertRaises(ValueError, self.check_pair, b'D', raw(one), raw(direction))
        self.assertRaises(ValueError, self.check_pair, b'D', raw(direction), raw(one))
        for bad in (dict(direction, totals=[False, 0]), dict(direction, smooth=[[1, 2]]*2),
                    dict(direction, piece=1), dict(direction, why='one_row'),
                    dict(one, piece=1), dict(one, m=[0]*4, totals=[0, 0], raw=[None]*2),
                    dict(adoption, n=False), dict(adoption, m=[0, 1, 0, 0]),
                    dict(adoption, rho=[False, 1]), dict(adoption, threshold=[[0, 1]]*2),
                    dict(adoption, comparable=True), dict(adoption, result=0)):
            self.assertRaises(ValueError, self.check_pair, b'D', raw(bad), raw(bad))

    def test_decision_schema(self):
        q = dict(k=3, f=3, mode='flat', piece=2, action=2, method=[1, 0, 1, 1],
                 wait=[1, 0, 0], m=1, d=[1, 2], interval=[[1, 2]]*2, z=[1, 8],
                 advantage=True, busy=2, c=[1, 2], b=[3, 4], afford=True,
                 comparable=True, result=True, why='advantage')
        v = self.check_pair(b'D', raw(dict(q, d=[1, 3])), raw(q))
        self.assertEqual(v['different'], 1)
        self.assertEqual(v['expected']['complete'], [1, 1])
        self.assertEqual(v['extra'], 0)
        for bad in (dict(q, method=[True, 0, 1, 1]), dict(q, result=1),
                    dict(q, z=[2, 4]), dict(q, why='other'), dict(q, approved=True)):
            self.assertRaises(ValueError, self.check_pair, b'D', raw(bad), raw(q))
        self.assertRaises(ValueError, self.check_pair, b'D', b'{}', raw(q))
        self.assertRaises(ValueError, self.check_pair, 'D', raw(q), raw(q))
        print('V D', len(raw(q)), len(raw(v))+1)

    def test_projection(self):
        a = dict(k=4, f=0, mode='recent', n=1, piece=None, root=3, action=2,
                 comparable=True, result=True, why='recent')
        b = dict(k=2, f=1, mode='base', piece=3, m=[0, 0, 0, 1], totals=[1, 0],
                 raw=[[1, 1], None], smooth=[[2, 3], [1, 2]], comparable=False,
                 result=False, why='one_row')
        c = dict(k=3, f=2, mode='base', piece=3, m=[1, 0, 0, 1], n=2, rho=[1, 5],
                 threshold=[[1, 8], [7, 40]], v=[1, 8], comparable=False,
                 result=None, why='uncertain')
        d = dict(k=3, f=2, mode='control', piece=1, methods=[[1, 0, 1, 1]]+[[0]*4]*3,
                 wait=[0, 1, 0], comparable=False, result=None, threshold=None, why='no_wait')
        for q in (a, b, c, d):
            self.assertEqual(self.check_pair(b'D', raw(q), raw(q))['different'], 0)
        for bad in (dict(a, why='off'), dict(b, raw=[[1, 1], [0, 1]]),
                    dict(c, result=True), dict(d, comparable=True)):
            self.assertRaises(ValueError, self.check_pair, b'D', raw(bad), raw(bad))

    def test_envelope(self):
        from p2_d import decide
        for data in (b'{"k":3,"k":0,"f":0,"mode":"off"}',
                     b'{"k":0.0,"f":0,"mode":"off"}', b'{}\n{}', b' ' * 4097,
                     b'{"k":NaN,"f":0,"mode":"off"}', bytearray(b'{}')):
            self.assertRaises(ValueError, decide, data)

    def test_binary(self):
        header = struct.pack('<5H', 1, 0, 4, 3, 2) + bytes(246)
        parts = [header]
        for f, (e, w, s) in enumerate(((319980, 319968, 80040), (319960, 319936, 80080),
                                       (319940, 319904, 80120), (319920, 319872, 80160))):
            parts.append(struct.pack('<8I32x28H', e, w, 0, 0, s, 0, 0, 0,
                                     4096, 4096, 4145, 0, 4096, 4096, 0, 0, 3, 3, 1,
                                     1, f, 0, 1, f, f, 0, 1, 0, 0, 3, 0, 65535, 65535,
                                     65535, 0, 0))
        signed = b''.join(parts)
        damaged = bytearray(signed)
        damaged[256+120+32] = 2
        v = self.check_pair(b'W', bytes(damaged), signed)
        self.assertEqual((v['n'], v['different']), (400, 1))
        self.assertEqual(int.from_bytes(base64.b64decode(v['diff_bits']), 'little'), 1 << 204)
        self.assertRaises(ValueError, self.check_pair, b'W', signed[1:], signed)
        self.assertRaises(ValueError, self.check_pair, b'W', signed, bytes(damaged))
        print('V W', len(signed), len(raw(v))+1)


if __name__ == '__main__':
    try:
        unittest.main(failfast=True, verbosity=2)
    finally:
        report()
