"""C03 手签开发例。V 的两份材料均不来自 W/R/D。"""
import base64
import json
import struct
import unittest


def line(value):
    return json.dumps(value, separators=(',', ':')).encode() + b'\n'


def signed_clip():
    # 独立签表，逐拍列数。字典 2，未装备槽 U。
    u = 65535
    header = struct.pack('<5H246x', 1, 0, 8, 3, 2)
    rows = (
        (319980, 319968, 80040, 1, 0, 0, 0, 0, 0),
        (319960, 319936, 80080, 1, 1, 0, 1, 0, 0),
        (319940, 319904, 80120, 1, 2, 0, 2, 0, 0),
        (319920, 319872, 80160, 1, 3, 0, 3, 0, 0),
        (319885, 319828, 80200, 2, 0, 3, 4, 1, 1),
        (319865, 319796, 80240, 2, 1, 0, 5, 0, 2),
        (319845, 319764, 80280, 2, 2, 0, 6, 0, 0),
        (319825, 319732, 80320, 2, 3, 0, 7, 0, 0),
    )
    out = bytearray(header)
    for e, w, s, root, child, action, t, used, event in rows:
        out.extend(struct.pack('<8I', e, w, 0, 0, s, 0, 0, 0))
        out.extend(bytes([event, 1, 16, 1]) + bytes(28) if event else bytes(32))
        out.extend(struct.pack('<28H', 4096, 4096, 4145, 0, 4096, 4096,
                               0, 0, 3, 3, 1, root,
                               child, action, 1, t, t, 0, 1, 0, 0, 3, used,
                               u, u, u, 0, int(event != 0)))
    return bytes(out)


def signed_r():
    # t3 左灯，t4 左声。第二段承接旧根，不算独立的等待。
    return dict(cut=7, scope=3, temperature=[0]*8, breaks=[],
                pairs=[[3, 4, 'LS1', '00', 0]], isolated=[], pending=[],
                votes=[['in', 'clear', []]],
                k=[dict(actual='WAIT', confirmed=True, hits={'LS1': '00'},
                        state='pair', mixed=False, comparable=True),
                   dict(actual='WAIT', confirmed=True, hits={},
                        state='none', mixed=True, comparable=False)],
                m={'LS1': [1, 0, 0, 0]}, two_rows=False,
                h={'LS1:00': [[1, 2], [1, 2]]}, unseen_h=[[0, 1], [0, 1]],
                w={'LS1:00': [0, 1]})


