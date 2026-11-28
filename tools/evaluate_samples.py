"""Compare labelled RGB samples; no camera, image decoding or target model.

CSV columns: label,group,target_r,target_g,target_b,pred_r,pred_g,pred_b
Optional: observed_r,observed_g,observed_b (all three required together).
Values are encoded 0..255 floats. They are not exposure stops or Delta E.
Rows are equally weighted; clipping is reported, never silently discarded.
SPDX-License-Identifier: GPL-3.0-only
"""
import argparse
import csv
import json
import math
from pathlib import Path


def metrics(a, b):
    errors = [abs(x - y) for row_a, row_b in zip(a, b) for x, y in zip(row_a, row_b)]
    if not errors:
        return None
    ordered = sorted(errors)
    pos = (len(ordered) - 1) * .95
    lo, hi = math.floor(pos), math.ceil(pos)
    return dict(channels=len(errors), mae=sum(errors) / len(errors),
                rmse=math.sqrt(sum(v * v for v in errors) / len(errors)),
                p95_abs=ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo),
                max_abs=max(errors))


def read_samples(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        names = reader.fieldnames or []
        required = ['label', 'group'] + [p + '_' + c for p in ('target', 'pred') for c in 'rgb']
        observed = ['observed_' + c for c in 'rgb']
        if len(names) != len(set(names)) or not set(required) <= set(names):
            raise ValueError('Missing or duplicate CSV columns')
        has_observed = bool(set(observed) & set(names))
        if has_observed and not set(observed) <= set(names):
            raise ValueError('Provide all three observed channels')
        allowed = set(required + observed)
        if set(names) - allowed:
            raise ValueError('Unexpected CSV columns')
        rows = []
        for n, item in enumerate(reader, 2):
            row = dict(label=item['label'], group=item['group'])
            if not row['label'] or not row['group'] or None in item:
                raise ValueError('Malformed sample at row ' + str(n))
            for prefix in ('target', 'pred') + (('observed',) if has_observed else ()):
                values = [float(item[prefix + '_' + c]) for c in 'rgb']
                if not all(math.isfinite(v) and 0 <= v <= 255 for v in values):
                    raise ValueError('Invalid encoded RGB at row ' + str(n))
                row[prefix] = values
            rows.append(row)
    if not rows:
        raise ValueError('Empty sample set')
    if len({r['label'] for r in rows}) != len(rows):
        raise ValueError('Sample labels must be unique')
    return rows


def evaluate(rows):
    pairs = [('prediction_vs_target', 'pred', 'target')]
    if 'observed' in rows[0]:
        pairs += [('physical_vs_prediction', 'observed', 'pred'),
                  ('physical_vs_target', 'observed', 'target')]
    def summarize(subset):
        result = {name: metrics([r[a] for r in subset], [r[b] for r in subset]) for name, a, b in pairs}
        result['samples'] = len(subset)
        result['boundary_channels'] = {p: sum(v <= 1 or v >= 254 for r in subset for v in r[p])
                                       for p in ('target', 'pred', 'observed') if p in subset[0]}
        return result
    return dict(schema='native-looks-encoded-rgb-comparison/1', units='0..255 encoded RGB code values',
                equal_sample_weights=True, clip_channels_excluded=False,
                overall=summarize(rows), groups={g: summarize([r for r in rows if r['group'] == g])
                                                for g in sorted({r['group'] for r in rows})},
                samples=[dict(label=r['label'], group=r['group'], **summarize([r])) for r in rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = evaluate(read_samples(args.csv))
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')
    print(json.dumps(result['overall'], allow_nan=False))


if __name__ == '__main__':
    main()
