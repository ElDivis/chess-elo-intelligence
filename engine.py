"""Exact rank-anchor normalization, with no external dependencies."""
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import argparse
import csv
import json

RANKS = tuple(range(5, 101, 5))
BASE_PERIOD = '2026-01'


def index(anchors):
    if set(anchors) != set(RANKS):
        raise ValueError('Exactly the 20 reference positions (5, 10, ..., 100) are required')
    values = [anchors[r] for r in RANKS]
    if any(type(v) is not int or v <= 0 for v in values):
        raise ValueError('Ratings must be positive integers')
    if any(a < b for a, b in zip(values, values[1:])):
        raise ValueError('Ratings must be non-increasing by position')
    return sum(map(Decimal, values)) / Decimal(len(RANKS))


def anchors_from_ratings(ratings):
    """Callers must audit identities and activity first."""
    ratings = list(ratings)
    if any(type(v) is not int or v <= 0 for v in ratings):
        raise ValueError('Ratings must be positive integers')
    ranked = sorted(ratings, reverse=True)
    if len(ranked) < 100:
        raise ValueError('At least 100 eligible players required')
    return {r: ranked[r-1] for r in RANKS}


def adjusted(rating, period_index, base_index):
    return Decimal(rating) + base_index - period_index


def load_anchors(path):
    periods = defaultdict(dict)
    provenance = {}
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            period, rank = row['period'], int(row['position'])
            if rank in periods[period]:
                raise ValueError(f'Duplicate anchor: {period} / {rank}')
            periods[period][rank] = int(row['rating'])
            meta = (row['source_url'], row['audit_status'])
            if period in provenance and provenance[period] != meta:
                raise ValueError(f'Inconsistent provenance: {period}')
            provenance[period] = meta
    return periods, provenance


def report(path):
    periods, provenance = load_anchors(path)
    indices = {period: index(anchors) for period, anchors in periods.items()}
    base = indices[BASE_PERIOD]
    return {'version': '0.1.1', 'base_period': BASE_PERIOD,
            'base_index': str(base), 'periods': [
                {'period': p, 'index': str(i), 'correction': str(base-i),
                 'source_url': provenance[p][0], 'audit_status': provenance[p][1]}
                for p, i in sorted(indices.items())]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--anchors', type=Path, default=Path(__file__).parent / 'data' / 'reference_anchors.csv')
    args = parser.parse_args()
    print(json.dumps(report(args.anchors), indent=2, ensure_ascii=False))
