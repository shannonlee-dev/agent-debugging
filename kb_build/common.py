import argparse
import csv
import hashlib
import json
from pathlib import Path

import yaml


def config_args(default, extra=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default=default)
    if extra:
        extra(parser)
    args = parser.parse_args()
    return yaml.safe_load(Path(args.config).read_text()), args


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write_lines(path, rows):
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows))


def csv_rows(path, encoding='utf-8'):
    with path.open(encoding=encoding, newline='') as file:
        return list(csv.DictReader(file))


def write_csv(path, rows):
    with path.open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def report(checks):
    """checks: 항목 이름 -> (통과 여부, 세부 내용)"""
    for name, (passed, detail) in checks.items():
        print(f"[{'Pass' if passed else 'Fail'}] {name}: {detail}")
    return int(not all(passed for passed, _ in checks.values()))
