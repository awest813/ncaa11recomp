#!/usr/bin/env python3
"""Identify Play Now logos in same-camera crops using the roster artwork."""
import argparse
from collections import Counter
import csv
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def normalized(pixels, visible):
    ys, xs = np.where(visible)
    if not len(xs):
        raise ValueError('No visible logo found in the supplied crop')
    box = np.s_[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    neutral = np.where(visible[box][:, :, None], pixels[box], 30).astype('uint8')
    return np.asarray(Image.fromarray(neutral).resize((40, 40), Image.Resampling.BILINEAR),
                      dtype=np.float32)


def backdrop(captures):
    # For each location, the most frequent exact RGB value across teams is
    # usually the uncovered menu. The median would blend unrelated marks.
    height, width = captures.shape[1:3]
    background = np.empty((height, width, 3), dtype='uint8')
    for y in range(height):
        rgb = captures[:, y].astype('uint32')
        colors = (rgb[:, :, 0] << 16) | (rgb[:, :, 1] << 8) | rgb[:, :, 2]
        colors.sort(axis=0)
        # For each column, locate equal-color runs in sorted sample order.
        # The first longest run preserves the original RGB tie break.
        first = np.ones(colors.shape, dtype=bool)
        first[1:] = colors[1:] != colors[:-1]
        indices = np.arange(len(colors))[:, None]
        starts = np.maximum.accumulate(np.where(first, indices, 0), axis=0)
        longest = (indices - starts).argmax(axis=0)
        mode = colors[longest, np.arange(width)]
        background[y, :, 0] = mode >> 16
        background[y, :, 1] = (mode >> 8) & 255
        background[y, :, 2] = mode & 255
    return background.astype('int16')


def read_crop(path, box):
    with Image.open(path) as image:
        if not (0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height):
            raise ValueError(f'Emblem crop outside {path}')
        return np.array(image.convert('RGB').crop(box))


def compare_controls(frame, thumbnail, box, background, hd_reference, stock_reference):
    name = f'frame_{frame:05}.png'
    controls = []
    for folder in (hd_reference, stock_reference):
        pixels = read_crop(folder / name, box)
        # The selected emblem still moves slightly over adjacent display fields.
        controls.append(normalized(pixels, np.abs(pixels - background).max(axis=2) > 15))
    hd, stock = controls
    # Score the parts of the emblem that actually distinguish the two captures.
    # Otherwise identical menu pixels can hide a fallback to original artwork.
    changed = np.abs(hd - stock).max(axis=2) > 16
    if not changed.any():
        raise ValueError(f'Frame {frame} has indistinguishable stock and HD controls')
    hd_error = np.abs(thumbnail[changed] - hd[changed]).mean()
    stock_error = np.abs(thumbnail[changed] - stock[changed]).mean()
    return int(changed.sum()), float(hd_error), float(stock_error)


def audit(frames, captures, box, report, expected, period='2010', backdrop_paths=None,
          controls=None):
    with (ROOT / 'docs/hd/team-logo-roster.csv').open(newline='') as stream:
        schools = list(csv.DictReader(stream))
    references = []
    for school in schools:
        source = Path(school['source'])
        folder = 'custom-marks' if source.parent == Path('custom') else 'logo-library'
        with Image.open(ROOT / 'assets/hd' / folder / source.name) as image:
            rgba = np.array(image.convert('RGBA'))
        references.append(normalized(rgba[:, :, :3], rgba[:, :, 3] > 100))
    references = np.stack(references)
    paths = [captures / f'frame_{frame:05}.png' for frame in frames]
    # Several historical seasons reuse the same school logo. Use the
    # wider current-team cycle when estimating the uncovered menu.
    source_paths = backdrop_paths or paths
    samples = np.empty((len(source_paths), box[3] - box[1], box[2] - box[0], 3), dtype='uint8')
    for i, path in enumerate(source_paths):
        samples[i] = read_crop(path, box)
    background = backdrop(samples)
    del samples
    counts = Counter()
    mismatches = []
    with report.open('w', newline='') as stream:
        writer = csv.writer(stream)
        columns = ['frame', 'school', 'menu_slot', 'runner_up', 'mean_rgb_error', 'margin']
        if controls:
            columns += ['control_pixels', 'hd_control_error', 'stock_control_error']
        writer.writerow(columns)
        for frame, path in zip(frames, paths):
            pixels = read_crop(path, box)
            visible = np.abs(pixels - background).max(axis=2) > 15
            thumbnail = normalized(pixels, visible)
            errors = np.abs(references - thumbnail).mean(axis=(1, 2, 3))
            best, second = np.argsort(errors)[:2]
            school = schools[best]
            counts[school['school']] += 1
            if frame in expected and school['school'] != expected[frame]:
                mismatches.append((frame, expected[frame], school['school']))
            row = [frame, school['school'], school['menu_slot'], schools[second]['school'],
                   round(float(errors[best]), 2), round(float(errors[second] - errors[best]), 2)]
            if controls:
                count, hd_error, stock_error = compare_controls(frame, thumbnail, box, background, *controls)
                row += [count, round(hd_error, 2), round(stock_error, 2)]
                if hd_error >= stock_error:
                    mismatches.append((frame, 'HD artwork', 'closer to stock or tied'))
            writer.writerow(row)
    if mismatches:
        raise SystemExit(f'Unexpected logo matches (frame, expected, observed): {mismatches}')
    print(f'{len(frames)} captures, {len(counts)} distinct marks, {len(expected)} checked against the cycle.')
    if period == '2010':
        missing = sorted(s['school'] for s in schools if s['school'] not in counts)
        repeated = sorted(s for s in counts if counts[s] > 1)
        print(f'Missing: {missing}. Repeated: {repeated}.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cycle', type=Path, help='CSV with frame and roster_period columns')
    parser.add_argument('captures', type=Path, help='Directory of team picker frame_NNNNN.png crops')
    parser.add_argument('report', type=Path)
    parser.add_argument('--period', choices=('2010', 'Historical'), default='2010',
                        help='Play Now roster section to compare (default: 2010)')
    parser.add_argument('--backdrop-captures', type=Path,
                        help='Directory containing the 2010 team crops at the same resolution and position')
    parser.add_argument('--controls', type=Path, nargs=2, metavar=('HD', 'STOCK'),
                        help='Compare against verified HD and stock captures at the same frames and camera')
    parser.add_argument('--box', type=int, nargs=4, required=True, metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'),
                        help='Fixed emblem-only region in each capture')
    args = parser.parse_args()
    with args.cycle.open(newline='') as stream:
        cycle = list(csv.DictReader(stream))
    rows = [row for row in cycle if row['roster_period'] == args.period]
    frames = [int(row['frame']) for row in rows]
    expected = {int(row['frame']): row['school'] for row in rows if row.get('school')}
    if not frames or len(set(frames)) != len(frames):
        parser.error(f'Expected a nonempty {args.period} cycle with distinct frames')
    backdrop_paths = None
    if args.backdrop_captures:
        backdrop_paths = [args.backdrop_captures / f"frame_{int(row['frame']):05}.png"
                          for row in cycle if row['roster_period'] == '2010']
        if not backdrop_paths:
            parser.error('The cycle has no 2010 frames for the requested backdrop')
    audit(frames, args.captures, args.box, args.report, expected, args.period, backdrop_paths,
          args.controls)
