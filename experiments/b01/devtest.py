"""P0 手签开发自测。没有批次入口或输入文件参数。"""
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

    def api(name, result, *args):
        f = getattr(k, name)
        f.argtypes, f.restype = args, result
        return f

    proc = api('GetCurrentProcess', w.HANDLE)()
    job = api('CreateJobObjectW', w.HANDLE, c.c_void_p, w.LPCWSTR)(None, None)
    available, system = c.c_size_t(), c.c_size_t()
    if not job or not api('GetProcessAffinityMask', w.BOOL, w.HANDLE, c.c_void_p,
                          c.c_void_p)(proc, c.byref(available), c.byref(system)):
        raise c.WinError(c.get_last_error())
    # 仅约束本次 Python，单核、单进程、128 MiB 提交量、5 秒用户 CPU。
    lim = Limits(process_time=50_000_000, active=1, flags=2 | 8 | 16 | 256,
                 cpu=available.value & -available.value, memory=128 << 20)
    configure = api('SetInformationJobObject', w.BOOL, w.HANDLE, c.c_int,
                    c.c_void_p, w.DWORD)
    assign = api('AssignProcessToJobObject', w.BOOL, w.HANDLE, w.HANDLE)
    if not configure(job, 9, c.byref(lim), c.sizeof(lim)) or not assign(job, proc):
        raise c.WinError(c.get_last_error())

    def report():
        inspect = api('QueryInformationJobObject', w.BOOL, w.HANDLE, c.c_int,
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


class Metadata(unittest.TestCase):
    def test_public_ranges_only(self):
        from ledger import check, entry
        raw = pathlib.Path(__file__).with_name('slots.csv').read_text('utf-8')
        self.assertEqual(check(raw), (185, 370))
        self.assertEqual(entry(raw, 1), (1, 'W', 'end7'))
        self.assertEqual(entry(raw, 2), (1, 'V', 'end7'))
        self.assertEqual(entry(raw, 369), (185, 'D', 'before2'))
        self.assertRaises(ValueError, check, raw.replace('end11', 'end7', 1))
        self.assertRaises(ValueError, check, raw + 'extra\n')
        self.assertRaises(ValueError, entry, raw, 371)

    def test_reject(self):
        from schema import parse, require_keys
        for raw in (b'{"cut":7,"cut":8}', b'{"cut":1.0}', b'[]',
                    b'{"cut":NaN}', b'{}\n{}', b' ' * 524289):
            self.assertRaises(ValueError, parse, raw)
        self.assertRaises(ValueError, require_keys, {'case': 0, 'cut': 7}, 'cut')


# 手签输入互相独立。这里的图元、事件、数值均未从读口导出。
def world():
    return dict(layout='HOME', scope=3, cells=[
                    [0, 0, 0, 1], [0, 0, 0, 1], [1, 3, 0, 1],
                    [None, None, None, 0], [0, 0, 0, 1], [0, 0, 0, 1]],
                tape=['WAIT', 'B0'], routes={'B0': [['L', 0, 0], ['S', 0, 1]]},
                delays=[0, 0], cover=[3] * 8, weather=[0] * 8, blocked=[])


def prefix(last, edges):
    return dict(cut=last, scope=3,
                frames=[dict(t=t, seen=t, rev=0, cover=3, over=False,
                             events=edges.get(t, []), T=0) for t in range(last+1)],
                commands=[dict(root=k+1, at=4*k, action='WAIT', purpose='free',
                               affects=0, bound=0, persists=False)
                          for k in range(last//4+1)], receipts=[])


def press(q, k, aim=False):
    q['commands'][k].update(action='B0', affects=3, purpose='aim' if aim else 'free',
                            bound=3)


def snap():
    return dict(k=2, bits=0, world=7, epoch=1, locked=False,
                request=[1, 8, 'B0'], cached=None, pending=[])


class TinyPhysical(unittest.TestCase):
    def test_visible_short_clip(self):
        from physics import physical
        blob = physical(line(world()))
        self.assertEqual(len(blob), 256+8*120)
        self.assertEqual(struct.unpack_from('<8I', blob, 256+3*120),
                         (319920, 319872, 0, 0, 80160, 0, 0, 0))
        self.assertEqual(struct.unpack_from('<8I', blob, 256+7*120),
                         (319825, 319732, 0, 0, 80320, 0, 0, 0))
        self.assertEqual(blob[256+4*120+32:256+4*120+36], bytes([1, 1, 16, 1]))
        self.assertEqual(blob[256+5*120+32:256+5*120+36], bytes([2, 1, 16, 1]))
        self.assertEqual(struct.unpack_from('<H', blob, 256+4*120+64+14*2)[0], 1)

    def test_home_visibility(self):
        from physics import physical
        q = world()
        blob = physical(line(q))
        for t in (0, 4, 7):
            self.assertEqual(struct.unpack_from('<6H', blob, 256+120*t+64),
                             (4096, 4096, 4145, 0, 4096, 4096))
        self.assertEqual(struct.unpack_from('<H', blob, 8)[0], 2)
        for slot, cell in ((3, [0, 0, 0, 0]), (3, [0, 0, 0, 1]),
                           (0, [None, None, None, 0]), (2, [1, 0, 0, 1]),
                           (0, [0, 0, 1, 1]), (0, [0, 0, 0, True])):
            bad = world()
            bad['cells'][slot] = cell
            self.assertRaises(ValueError, physical, line(bad))
        self.assertRaises(ValueError, physical, line(dict(q, cells=[0, 0, 1, 0, 0, 0])))

    def test_masked_twins(self):
        from physics import physical
        m = world()
        m['cover'][5] = 1
        wired = physical(line(m))
        m['routes']['B0'].pop()
        self.assertEqual(wired, physical(line(m)))
        self.assertEqual(wired[256+5*120+32:256+5*120+64], bytes(32))
        m['case'] = 0
        self.assertRaises(ValueError, physical, line(m))


class TinyPrefix(unittest.TestCase):
    def read(self, q):
        from visible import summary
        return json.loads(summary(line(q)))

    def test_silence_missing_and_pair(self):
        m = prefix(7, {4: [['L', 0]]})
        press(m, 1)
        m['receipts'] = [[2, 4, 'DONE']]
        self.assertEqual(self.read(m)['k'][1]['state'], 'none')
        m['frames'][5]['cover'] = 1
        x = self.read(m)
        self.assertEqual(x['k'][1]['state'], 'missing')
        self.assertEqual(x['m'], {})
        m['frames'][5].update(cover=3, events=[['S', 0]])
        x = self.read(m)
        self.assertEqual(x['m'], {'LS1': [1, 0, 0, 0]})
        self.assertEqual(x['k'][1]['hits'], {'LS1': '00'})
        self.assertFalse(x['two_rows'])

    def test_action_ack_is_separate(self):
        m = prefix(7, {4: [['L', 0]], 5: [['S', 0]]})
        press(m, 1)
        x = self.read(m)
        self.assertEqual(x['m'], {})
        self.assertIsNone(x['k'][1]['actual'])
        m['receipts'] = [[2, 8, 'DONE']]
        self.assertRaises(ValueError, self.read, m)
        later = prefix(11, {4: [['L', 0]], 5: [['S', 0]]})
        press(later, 1)
        later['receipts'] = [[2, 8, 'DONE']]
        known = self.read(later)
        self.assertEqual(known['m']['LS1'], [1, 0, 0, 0])
        later['receipts'].append([2, 8, 'DONE'])
        self.assertEqual(self.read(later), known)
        later['receipts'].append([2, 9, 'REJECTED'])
        self.assertRaises(ValueError, self.read, later)

    def test_tail(self):
        self.assertEqual(self.read(prefix(3, {3: [['L', 0]]}))['k'][0]['state'],
                         'pending')
        m = prefix(7, {3: [['L', 0]], 4: [['S', 0]]})
        x = self.read(m)
        self.assertEqual(x['pairs'], [[3, 4, 'LS1', '00', 0]])
        self.assertEqual(x['k'][1]['hits'], {})
        self.assertEqual(x['h']['LS1:00'], [[1, 2], [1, 2]])
        press(m, 1, True)
        m['receipts'] = [[2, 4, 'DONE']]
        x = self.read(m)
        self.assertEqual(x['m'], {})
        self.assertTrue(x['k'][0]['mixed'])

    def test_directed_delay(self):
        m = prefix(6, {5: [['L', 0]], 6: [['S', 0]]})
        press(m, 0, True)
        m['receipts'] = [[1, 0, 'DONE']]
        self.assertEqual(self.read(m)['m'], {'LS1': [1, 0, 0, 0]})
        m['commands'][0]['bound'] = None
        self.assertEqual(self.read(m)['m'], {})

    def moving(self, first, cut=7, action='PLACE'):
        q = prefix(cut, {first: [['L', 0]], first+1: [['S', 0]]})
        q['commands'][0] = dict(root=1, at=0, action=action, purpose='aim',
                                affects=1, bound=3)
        q['receipts'] = [[1, 1, 'DONE', 1, False]]
        return q

    def test_last_attempt_inclusive(self):
        # t0、t1 实做，三拍上界含 t4。第一沿相交即足够。
        x = self.read(self.moving(4))
        self.assertEqual(x['votes'], [['out', 'directed', [0]]])
        self.assertEqual(x['m'], {})
        self.assertFalse(x['k'][1]['comparable'])
        q = self.moving(3)
        q['commands'][0]['affects'] = 2
        self.assertEqual(self.read(q)['votes'], [['out', 'directed', [0]]])
        # t5 已出界，即便回执 t6 才交付。段首 t4 仍在影响期。
        q = self.moving(5, action='RECOVER')
        q['receipts'] = [[1, 6, 'DONE', 1, False]]
        x = self.read(q)
        self.assertEqual(x['votes'], [['in', 'clear', []]])
        self.assertEqual(x['m'], {'LS1': [1, 0, 0, 0]})
        self.assertFalse(x['k'][1]['comparable'])

    def test_two_visible_sources(self):
        # t4 灯在放置的末个可能拍内，t5 声与回收相交。只记一次并集。
        q = self.moving(4, cut=5)
        q['commands'][1] = dict(root=2, at=4, action='RECOVER', purpose='free',
                                affects=2, bound=3)
        q['receipts'].append([2, 5, 'DONE', 5, False])
        x = self.read(q)
        self.assertEqual(x['votes'], [['out', 'directed', [0, 1]]])
        self.assertEqual(x['m'], {})
        self.assertTrue(x['k'][1]['mixed'])
        q['receipts'].append([1, 5, 'DONE', 1, False])
        self.assertEqual(self.read(q), x)

    def test_placement_persistence_and_lock(self):
        q = self.moving(5, cut=11)
        x = self.read(q)
        self.assertTrue(x['k'][2]['comparable'])
        self.assertFalse(x['k'][1]['comparable'])
        self.assertEqual(x['votes'], [['in', 'clear', []]])
        q['receipts'][0][4] = True
        x = self.read(q)
        self.assertEqual(x['votes'], [['pending', 'persists', [0]]])
        self.assertEqual(x['m'], {})
        self.assertFalse(x['k'][2]['comparable'])
        q['receipts'] = []
        x = self.read(q)
        self.assertEqual(x['votes'], [['pending', 'ack', [0]]])
        self.assertIsNone(x['k'][0]['actual'])
        self.assertFalse(x['k'][2]['comparable'])
        self.assertEqual(x['m'], {})

    def test_early_block_and_no_attempt(self):
        q = self.moving(4)
        q['receipts'] = [[1, 2, 'BLOCKED', 0, False]]
        x = self.read(q)
        self.assertEqual(x['votes'], [['in', 'clear', []]])
        self.assertTrue(x['k'][1]['comparable'])
        q['receipts'] = [[1, 2, 'REJECTED', None, False]]
        self.assertEqual(self.read(q)['k'][0]['actual'], 'REJECTED')

    def test_placement_visible_receipts_only(self):
        q = self.moving(5)
        for row in ([1, 8, 'DONE', 1, False], [1, 0, 'DONE', 1, False],
                    [1, 1, 'DONE', 0, False], [1, 3, 'DONE', 2, False],
                    [1, 1, 'DONE', True, False], [1, 1, 'DONE'],
                    [1, 1, 'REJECTED', 1, False], [1, 1, 'BLOCKED', 0, True],
                    [1, 1, 'DONE', 1, False, 'private']):
            self.assertRaises(ValueError, self.read, dict(q, receipts=[row]))
        self.assertRaises(ValueError, self.read, dict(q, receipts=q['receipts']+
                                                      [[1, 2, 'DONE', 1, True]]))
        q['commands'][0]['persists'] = True
        self.assertRaises(ValueError, self.read, q)

    def test_door_and_coverage(self):
        m = prefix(3, {0: [['L', 0]], 1: [['S', 0]]})
        m['frames'][0]['T'] = 1
        self.assertEqual(self.read(m)['w'], {'LS1:00': [1, 4]})
        m['scope'] = 7
        for f in m['frames']:
            f['cover'] = 7
        m['frames'][1]['events'].append(['G', 1])
        x = self.read(m)
        self.assertEqual((x['pairs'], x['w']), ([], {}))
        m['frames'][1].update(events=[['S', 0]], cover=3)
        self.assertEqual(self.read(m)['k'][0]['state'], 'missing')

    def test_revision(self):
        edges = {3: [['L', 0]], 5: [['S', 0]], 6: [['L', 1]], 7: [['S', 1]]}
        m = prefix(11, edges)
        m['scope'] = 7
        for f in m['frames']:
            f['cover'] = 7
        m['frames'][4]['T'] = 1
        x = self.read(m)
        self.assertEqual(x['pairs'], [[3, 5, 'LS2', '00', 0], [6, 7, 'LS1', '11', 1]])
        self.assertEqual(x['w']['LS2:00'], [1, 4])
        m['frames'][4]['cover'] = 3
        self.assertEqual(self.read(m)['pairs'], [[5, 6, 'SL1', '01', 1]])
        m = prefix(15, edges)
        m['scope'] = 7
        for f in m['frames']:
            f['cover'] = 7
        m['frames'][4]['T'] = 1
        m['frames'].append(dict(m['frames'][4], rev=1, seen=12, events=[['G', 1]]))
        x = self.read(m)
        self.assertEqual(x['pairs'], [[3, 4, 'LG1', '01', 0], [5, 6, 'SL1', '01', 1]])
        self.assertEqual(x['isolated'], [7])
        self.assertEqual(x['w'], {'LG1:01': [-1, 4], 'SL1:01': [0, 1]})
        self.assertEqual(x['h']['LG1:01'], [[1, 8], [1, 8]])
        self.assertNotIn('LS1', x['m'])
        self.assertEqual(x['h'], {'LG1:01': [[1, 8], [1, 8]],
                                  'SL1:01': [[1, 8], [1, 8]]})
        self.assertEqual(x['unseen_h'], [[0, 1], [0, 1]])

    def test_refuse_unknown_or_future(self):
        m = prefix(3, {})
        m['frames'][1]['private'] = 0
        self.assertRaises(ValueError, self.read, m)
        m = prefix(3, {})
        m['frames'][1]['seen'] = 4
        self.assertRaises(ValueError, self.read, m)
        m = prefix(3, {})
        m['commands'][0]['source_id'] = 42
        self.assertRaises(ValueError, self.read, m)


class TinyDecision(unittest.TestCase):
    def test_lock(self):
        from decision import judge
        s = snap()
        self.assertEqual(json.loads(judge(line(s)))['state'], 'eligible')
        for change in (dict(pending=[2]), dict(world=None), dict(locked=True),
                       dict(cached=[1, 8, 'B1']), dict(cached=[1, 8, 'B0'])):
            self.assertNotEqual(json.loads(judge(line(dict(s, **change))))['state'],
                                'eligible')
        partial = dict(s, k=0, bits=7, world=2, request=[1, 3, 'B0'], locked=True)
        self.assertEqual(json.loads(judge(line(partial)))['state'], 'stop')
        self.assertRaises(ValueError, judge, line(dict(s, bits=5)))
        self.assertRaises(ValueError, judge, line(dict(s, case=1)))

    def test_absent(self):
        from decision import empty
        q = dict(k=0, bits=3, fragments=[], draw=[[1, 2]]*7)
        self.assertEqual(json.loads(empty(line(q))), {'adopt': False})
        q['draw'].pop()
        self.assertRaises(ValueError, empty, line(q))



class PublicRegression(unittest.TestCase):
    def read(self, m):
        from visible import summary
        return json.loads(summary(line(m)))

    def test_crossing_loss_and_replay(self):
        m = prefix(7, {3: [['L', 0]], 4: [['S', 0]]})
        press(m, 1, True)
        m['receipts'] = [[2, 4, 'DONE']]
        single = self.read(m)
        m['receipts'].append([2, 4, 'DONE'])
        self.assertEqual(self.read(m), single)
        self.assertEqual(single['votes'], [['out', 'directed', [1]]])
        self.assertFalse(single['k'][0]['comparable'])
        m['frames'][4].update(cover=1, events=[])
        x = self.read(m)
        self.assertEqual(x['pairs'], [])
        self.assertEqual(x['k'][0]['state'], 'missing')
        self.assertEqual(x['unseen_h'], [[0, 1], [1, 2]])
        self.assertFalse(x['k'][0]['comparable'])
        self.assertEqual(x['breaks'], [[4, 1, False, []]])

    def test_real_relief_at_break(self):
        m = prefix(3, {0: [['L', 0]], 1: [['S', 0], ['G', 1]]})
        m['scope'] = 7
        for frame in m['frames']:
            frame['cover'] = 7
        m['frames'][0]['T'] = 1
        x = self.read(m)
        m['frames'][0]['T'] = 0
        self.assertNotEqual(x, self.read(m))
        self.assertEqual(x['temperature'], [1, 0, 0, 0])
        self.assertEqual(x['breaks'], [[1, 7, False, [['S', 0], ['G', 1]]]])
        self.assertEqual((x['m'], x['w']), ({}, {}))
        self.assertEqual(x['k'][0]['state'], 'missing')

    def test_known_hit_in_partial_coverage(self):
        m = prefix(11, {3: [['L', 0]], 5: [['S', 0]], 6: [['L', 1]], 7: [['S', 1]]})
        m['frames'][4]['cover'] = 1
        x = self.read(m)
        self.assertEqual(x['h']['SL1:01'], [[1, 4], [1, 4]])
        self.assertEqual(x['unseen_h'], [[0, 1], [1, 4]])
        self.assertEqual(x['k'][0]['state'], 'missing')

    def test_pending_vs_excluded(self):
        m = prefix(7, {4: [['L', 0]], 5: [['S', 0]]})
        press(m, 1)
        x = self.read(m)
        self.assertEqual(x['votes'], [['pending', 'ack', [1]]])
        self.assertFalse(x['k'][1]['confirmed'])
        self.assertFalse(x['k'][1]['comparable'])
        self.assertEqual(x['k'][1]['state'], 'pair')
        m['receipts'] = [[2, 4, 'DONE']]
        x = self.read(m)
        self.assertEqual(x['votes'], [['in', 'clear', [1]]])
        self.assertTrue(x['k'][1]['comparable'])
        m['commands'][1]['purpose'] = 'aim'
        self.assertEqual(self.read(m)['votes'], [['out', 'directed', [1]]])
        self.assertTrue(self.read(prefix(3, {}))['k'][0]['comparable'])
        self.assertFalse(self.read(prefix(3, {3: [['L', 0]]}))['k'][0]['comparable'])

    def test_wait_with_residual_influence(self):
        # 末拍起沿到下一段第 3 拍才判孤立，后一等待段自身没有命中。
        x = self.read(prefix(7, {3: [['L', 0]]}))
        self.assertEqual(x['isolated'], [3])
        self.assertEqual(x['k'][1]['state'], 'none')
        self.assertFalse(x['k'][1]['comparable'])

    def test_wait_during_missing_ack(self):
        q = prefix(11, {4: [['L', 0]], 5: [['S', 0]]})
        press(q, 1)
        self.assertFalse(self.read(q)['k'][2]['comparable'])
        q['receipts'] = [[2, 8, 'DONE']]
        self.assertFalse(self.read(q)['k'][2]['comparable'])
        q['receipts'] = [[2, 4, 'DONE']]
        self.assertTrue(self.read(q)['k'][2]['comparable'])

    def test_all_locked_boundaries(self):
        from decision import judge
        for used, bits in enumerate((0, 1, 3, 7, 15)):
            s = dict(snap(), k=1, bits=bits, world=3+used,
                     request=[1, 4+used, 'B0'], locked=True)
            self.assertEqual(json.loads(judge(line(s))),
                             dict(state='stop', consumed=bits, completed=used == 4))
        self.assertEqual(json.loads(judge(line(dict(s, locked=False))))['state'], 'stop')
        self.assertEqual(json.loads(judge(line(snap())))['state'], 'eligible')
        self.assertEqual(json.loads(judge(line(dict(snap(), world=None))))['state'], 'stop')

    def test_physical_result_before_receipt(self):
        from physics import physical
        late = physical(line(dict(world(), delays=[0, 4])))
        absent = physical(line(dict(world(), delays=[0, None])))
        self.assertEqual(late, absent)
        base = 256+4*120+64
        result = struct.unpack_from('<28H', late, base)
        self.assertEqual((result[14], result[17], result[18]), (65535, 65535, 1))
        blocked = physical(line(dict(world(), delays=[0, None], blocked=[4])))
        self.assertEqual(struct.unpack_from('<H', blocked, base+36)[0], 3)


from signed_examples import FullCheck


class TinyCheck(unittest.TestCase):
    def test_independent(self):
        from verify import compare
        from signed_examples import signed_r
        q = signed_r()
        q['pairs'][0][3] = '01'
        self.assertEqual(json.loads(compare('R', line(q), line(signed_r())))['different'], 1)
        self.assertEqual(json.loads(compare('R', line(q), line(q)))['different'], 0)
        q['feedback'] = 1
        self.assertRaises(ValueError, compare, 'R', line(q), line(signed_r()))


class Boundary(unittest.TestCase):
    def test_metadata_is_not_payload(self):
        from ledger import validate_slot
        raw = pathlib.Path(__file__).with_name('slots.csv').read_text('utf-8')
        q = dict(call=5, pair=3, family='delivery', source=1, port='R',
                 cut='end11', version='base', checks=0)
        validate_slot(raw, q)
        validate_slot(raw, dict(q, call=6, port='V', checks=5))
        for change in (dict(cut='end7'), dict(source=2), dict(checks=1),
                       dict(payload=[]), dict(call=True)):
            self.assertRaises(ValueError, validate_slot, raw, dict(q, **change))

    def test_receipt_cut_before_issue(self):
        from schema import check_schedule
        # B0 在拍 4，拍 8 末才收到。拍 8 请求前仍锁。仅查静态边界。
        check_schedule([(4, 8)])
        check_schedule([(4, None)])
        self.assertRaises(ValueError, check_schedule, [(4, 8), (8, 8)])
        self.assertRaises(ValueError, check_schedule, [(4, None), (8, 8)])

    def test_readback_separate_signed_fields(self):
        from verify import compare
        from signed_examples import signed_clip
        hand = signed_clip()
        # 原 t3 的 S 断言仍在，核对范围扩大到整片。
        self.assertEqual(struct.unpack_from('<I', hand, 632)[0], 80160)
        bad = bytearray(hand)
        struct.pack_into('<I', bad, 632, 80000)
        self.assertEqual(json.loads(compare('W', bytes(bad), hand))['different'], 1)
        self.assertRaises(ValueError, compare, 'W', hand[:-1], hand)
        self.assertRaises(ValueError, compare, 'W', hand, hand + bytes(120))

    def test_stop_reason(self):
        from decision import judge
        s = snap()
        self.assertEqual(json.loads(judge(line(dict(s, cached=[1, 8, 'B0']))))['state'],
                         'receipt_only')
        self.assertEqual(json.loads(judge(line(dict(s, cached=[1, 8, 'B1']))))['state'],
                         'stop')
        self.assertEqual(json.loads(judge(line(dict(s, pending=[2]))))['state'],
                         'conflict')
        last = dict(s, k=1, bits=15, locked=True)
        self.assertEqual(json.loads(judge(line(last))),
                         {'state': 'stop', 'consumed': 15, 'completed': True})
        self.assertRaises(ValueError, judge, line(dict(s, world=8)))

    def test_denominator(self):
        from verify import compare
        from signed_examples import signed_r
        q = signed_r()
        q['m']['LS1'] = [1]
        self.assertRaises(ValueError, compare, 'R', line(q), line(signed_r()))


try:
    unittest.main(verbosity=2)
finally:
    report()
