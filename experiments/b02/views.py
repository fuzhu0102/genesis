"""Measure what is distinguishable in the published examples, not identity."""
import json
from pathlib import Path


def project(pair, variant, level):
    if set(variant) - {'insert', 'independent', 'review'}:
        raise ValueError('unexpected variant field')
    if level not in 'ABC' or len(level) != 1:
        raise ValueError('unknown evidence level')
    visible = {'question': pair['question'], 'end': pair['end']}
    if level != 'A':
        events = list(pair['common_events'])
        if 'insert' in variant:
            events.append(variant['insert'])
        visible['events'] = sorted(events, key=lambda event: event[0])
    if level == 'C':
        visible['independent'] = (variant['independent'] if 'independent' in variant
                                  else pair['independent'])
    return json.dumps(visible, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def signatures(pairs):
    result = {}
    for pair in pairs:
        left, right = pair['variants']
        result[pair['family']] = [project(pair, left, layer) == project(pair, right, layer)
                                  for layer in 'ABC']
    return result


if __name__ == '__main__':
    examples = json.loads(Path(__file__).with_name('examples.json').read_bytes())
    print(json.dumps(signatures(examples['pairs'])))
