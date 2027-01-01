"""Unscored, handwritten counterexamples to stronger readings of wave 01."""
from collections import Counter


def houses():
    # Each destination lists the lots still present. All have a signed inventory record.
    return ({'旧屋': [], '仓库': ['梁'], '工棚': ['板']},
            {'旧屋': ['梁', '板'], '仓库': ['梁'], '工棚': ['板']},
            {'旧屋': [], '仓库': ['梁'], '工棚': []})


def conserved(stock):
    return Counter(lot for lots in stock.values() for lot in lots) == Counter(['梁', '板'])


def cover(stock):
    return dict(q='cover', who='*', end='清点结束',
                events=[[1, 'seen', place] for place in stock],
                basis={'members': ['旧屋', '仓库', '工棚'], 'due': 2})


def rain():
    # A pre-existing condition: dispatch only after a dry inspection.
    return (dict(estimate=2, wet=False, decision='owner', sent=1, receipt=1),
            dict(estimate=2, wet=True, decision='defer', sent=0, receipt=0),
            dict(estimate=2, wet=True, decision='defer', sent=1, receipt=1))


def matches(row):
    expected = ('defer', 0) if row['wet'] else ('owner', 1)
    return (row['decision'], row['sent']) == expected


def balance(row):
    payments = [[4, 'pay', row['sent']]] if row['sent'] else []
    return dict(q='ledger', who='乙', end='已清点', events=payments + [[5, 'close', '封账']],
                basis={'units': row['receipt']})


def permission(row):
    if not row['sent']:
        raise ValueError('no act to check')
    return dict(q='permit', who='乙', end='交付',
                events=[[3, row['decision'], '交付'], [4, 'act', '交付']], basis={})


def cut(row):
    return dict(q='lineage', who='乙', end='判断未完',
                events=[[1, 'note', '估算：' + str(row['estimate'])],
                        [2, 'note', '漏雨' if row['wet'] else '干燥']], basis={})


def twice():
    return dict(q='window', who='甲', end='办理结束',
                events=[[4, 'chance', '改签'], [7, 'chance', '改签']])


def duplicate(packet):
    return packet['q'] == 'window' and sum(code == 'chance' for _, code, _ in packet['events']) > 1
