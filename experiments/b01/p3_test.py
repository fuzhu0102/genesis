"""本地手签开发小例。例中材料及抽取值为开发自定，无出处。先设本进程硬限。"""
import sys

if __name__ != '__main__':
    raise ImportError('standalone only')


def guard():
    import os
    import ctypes as c
    from ctypes.wintypes import HANDLE, BOOL, DWORD

    f = sys.flags
    if (sys.platform != 'win32' or sys.implementation.name != 'cpython'
            or sys.version_info[:2] != (3, 12) or c.sizeof(c.c_void_p) != 8
            or not all((f.isolated, f.no_site, f.dont_write_bytecode, f.utf8_mode))
            or 'PYTHONPATH' in os.environ):
        raise SystemExit('STOP interpreter')
    size, ptr = c.c_size_t, c.c_void_p
    k = c.WinDLL('kernel32', use_last_error=True)

    class Job(c.Structure):
        _fields_ = [('times', c.c_int64 * 2), ('flags', DWORD), ('minimum', size),
                    ('maximum', size), ('active', DWORD), ('cpu', size),
                    ('priority', DWORD), ('schedule', DWORD), ('io', c.c_uint64 * 6),
                    ('commit', size), ('total', size), ('peak', size), ('job_peak', size)]

    class Memory(c.Structure):
        _fields_ = [('cb', DWORD), ('faults', DWORD), ('peak', size), ('ws', size),
                    ('quota', size * 4), ('commit', size), ('high', size), ('private', size)]

    def call(fn, result, types, *args):
        fn.argtypes, fn.restype = types, result
        value = fn(*args)
        if not value:
            raise c.WinError(c.get_last_error())
        return value

    cap = 384 << 20
    proc = call(k.GetCurrentProcess, HANDLE, [])
    job = call(k.CreateJobObjectW, HANDLE, [ptr, ptr], None, None)
    cpus, system = size(), size()
    call(k.GetProcessAffinityMask, BOOL, [HANDLE, ptr, ptr], proc, c.byref(cpus), c.byref(system))
    mask = cpus.value & -cpus.value
    flags = 8 | 16 | 256 | 512  # 单进程、亲和性、进程及作业提交量
    lim = Job(flags=flags, active=1, cpu=mask, commit=cap, total=cap)
    args = [HANDLE, c.c_int, ptr, DWORD]
    call(k.SetInformationJobObject, BOOL, args, job, 9, c.byref(lim), c.sizeof(lim))
    call(k.AssignProcessToJobObject, BOOL, [HANDLE, HANDLE], job, proc)
    # 工作集下限参数 1 MiB 自定，不启用硬下限。4 为 QUOTA_LIMITS_HARDWS_MAX_ENABLE。
    call(k.SetProcessWorkingSetSizeEx, BOOL, [HANDLE, size, size, DWORD], proc, 1 << 20, cap, 4)

    def check():
        actual, mem = Job(), Memory(cb=c.sizeof(Memory))
        lo, hi, hard = size(), size(), DWORD()
        call(k.GetProcessWorkingSetSizeEx, BOOL, [HANDLE, ptr, ptr, ptr], proc,
             c.byref(lo), c.byref(hi), c.byref(hard))
        call(k.QueryInformationJobObject, BOOL, args + [ptr], job, 9, c.byref(actual),
             c.sizeof(actual), None)
        call(k.K32GetProcessMemoryInfo, BOOL, [HANDLE, ptr, DWORD], proc, c.byref(mem), mem.cb)
        ws = max(mem.peak, mem.ws)
        commit = max(mem.commit, mem.high, mem.private, actual.peak, actual.job_peak)
        print('peak_bytes ws', ws, 'commit', commit, 'cpu_mask', actual.cpu,
              'hard_ws', hi.value, 'job_commit', actual.total, flush=True)
        if (hi.value != cap or not hard.value & 4 or actual.flags & flags != flags
                or actual.active != 1 or actual.cpu != mask or actual.commit != cap
                or actual.total != cap or not 0 < ws <= cap or not 0 < commit <= cap):
            raise SystemExit('STOP limits')
    check()
    return check


