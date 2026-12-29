"""Compare a local recipe bank to the selected public or custom build. No USB."""
import argparse
import json
from pathlib import Path

import build


def compare(data, user_recipe=None):
    expected = build.recipe_bank(user_recipe)
    names = ['STANDARD'] + [code.upper() for code in build.CODES]
    differences = []
    for i, name in enumerate(names):
        block = slice(i * build.SIZE, (i + 1) * build.SIZE)
        if data[block] != expected[block]:
            differences.append({'slot': i, 'code': name})
    return {
        'camera_accessed': False,
        'user_override': user_recipe is not None,
        'matches': data == expected,
        'bytes': len(data),
        'expected_bytes': len(expected),
        'sha256': build.sha(data),
        'expected_sha256': build.sha(expected),
        'different_slots': differences,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bank', type=Path, help='Local recipes.bin or saved readback')
    parser.add_argument('--user-recipe', type=Path, help='Same slot 6 input as build.py')
    args = parser.parse_args()
    try:
        result = compare(args.bank.read_bytes(), args.user_recipe)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0 if result['matches'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
