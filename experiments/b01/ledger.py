"""只核区间和单个调用的元数据。无制表、调度和执行接口。"""

# 摘录 calls 23..29，独立按材料轴定义，不从待核清单推标准。
RULES = (
    ('delivery', 4 * 4, 'W:end7 R:end7 R:end11 D:before8'),
    ('rename', 8 * 2, 'R:end7 D:before8'),
    ('future', 8 * 2, 'R:end7 D:before8'),
    ('audit', 8 * 2, 'R:end7 D:before8'),
    ('stop', 4 + 2, 'D:before_permit'),
    ('influence', 2 + 2, 'R:second_delivered'),
    ('boundary', 4, 'R:end3 R:end7'),
    ('door', 3, 'R:end3'),
    ('original', 1, 'R:end11'),
    ('revision', 1, 'R:end15'),
    ('missing', 1, 'R:end11'),
    ('empty', 1, 'D:before2'),
)


def check(raw):
    if type(raw) is not str or len(raw) > 2048 or not raw.isascii():
        raise ValueError('metadata')
    header, *rows = raw.splitlines() or ['']
    if header != 'first,last,family,sources,probes':
        raise ValueError('columns')
    total = 0
    for row, (family, count, probes) in zip(rows, RULES, strict=True):
        last = total + count * len(probes.split())
        if row != f'{total + 1},{last},{family},{count},{probes}':
            raise ValueError('range or role')
        total = last
    if total != 185:
        raise ValueError('quota')
    return total, 2 * total


def entry(raw, ordinal):
    """仅定位一个独立调用。奇数读口，偶数同截点 V，无被测内容。"""
    if type(ordinal) is not int or not 1 <= ordinal <= check(raw)[1]:
        raise ValueError('ordinal')
    pair = (ordinal + 1) // 2
    for row in raw.splitlines()[1:]:
        first, last, _, _, probes = row.split(',')
        if int(first) <= pair <= int(last):
            choices = probes.split()
            port, cut = choices[(pair - int(first)) % len(choices)].split(':')
            return pair, port if ordinal % 2 else 'V', cut
    raise ValueError('range')


def validate_slot(raw, item):
    """预检单行外层元数据。没有向部件分发载荷的逻辑。"""
    from schema import integer, must, require_keys

    require_keys(item, 'call pair family source port cut version checks')
    call = integer(item['call'], 1, 370)
    pair, port, cut = entry(raw, call)
    integer(item['pair'], pair, pair)
    peer = call-1 if port == 'V' else 0
    integer(item['checks'], peer, peer)
    must(item['version'] == 'base' and item['port'] == port and item['cut'] == cut)
    for line in raw.splitlines()[1:]:
        begin, last, family, _, names = line.split(',')
        if int(begin) <= pair <= int(last):
            source = (pair-int(begin))//len(names.split()) + 1
            integer(item['source'], source, source)
            must(item['family'] == family)
            return
    raise ValueError('slot')