class FullCheck(unittest.TestCase):
    def test_whole_clip(self):
        from verify import compare
        original = signed_clip()
        self.assertEqual(json.loads(compare('W', original, signed_clip()))['n'], 672)
        # 只改 t4 灯方向。t7 身体完整不变。另查保留头、末拍 S。
        for offset in (256+4*120+34, 254, 256+7*120+16):
            bad = bytearray(original)
            bad[offset] ^= 1
            result = compare('W', bytes(bad), original)
            report = json.loads(result)
            self.assertEqual(report['different'], 1)
            # 头 128 槽，拍内 8 个内量、32 个事件字节和 28 个字。
            slot = {770: 410, 254: 127, 1112: 608}[offset]
            mask = base64.b64decode(report['diff_bits'], validate=True)
            self.assertEqual(int.from_bytes(mask, 'little'), 1 << slot)
            self.assertLessEqual(len(result), 4096)
        self.assertRaises(ValueError, compare, 'W', original[:-1], original)
        self.assertRaises(ValueError, compare, 'W', b'', b'')

    def test_one_visibility_bit(self):
        from verify import compare
        gold = signed_clip()
        # t4 正前远格为未知。只翻高字节的第 4 位，就会伪称可见空。
        bad = bytearray(gold)
        bad[256+4*120+64+2*3+1] ^= 0x10
        r = json.loads(compare('W', bytes(bad), gold))
        self.assertEqual((r['n'], r['different']), (672, 1))
        bits = base64.b64decode(r['diff_bits'], validate=True)
        self.assertEqual(int.from_bytes(bits, 'little'), 1 << 443)
        self.assertRaises(ValueError, compare, 'W', gold, bytes(bad))
        # 隐藏槽携带数据、台面外观错、凭空多物品都不能签入。
        for slot, value in ((3, 1), (2, 4097), (1, 4352)):
            bad = bytearray(gold)
            struct.pack_into('<H', bad, 256+64+2*slot, value)
            self.assertRaises(ValueError, compare, 'W', gold, bytes(bad))

    def test_r_all_fields(self):
        from verify import compare
        gold = line(signed_r())
        self.assertEqual(json.loads(compare('R', line(signed_r()), gold))['different'], 0)
        bad = signed_r()
        bad['pairs'][0][4] = 1
        self.assertEqual(json.loads(compare('R', line(bad), gold))['different'], 1)
        bad = signed_r()
        bad['h']['LS1:00'][0] = [1, 4]
        self.assertEqual(json.loads(compare('R', line(bad), gold))['different'], 1)
        bad['h']['LS1:00'][0] = [2, 4]
        self.assertEqual(json.loads(compare('R', line(bad), gold))['different'], 0)
        bad['h']['LS1:00'][0] = [1, 0]
        self.assertRaises(ValueError, compare, 'R', line(bad), gold)
        bad = signed_r()
        bad['k'][0].pop('actual')
        self.assertRaises(ValueError, compare, 'R', line(bad), gold)
        bad = signed_r()
        bad['k'][0].update(actual=None, confirmed=False, comparable=False)
        r = json.loads(compare('R', line(bad), gold))
        self.assertEqual(r['observed']['unconfirmed'], 1)
        self.assertEqual(r['observed']['incomparable'], 2)
        self.assertEqual(r['expected']['incomparable'], 1)
        self.assertGreater(r['different'], 0)

    def test_full_report(self):
        from verify import compare
        # 恰好一份八拍片，所有数位翻转。核对结果末位也必须保留。
        signed = signed_clip()
        changed = bytes(255-x for x in signed)
        raw = compare('W', changed, signed)
        self.assertTrue(raw.endswith(b'\n'))
        self.assertLessEqual(len(raw), 4096)
        report = json.loads(raw)
        self.assertEqual(report['different'], 672)
        self.assertEqual(base64.b64decode(report['diff_bits']), b'\xff'*84)

    def test_unknown_and_missing(self):
        from verify import compare
        r = signed_r()
        r['temperature'][4] = None
        r['w'] = {}
        r['votes'] = [['pending', 'ack', [1]]]
        r['k'][1].update(actual=None, confirmed=False)
        r['m'] = {}
        report = json.loads(compare('R', line(r), line(signed_r())))
        self.assertEqual(report['observed']['m_pending'], 1)
        self.assertEqual(report['observed']['missing_T'], 1)
        self.assertEqual(report['observed']['unconfirmed'], 1)
        self.assertGreater(report['missing'], 0)
        self.assertGreater(report['different'], 0)
        self.assertRaises(ValueError, compare, 'R', line(dict(r, extra=1)), line(r))

    def test_d_strict(self):
        from verify import compare
        d = dict(state='stop', consumed=15, completed=True)
        gold = line(d)
        self.assertEqual(json.loads(compare('D', line(d), gold))['different'], 0)
        self.assertEqual(json.loads(compare('D', line(dict(d, state='eligible')),
                                            gold))['different'], 1)
        for raw in (b'{}', b'{"adopt":false,"adopt":false}', line(dict(d, case=3)),
                    line(dict(d, completed=1)), line(dict(d, consumed=True)),
                    line(dict(d, state=None)), line({'adopt': 0})):
            self.assertRaises(ValueError, compare, 'D', raw, gold)
            self.assertRaises(ValueError, compare, 'D', gold, raw)
        self.assertRaises(ValueError, compare, 'D', b'{}', b'{}')
        self.assertEqual(json.loads(compare('D', line({'adopt': False}),
                                            line({'adopt': False})))['n'], 1)
