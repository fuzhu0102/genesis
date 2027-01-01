"""独立手列的小例。测试常量自定，无出处；只在受限进程内运行。"""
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
            or 'PYTHONPATH' in os.environ or f.optimize):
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
    flags = 8 | 16 | 256 | 512
    lim = Job(flags=flags, active=1, cpu=mask, commit=cap, total=cap)
    args = [HANDLE, c.c_int, ptr, DWORD]
    call(k.SetInformationJobObject, BOOL, args, job, 9, c.byref(lim), c.sizeof(lim))
    call(k.AssignProcessToJobObject, BOOL, [HANDLE, HANDLE], job, proc)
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
import json
import os
import struct
import time
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))


def line(x):
    return json.dumps(x, separators=(',', ':')).encode()


class Small(unittest.TestCase):
    def test_review(self):
        from p4_d import decide
        q = dict(op='review', v='base', at=21, x=[5, [13, 14, True]])
        self.assertEqual(json.loads(decide(line(q)))['x'], [0, 'changed'])
        q.update(op='first', at=24, x=[5, True, True, 12])
        self.assertEqual(json.loads(decide(line(q)))['x'], [3, 'first'])
        q.update(op='work', at=23, x=[2, 5, 5, 3, [[4, 0, 0, 0], [[1, 1]]]])
        self.assertIsNone(json.loads(decide(line(q)))['x'][2][-1])

    def test_frozen(self):
        from p4_d import decide
        q = dict(op='wrecall', v='base', at=8, x=[[8, 12], [1, 4],
                 [[0, 2, 0, 0], [1, 3, 0, 3]], [0, 1], [1, 2]])
        self.assertEqual(json.loads(decide(line(q)))['x'][2], [1, 3, 0, 3])
        q.update(op='wadopt', at=10, x=[[[0, 2, 0, 0], [[0, [1, 0, 0, 1]]]],
                                       [[1, 2], [1, 2]], [1, 10]])
        self.assertEqual(json.loads(decide(line(q)))['x'][-1], False)
        q.update(op='prepare', at=104, x=[4, True, 25, True, None])
        self.assertEqual(json.loads(decide(line(q)))['x'], [0, 'stale', [1, 4], None])

    def test_miss(self):
        from p4_r import record
        q = dict(op='score', v='base', at=3, x=[0, [[11, 3, False, 0, None, None, 15, None, None]]])
        self.assertEqual(json.loads(record(line(q)))['x'][0][0][1][:3], [1, 1, 0])
        q.update(op='pair', at=7, x=[0, 0, [[11, 0, 3, False, 0, 1, [0, 0, 0, 1]],
                                             [12, 0, 0, False, 0, 1, [0, 0, 0, 0]]]])
        self.assertIsNone(json.loads(record(line(q)))['x'][3][1][-1])

    def test_verify(self):
        from p4_v import verify
        a = line(dict(op='read', v='base', at=101, x=[0, 'seen', [1, 4]]))
        b = line(dict(op='read', v='base', at=101, x=[None, 'unread', [1, 4]]))
        self.assertEqual(json.loads(verify(b'D', a, b))['bits'], 'GA==')
        self.assertRaises(ValueError, verify, b'D', a.replace(b'[0,', b'[false,'), b)
        a = line(dict(op='catalog', v='all', at=7, x=[[[8, 0]], 1, 1, 0, 1]))
        b = line(dict(op='catalog', v='all', at=7, x=[[[8, 0], [9, 1]], 2, 2, 0, 2]))
        self.assertEqual(json.loads(verify(b'R', a, b))['missing'], 2)

    def test_verify_bytes(self):
        from p4_v import verify
        head = struct.pack('<5H246x', 1, 0, 4, 3, 4)
        tail = [4096, 4096, 4145, 0, 4096, 4096, 0, 0, 3, 3, 1, 6]
        rows = b''.join(struct.pack('<8I32x28H', 0, 0, 0, 0, 40*(f+1), 0, 0, 0,
                          *tail, f, 0, 0, f, f, 0, 0, 0, 0, 3, 0, 65535, 65535, 12, 0, 0)
                        for f in range(4))
        signed = head + rows
        v = json.loads(verify(b'W', signed[:-1]+b'\x01', signed))
        self.assertEqual((v['n'], v['different']), (400, 1))
        self.assertEqual(json.loads(verify(b'W', signed[:-2], signed))['missing'], 1)

    def test_compare(self):
        from p4_d import decide
        src = [[0, 8, 0, 0], [[0, [1, 0, 0, 1]]]]
        a, b, w = [1, 1, 1, 1], [1, 1, 0, 0], [2, 2, 0, 0]
        base = [w, [2, 2, 1, 1], [2, 2, 1, 1]]
        info = [1, True, 1, [1, 2], 29, 29, True, True, [[b, a, b], [b, b, a]]]
        pub = [[[1, 2], [1, 3], [2, 3]], [True, True, True], info]
        x = [src, [[1, 5], [3, 4]], base, [28, True, True, True], pub]
        q = dict(op='compare', v='base', at=103, x=x)
        self.assertEqual(json.loads(decide(line(q)))['x'][:4], [5, 'look', [1, 2], [3, 4]])
        x[1][1] = [1, 2]
        self.assertEqual(json.loads(decide(line(q)))['x'][:2], [3, 'cost'])
        info.append(0)
        self.assertRaises(ValueError, decide, line(q))

    def test_after(self):
        from p4_d import decide
        q = dict(op='read', v='left', at=100, x=[100, 1, 0, 26, 26, True, True])
        self.assertRaises(ValueError, decide, line(q))
        q['at'] = 101
        self.assertEqual(json.loads(decide(line(q)))['x'], [0, 'seen', [1, 4]])
        q['x'][2] = None
        self.assertEqual(json.loads(decide(line(q)))['x'], [None, 'unread', [1, 4]])
        q.update(op='again', at=103, x=[[[0, 1, 0, 0], [[0, [1, 0, 0, 1]]]],
                 [[1, 4], [1, 2]], [[2, 2, 0, 0], [1, 1, 1, 1], [1, 1, 0, 0]],
                 [26, True, True, True], [100, 1, None, 26, 26, True, True], None])
        self.assertEqual(json.loads(decide(line(q)))['x'][:3], [0, 'cost', [1, 4]])

    def test_menu_content(self):
        from p4_d import decide
        q = dict(op='pick', at=4, v='base', x=[[4, 44], [1, 2], [1, 4]])
        self.assertEqual(json.loads(decide(line(q)))['x'], [44, 2, 0, 3])
        q.update(op='content', at=17, x=[[0, 1, 0, 0], [[0, [1, 0, 0, 1]], [1, [1, 0, 0, 1]]]])
        self.assertEqual(json.loads(decide(line(q)))['x'][-2:], [[9, 5], 9])
        q['x'].append([3, 4])
        self.assertRaises(ValueError, decide, line(q))
        self.assertRaises(ValueError, decide, b'{"op":0,"op":0}')

    def test_work(self):
        from p4_d import decide
        q = dict(op='work', at=27, v='base', x=[1, 5, 5, 2, [[3, 3, 0, 1], 15]])
        self.assertEqual(json.loads(decide(line(q)))['x'], [3, 'gaps', [[1, 2], [2, 3]]])
        q.update(op='second', at=29, x=[5, True, False, True])
        self.assertEqual(json.loads(decide(line(q)))['x'], [0, 'lock'])
        q['x'].append(False)
        self.assertRaises(ValueError, decide, line(q))

    def test_payment(self):
        from p4_d import decide
        q = dict(op='pay', at=35, v='base', x=[[[0, 4, 0, 0], [[0, [1, 0, 0, 1]]]],
                 [[4, 12, 0, 1, 4]], [4, 2, 2, 3, 0, [[1, 1]]],
                 True, True, [1, 2], None])
        self.assertEqual(json.loads(decide(line(q)))['x'][:2], [0, 'cost'])
        q['x'][5] = [3, 4]
        self.assertEqual(json.loads(decide(line(q)))['x'][:2], [5, 'probe'])
        q['x'][1].append([6, 9, 5, 1, 0])
        q['x'][6] = [1, 2]
        self.assertEqual(json.loads(decide(line(q)))['x'][:2], [0, 'advantage'])
        q['x'][1][0][1] = 4  # 取回根不能冒充别段的等待
        self.assertRaises(ValueError, decide, line(q))

    def test_chance(self):
        from p4_d import decide
        q = dict(op='chance', at=12, v='all', x=[3, [[3, 0, 1, 1], [1, 2, 2, 0]]])
        self.assertEqual(json.loads(decide(line(q)))['x'], [2, 0, [1, 2]])

    def test_forecast(self):
        from p4_r import record
        q = dict(op='forecast', v='base', at=5,
                 x=[[[1, 0, False, 1, 0, 1, 15, None, None]], [2, 3, 1, None]])
        self.assertEqual(json.loads(record(line(q)))['x'],
                         [0, [0, 0, None], [[[1, 5]]*5, [[1, 5]]*5, None]])
        q['x'][1].append(0)
        self.assertRaises(ValueError, record, line(q))
        q.update(op='score', at=3, x=[0, q['x'][0]])
        x = json.loads(record(line(q)))['x']
        self.assertEqual(x[0][0][0], [1, 1, 1, 0, 0, 0, 0, 1])
        self.assertIsNone(x[5])

    def test_pair(self):
        from p4_r import record
        rows = [[1, 1, 3, False, 0, 1, [1, 3, 0, 0]],
                [2, 1, 4, False, 0, 1, [2, 4, 0, 0]],
                [3, 2, 4, False, 0, 1, [4, 0, 0, 0]],
                [4, 2, 3, False, 0, 1, [2, 0, 0, 0]]]
        q = dict(op='pair', v='base', at=15, x=[2, 0, rows])
        out = json.loads(record(line(q)))['x']
        self.assertEqual(out[1], [[8, 4], [12, 2]])
        self.assertTrue(out[-1])
        self.assertEqual(out[6][0], [[1, 16], [1, 16]])
        rows[2][-1] = [0, 4, 0, 0]
        out = json.loads(record(line(q)))['x']
        self.assertEqual(out[0][-1][:3], [9, 12, 15])
        self.assertFalse(out[-1])

    def test_directory(self):
        from p4_r import record
        q = dict(op='catalog', v='mix', at=11,
                 x=[[], [[7, 2, 3, 1], [2, 1, 8, 0], [7, 2, 4, 2]]])
        self.assertEqual(json.loads(record(line(q)))['x'][0], [[7, 0], [2, 1]])
        q = dict(op='repeat', v='base', at=15, x=[0, [[7, 0], [7, 0], [8, 0], None, None]])
        self.assertEqual(json.loads(record(line(q)))['x'], [2, 1, 2, [3, 16], [7, 8]])
        q['x'][1][1] = [7, 1]
        self.assertRaises(ValueError, record, line(q))

    def test_announced_lock(self):
        from p4_w import physical

        def tail(data, i):
            return struct.unpack_from('<28H', data, 256 + 120*i + 64)

        board = [2, [[], [], [[1, 0, 0]], [[2, 1, 0]]], True, None]
        cmd = [47, 3, True, 1, False]
        q = dict(op='panel', start=0, state=[500, 500, 0, 0, 0, 0, 0, 0], rows=[
            [1, [0, [None]*4, False, None], 47, [0, 0, False, 0, False], [3]*4],
            [2, board, None, cmd, [3]*4]])
        hidden = physical(line(q))
        self.assertEqual(tail(hidden, 4)[25], 47)
        board[2] = 'visible'
        shown = physical(line(q))
        self.assertEqual(shown[:736], hidden[:736])  # 含上段末预告
        self.assertEqual(tail(shown, 4)[13:15], (3, 1))
        self.assertEqual([tail(shown, i)[25] for i in range(4, 8)], [39]*4)
        self.assertEqual(tail(shown, 5)[13:15], (0, 0))
        self.assertEqual(tail(shown, 5)[22], 0)
        cmd[-1] = True
        sent = physical(line(q))
        self.assertEqual(sent[:856], shown[:856])  # 首件帧不取决于是否再发
        self.assertEqual(tail(sent, 5)[13:15], (4, 3))
        cmd[:] = [47, 4, False, 0, False]
        board[3] = 1
        reverse = physical(line(q))
        self.assertEqual([tail(reverse, i)[25] for i in (4, 5)], [43, 65535])
        cmd[0] = 44
        failed = physical(line(q))
        self.assertEqual((tail(failed, 4)[14], tail(failed, 4)[25]), (2, 47))
        board[2] = 1
        self.assertRaises(ValueError, physical, line(q))

    def test_panel(self):
        from p4_w import physical
        panel = [2, [None, None, [[1, 1, 0]], [[2, 0, 0]]], True, None]
        cmd = [44, 3, True, 1, True]
        q = dict(op='panel', start=12, state=[500, 500, 0, 0, 10, 0, 0, 0],
                 rows=[[9, panel, 15, cmd, [3, 3, 3, 3]]])
        data = physical(line(q))
        self.assertEqual(data, physical(line(q)))
        self.assertEqual(len(data), 736)
        self.assertEqual(data[10], 121)
        self.assertEqual(data[288:292], bytes([1, 1, 17, 1]))
        self.assertEqual(struct.unpack_from('<2H', data, 466), (4, 3))
        self.assertEqual(struct.unpack_from('<I', data, 376)[0], 445)
        cmd[-1] = False
        self.assertEqual(physical(line(q))[466:470], bytes(4))

    def test_window(self):
        from p4_w import physical
        q = dict(op='window', start=0, state=[0]*8,
                 rows=[[1, [1, 0, 3, 1], None, [3, True, False, None], [3]*4]])
        data = physical(line(q))
        self.assertEqual(data[288:320], bytes(32))
        self.assertEqual(data[408:412], bytes([1, 1, 17, 1]))
        q['rows'][0][3] = [5, True, True, False]
        self.assertEqual(physical(line(q))[366:368], b'\x02\x00')


start = time.perf_counter()
try:
    outcome = unittest.main(argv=['p4_test'], exit=False, failfast=True, verbosity=2)
finally:
    report()
    print('seconds', round(time.perf_counter()-start, 6), 'cpu', round(time.process_time(), 6))
sys.exit(not outcome.result.wasSuccessful())