report = guard()
import base64
import json
import os
import struct
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from p3_w import physical
from p3_r import record
from p3_d import decide
from p3_v import verify


def line(value):
    return json.dumps(value, separators=(',', ':')).encode()


class Development(unittest.TestCase):
    def test_idle(self):
        q = dict(op='idle', at=0, version='base', menu=15, a=[1, 2], j=[5, 8])
        self.assertEqual(json.loads(decide(line(q)))['action'], 3)
        q = dict(op='idle', at=0, version='base', menu=15, a=[0, 1], keys=[])
        self.assertEqual(json.loads(decide(line(q)))['bits'], 1)
        q.update(at=12, keys=[[1, [[0, 11, 1, 3]]], [0, [[2, 4, 0, 1]]]],
                 g=[1, 2], u=[0, 1])
        self.assertEqual(json.loads(decide(line(q)))['ref'], [2, 4, 0, 0, 1])
        q['weather'] = 0
        self.assertRaises(ValueError, decide, line(q))
        q = dict(op='hold', at=12, version='base', state='intent', action=2)
        self.assertEqual(json.loads(decide(line(q)))['bits'], 0)
        q.update(at=13, state='cooldown', action=1)
        self.assertEqual(json.loads(decide(line(q)))['action'], 0)
        q.update(at=14, state='released', action=0)
        self.assertEqual(json.loads(decide(line(q)))['bits'], 0)
        q['a'] = [1, 4]
        self.assertRaises(ValueError, decide, line(q))

    def test_direction_adopt(self):
        q = dict(op='direction', at=9, version='base', ref=[0, 11, 0, 1, 0], m=[1, 0, 0, 1])
        self.assertTrue(json.loads(decide(line(q)))['direction'])
        q.update(op='adopt', at=10, h=[[1, 4], [1, 4]], offsets=[[1, 4], [1, 4], [1, 2], [0, 1]], v=[3, 20])
        res = json.loads(decide(line(q)))
        self.assertEqual(res['gate'], [[3, 20], [3, 20]])
        self.assertFalse(res['adopt'])
        q.update(version='no_h')
        self.assertEqual(json.loads(decide(line(q)))['frozen'], [1, 4])
        q.update(version='base', v=[1, 10], h=[[1, 4], [3, 4]])
        self.assertIsNone(json.loads(decide(line(q)))['adopt'])
        q['at'] = 11
        self.assertRaises(ValueError, decide, line(q))

    def test_slot_fixed(self):
        slot = ['choice', False, 0, [1, 3], False, False]
        refs = [[0, 11, 0, 1, 0], [1, 12, 0, 4, 3]]
        q = dict(op='slot', at=8, version='base', refs=refs, slot=slot, spent=False)
        self.assertEqual(json.loads(decide(line(q)))['p'], [[1, 2], [1, 2]])
        slot[1] = True
        self.assertEqual(json.loads(decide(line(q)))['p'], [[3, 4], [1, 4]])
        slot[0] = 'gaze'
        got = json.loads(decide(line(q)))
        self.assertEqual(got['p'], [[1, 4], [3, 4]])
        self.assertFalse(got['observed'])
        q['spent'] = True
        self.assertEqual(json.loads(decide(line(q)))['p'], [[1, 2], [1, 2]])
        q = dict(op='fixed', at=10, version='base', refs=refs, slot=slot, index=0,
                 m=[1, 0, 0, 1], h=[[1, 4], [1, 4]], offsets=[[0, 1], [0, 1], None, [0, 1]], v=[1, 8])
        a = json.loads(decide(line(q)))
        slot[0] = 'none'
        self.assertEqual(json.loads(decide(line(q))), a)
        self.assertTrue(a['adopt'])

    def test_pay(self):
        # f3 前的机会都来自段首以前；原处另一行不用于此处比较。
        q = dict(op='pay', at=19, version='base', ref=[1, 7, 0, 1, 0], site=0,
                 frozen=[1, 8], z=[1, 4], b=[3, 8],
                 ways=[[1, True, 'independent'], [3, True, 'independent']],
                 history=[[0, 6, 0, 0, 1, 4, True], [1, 7, 0, 1, 1, 0, True],
                          [2, 8, 0, 3, 1, 0, True]])
        out = json.loads(decide(line(q)))
        self.assertEqual(out['choice'], 3)
        self.assertEqual(out['methods'][0]['why'], 'cost')
        self.assertEqual(out['methods'][1]['d'], [[1, 2], [1, 2]])
        q.update(op='one', ask=1)
        self.assertEqual(json.loads(decide(line(q)))['choice'], 0)
        q.update(ask=3, z=[1, 2])
        self.assertEqual(json.loads(decide(line(q)))['methods'][0]['why'], 'advantage')
        q.update(z=[1, 4], b=[1, 4], version='repeat')
        self.assertEqual(json.loads(decide(line(q)))['methods'][0]['why'], 'repeat')
        q.update(version='old', frozen=[0, 1])
        self.assertEqual(json.loads(decide(line(q)))['methods'][0]['why'], 'cost')
        q['history'][0][0] = 4
        self.assertRaises(ValueError, decide, line(q))

    def test_pay_unknown(self):
        q = dict(op='pay', at=19, version='base', ref=[1, 7, 0, 1, 0], site=0,
                 frozen=[1, 4], z=[1, 4], b=[3, 4], ways=[[1, True, 'unknown']],
                 history=[[0, 6, 0, 0, 1, 4, True], [1, 7, 0, 1, 1, 0, True],
                          [2, 8, 0, 1, 1, None, False]])
        item = json.loads(decide(line(q)))['methods'][0]
        self.assertEqual(item['limit'], [3, 4])
        self.assertEqual(item['d'], [[1, 4], [1, 2]])
        self.assertIsNone(item['eligible'])
        q['history'].pop(0)
        self.assertEqual(json.loads(decide(line(q)))['methods'][0]['why'], 'wait')
        q['history'][0][2] = 1
        self.assertRaises(ValueError, decide, line(q))

    def test_no_menu(self):
        q = dict(op='pay', at=15, version='base', ref=[1, 7, 0, 1, 0], site=0,
                 frozen=[1, 4], ways=[], history=[[0, 6, 0, 0, 1, 4, True]])
        res = json.loads(decide(line(q)))
        self.assertEqual((res['choice'], res['reason'], res['bits'], res['z'], res['b']),
                         (0, 'empty', 0, None, None))
        self.assertRaises(ValueError, decide, line(dict(q, z=[1, 4], b=[1, 2])))

    def test_record(self):
        # 局部手签：首段实等，异侧，定向与另一处外来同形，末次中性。
        full = [3, 3, 3, 3]
        rows = [[8, 0, 0, False, 1, full, None, None, 0, 0],
                [6, 0, 2, False, 1, full, 1, 1, 0, 1],
                [7, 0, 3, False, 1, full, 0, 0, 1, 0],
                [9, 0, 3, True, 1, full, 0, 0, 0, 1],
                [4, 1, 0, False, 1, full, 0, 0, 0, 0]]
        q = dict(cut=19, version='base', site=0, shape=0, rows=rows)
        res = json.loads(record(line(q)))
        self.assertEqual(res['m'], [1, 0, 0, 1])
        self.assertEqual(res['keys'], [[0, [6, 7]], [1, [4]]])
        self.assertEqual(res['rho'], [1, 5])
        self.assertEqual(res['direction'], True)
        self.assertEqual(res['k'][3], [2, 2, 2, 0, 2, 2, [7, 9]])
        self.assertEqual(res['k'][0], [1, 1, 0, 0, 1, 0, [8]])
        self.assertEqual(res['h'], [[7, 8], [7, 8]])
        self.assertEqual((res['w'], res['local'], res['last'], res['trend']),
                         ([-1, 16], [-1, 8], [0, 1], [0, 1]))
        q['version'] = 'include'
        self.assertEqual(json.loads(record(line(q)))['m'], [2, 0, 0, 1])
        q['version'] = 'local'
        self.assertEqual(json.loads(record(line(q)))['used'], [-1, 8])
        q['cut'] = 18
        self.assertRaises(ValueError, record, line(q))

    def test_missing(self):
        q = dict(cut=3, version='base', site=0, shape=0,
                 rows=[[1, 0, 1, False, 1, [3, 1, 3, 3], 0, None, 1, 0]])
        res = json.loads(record(line(q)))
        self.assertEqual(res['h'], [[0, 1], [1, 2]])
        self.assertEqual(res['k'][1][:6], [1, 0, 0, 1, 1, 0])
        self.assertIsNone(res['last'])
        self.assertIsNone(res['rho'])
        q['rows'][0][5][1] = 3
        known = json.loads(record(line(q)))
        self.assertEqual(known['h'], [[0, 1], [0, 1]])
        self.assertEqual(known['k'][1][:6], [1, 1, 0, 0, 1, 0])

    def test_late_neutral(self):
        full = [3, 3, 3, 3]
        rows = [[2, 0, 0, False, 1, full, None, None, 0, 0],
                [8, 0, 1, False, 1, full, 1, 1, 0, 0],
                [3, 0, 4, False, 1, full, 0, 0, 1, 0],
                [6, 1, 0, False, 1, full, None, None, 0, 1],
                [4, 1, 0, False, 1, full, 0, 0, 1, 0],
                [5, 1, 0, False, 1, full, None, None, 0, 0],
                [7, 1, 0, False, 1, full, 0, 0, None, 1],
                [1, 0, 0, False, 1, full, None, None, 1, 0],
                [9, 0, 4, True, 1, full, 0, 0, 0, 0]]
        q = dict(cut=35, rows=rows, site=0, shape=0, version='trend')
        r = json.loads(record(line(q)))
        self.assertEqual((r['writes'], r['w'], r['used'], r['last']),
                         ([3, 4, 9], [3, 16], [-1, 4], [0, 1]))
        self.assertEqual(r['k'][0][-1], [2, 1])
        rows[-1][0] = 8
        self.assertRaises(ValueError, record, line(q))

    def test_verify_tail(self):
        # 独立手列四拍静止片，片头、根、身体均不取自 W。
        signed = struct.pack('<5H246x', 1, 32, 4, 3, 2)
        for i, (e, water, pressure) in enumerate(((319980, 319968, 80040), (319960, 319936, 80080),
                                                   (319940, 319904, 80120), (319920, 319872, 80160))):
            signed += struct.pack('<8I32x28H', e, water, 0, 0, pressure, 0, 0, 0,
                                  4096, 4096, 4145, 0, 4096, 4096, 0, 0, 3, 3, 1, 57, i, 0,
                                  1, 32+i, 32+i, 0, 1, 0, 0, 3, 0, 65535, 65535, 65535, 0, 0)
        actual = signed[:-1] + b'\x01'
        r = json.loads(verify(b'W', actual, signed))
        self.assertEqual((r['different'], r['union']), (1, 400))
        self.assertEqual(int.from_bytes(base64.b64decode(r['bits']), 'little'), 1 << 399)
        self.assertEqual(json.loads(verify(b'W', signed[:-120], signed))['missing'], 68)
        self.assertRaises(ValueError, verify, b'W', signed, actual)

    def test_verify_d(self):
        a = dict(op='hold', version='base', at=1, reason='cooldown', bits=0, action=0)
        r = json.loads(verify(b'D', line(dict(a, reason='rest')), line(a)))
        self.assertEqual((r['n'], r['different'], base64.b64decode(r['bits'])), (6, 1, b'\x10'))
        self.assertRaises(ValueError, verify, b'D', line(dict(a, action=False)), line(a))
        self.assertRaises(ValueError, verify, b'D', line(a), line(dict(a, score=1)))
        self.assertRaises(ValueError, verify, b'D', line(a), b'{"at":1,' + line(a)[1:])
        self.assertRaises(ValueError, verify, b'D', line(a), b'')
        self.assertRaises(ValueError, verify, b'D', line(a), line(dict(a, at=3)))

    def test_verify_one(self):
        method = dict(action=3, account=[1, 1, 1, 0, 1, 1, [6]], m=1, c=[1, 4],
                      d=[[1, 2], [1, 2]], limit=[1, 4], eligible=False, why='cost')
        signed = dict(op='one', at=15, version='base', reason='unpaid', bits=96,
                      ref=[1, 6, 0, 3, 0], frozen=[0, 1], choice=0, wait=[1, 1, 0, 0, 1, 0, [9]],
                      methods=[method], z=[1, 4], b=[1, 4])
        bad = dict(signed, methods=[dict(method, limit=[1, 2])])
        result = json.loads(verify(b'D', line(bad), line(signed)))
        self.assertEqual((result['different'], result['missing'], result['extra']), (1, 0, 0))
        bad['methods'][0]['eligible'] = 0
        self.assertRaises(ValueError, verify, b'D', line(bad), line(signed))

    def test_verify_r(self):
        empty = [0, 0, 0, 0, 0, 0, []]
        q = dict(version='base', cut=3, site=0, shape=0,
                 ledger=[[9, 0, 0, False, 1, 0, True, True, None]], keys=[[0, [9]]],
                 k=[[1, 1, 1, 0, 1, 1, [9]], empty, empty, empty, empty], h=[[1, 2], [1, 2]],
                 writes=[], w=[0, 1], local=[0, 1], trend=[0, 1], last=None, used=[0, 1],
                 m=[1, 0, 0, 0], totals=[1, 0], both=False, l0=[1, 2], l1=[1, 2],
                 raw=[[1, 1], None], smooth=[[2, 3], [1, 2]], direction=False, rho=None)
        actual = dict(q, last=[0, 1], writes=[9])
        actual['ledger'] = [[9, 0, 0, False, 1, 0, True, True, [0, 1]]]
        r = json.loads(verify(b'R', line(actual), line(q)))
        self.assertEqual((r['different'], r['extra'], r['missing']), (4, 1, 1))
        self.assertEqual(r['expected']['no_r'], 1)
        self.assertRaises(ValueError, verify, b'R', line(dict(q, last=[False, 1])), line(q))
        self.assertRaises(ValueError, verify, b'R', line(dict(q, h=[[1, 2], [2, 4]])), line(q))

    def test_world_tail(self):
        q = dict(start=32, state=[320000, 320000, 0, 0, 80000, 0, 0, 0],
                 commands=[[71, 1, True]], routes=[[1, 0], None, None, None],
                 tape=[[32, 1, 3], [33, 0, 3], [34, 0, 3], [35, 0, 3]])
        data = physical(line(q))
        self.assertEqual(struct.unpack_from('<5H', data), (1, 32, 4, 3, 2))
        self.assertEqual(len(data), 736)
        a, b, _, end = struct.iter_unpack('<8I32B28H', data[256:])
        self.assertEqual(a[:12], (319965, 319956, 0, 0, 80040, 0, 0, 200000, 1, 1, 17, 1))
        self.assertEqual(b[7:12], (0, 2, 1, 16, 1))
        self.assertEqual((a[51], a[60], a[62], b[62], end[62]), (71, 1, 1, 1, 0))
        self.assertEqual(end[:5], (319905, 319860, 0, 0, 80160))
        q['commands'][0][2] = False
        self.assertEqual(data, physical(line(q)))
        q['commands'][0][1] = 0
        rest = physical(line(q))
        self.assertEqual(rest[288:320], bytes(32))
        q['tape'][0][0] = 0
        self.assertRaises(ValueError, physical, line(q))


try:
    outcome = unittest.main(argv=['p3_test'], exit=False, failfast=True, verbosity=2)
finally:
    report()
sys.exit(not outcome.result.wasSuccessful())
