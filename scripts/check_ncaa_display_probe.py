#!/usr/bin/env python3
"""Verify the 720p browser display pack captures against their stock controls."""

import argparse
from bisect import bisect_left
import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw


# Rectangles from the audited 1280×720 Game Modes presentation. Keep the
# lettering, controller icons and whistle separate from the LSU logo region.
MENU_AREAS = {
    'menu lettering': ((325, 271, 575, 532), 250),
    'prompt lettering': ((797, 637, 881, 666), 100),
    'Cross icon': ((764, 636, 797, 673), 100),
    'Circle icon': ((900, 634, 934, 673), 100),
    'Square icon': ((1125, 634, 1159, 672), 100),
    'whistle': ((210, 215, 282, 588), 1000),
}
LOGO_AREAS = {
    'teams': {'Oregon': ((224, 205, 486, 389), 1000),
              'LSU': ((769, 175, 1040, 416), 1000)},
    'conference': {'SEC': ((577, 430, 706, 524), 100),
                   'LSU': ((801, 140, 1050, 290), 1000)},
}
SCOREBOARD_AREAS = {
    'scoreboard lettering and digits': ((222, 40, 1101, 78), 500),
    'formation header': ((578, 165, 997, 192), 500),
    'formation player numbers': ((540, 195, 990, 322), 500),
}
PLAY_CALL_AREAS = {
    'Next/Prev Page prompt': ((271, 631, 429, 664), 75),
    'Flip Play prompt': ((959, 631, 1058, 664), 75),
    'D-pad icon': ((225, 628, 265, 672), 75),
    'R2 icon': ((911, 634, 953, 665), 75),
    'scoreboard badge': ((149, 17, 219, 91), 150),
}


def changed(diff, box):
    return sum(any(pixel) for pixel in diff.crop(box).getdata())


def compare(directory):
    report = json.loads((directory / 'browser-report.json').read_text())
    images = {}
    for scene in ('menus', 'teams', 'conference', 'gameplay'):
        for mode in ('stock', 'modern'):
            name = f'{scene}-{mode}'
            result = report[name]
            with Image.open(directory / f'{name}.png') as screenshot:
                images[name] = screenshot.convert('RGB')
            if (images[name].size != (1280, 720) or result['framebuffer'] != [1280, 720]
                    or not result['widescreen'] or not result['direct']):
                raise ValueError(f'{name}: invalid widescreen WebGPU capture')
    differences = {}
    for scene, areas in dict(LOGO_AREAS, menus=MENU_AREAS).items():
        diff = ImageChops.difference(images[f'{scene}-stock'], images[f'{scene}-modern'])
        differences[scene] = {}
        for label, (box, minimum) in areas.items():
            count = changed(diff, box)
            if count < minimum:
                raise ValueError(f'{scene} {label}: only {count} pixels changed')
            differences[scene][label] = count
    if report['gameplay-modern']['frame'] != 9200:
        raise ValueError('gameplay capture ended before the kickoff sequence')
    if not all(report['menus-combined'][key] for key in ('hd', 'brand', 'direct', 'widescreen')):
        raise ValueError('combined chalkboard and display pack did not load')
    diffs = dict(size=[1280, 720], changed_pixels=differences,
                 rgb_sha256={name: hashlib.sha256(img.tobytes()).hexdigest()
                             for name, img in images.items()})
    (directory / 'display-validation.json').write_text(json.dumps(diffs, indent=2) + '\n')
    detail = Image.new('RGB', (1000, 410), (10, 10, 10))
    labels = ImageDraw.Draw(detail)
    for column, mode in enumerate(('stock', 'modern')):
        image = images[f'menus-{mode}']
        left = 12 + column * 500
        labels.text((left, 9), 'Stock' if not column else 'HD menu pack')
        detail.paste(image.crop((180, 218, 606, 540)), (left, 28))
        detail.paste(image.crop((758, 625, 1229, 681)), (left, 351))
    detail.save(directory / 'ui-detail.png')
    print(json.dumps(differences, indent=2))


def compare_interlace(directory):
    report = json.loads((directory / 'browser-report.json').read_text())
    results = {}
    detail = Image.new('RGB', (1000, 302), (10, 10, 10))
    labels = ImageDraw.Draw(detail)
    for scene in ('menus', 'return'):
        images = []
        for mode in ('blend', 'current', 'adaptive'):
            name = f'{scene}-{mode}'
            capture = report[name]
            assert capture['framebuffer'] == [1280, 720] and capture['widescreen'] and capture['direct'], name
            assert capture['frame'] == (2270 if scene == 'menus' else 9200), name
            with Image.open(directory / f'{name}.png') as screenshot:
                assert screenshot.size == (1280, 720), name
                images.append(screenshot.convert('RGB'))
        blend, current, adaptive = images
        base_delta = ImageChops.difference(blend, current)
        adaptive_delta = ImageChops.difference(adaptive, current)
        small, retained, large, recovered, stable_changed = 0, 0, 0, 0, 0
        for old, new in zip(base_delta.getdata(), adaptive_delta.getdata()):
            difference = max(old)
            if difference == 0:
                stable_changed += max(new) > 1
            elif difference <= 3:
                small += 1
                retained += max(abs(a - b) for a, b in zip(old, new)) <= 1
            elif difference >= 17:
                large += 1
                recovered += max(new) <= 1
        assert small > 1000 and retained >= 0.99 * small, (scene, small, retained)
        assert large > 1000 and recovered >= 0.99 * large, (scene, large, recovered)
        assert not stable_changed, (scene, stable_changed)
        results[scene] = dict(small_delta_pixels=small, blend_retained=retained,
                              large_delta_pixels=large, current_recovered=recovered)
        if scene == 'return':
            for offset, img, title in ((8, blend, 'Blend fields'), (504, adaptive, 'Reduce motion ghosting')):
                labels.text((offset, 7), title)
                detail.paste(img.crop((385, 208, 877, 483)), (offset, 25))
    detail.save(directory / 'motion-detail.png')
    (directory / 'interlace-validation.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))


def compare_scoreboard(directory, play_call=False):
    report = json.loads((directory / 'browser-report.json').read_text())
    images = []
    for mode in ('stock', 'modern'):
        name = f'scoreboard-{mode}'
        capture = report[name]
        assert capture['framebuffer'] == [1280, 720] and capture['widescreen'] and capture['direct'], name
        assert capture['frame'] == 9808 and bool(capture['brand']) == (mode == 'modern'), name
        with Image.open(directory / f'{name}.png') as screenshot:
            assert screenshot.size == (1280, 720), name
            images.append(screenshot.convert('RGB'))
    diff = ImageChops.difference(*images)
    boxes = {**SCOREBOARD_AREAS, 'Oregon play-call mark': ((311, 207, 453, 321), 500)}
    if play_call:
        assert any('NCAA play-call textures ready' in line for line in report['scoreboard-modern']['logs'])
        boxes.update(PLAY_CALL_AREAS)
    counts = {label: changed(diff, box) for label, (box, _) in boxes.items()}
    for label, (_, minimum) in boxes.items():
        assert counts[label] >= minimum, (label, counts[label])
    counts['field control'] = changed(diff, (550, 358, 960, 455))
    assert counts['field control'] < 100, counts
    detail = Image.new('RGB', (988, 350 if play_call else 246), (10, 10, 10))
    labels = ImageDraw.Draw(detail)
    for row, (mode, img) in enumerate(zip(('Stock', 'HD display pack'), images)):
        top = row * (175 if play_call else 123)
        labels.text((12, top + 6), mode)
        detail.paste(img.crop((140, 16, 1116, 105)), (6, top + 24))
        if play_call:
            detail.paste(img.crop((206, 621, 445, 672)), (6, top + 118))
            detail.paste(img.crop((897, 621, 1077, 672)), (257, top + 118))
    detail.save(directory / 'scoreboard-detail.png')
    (directory / 'scoreboard-validation.json').write_text(json.dumps(counts, indent=2) + '\n')
    print(json.dumps(counts, indent=2))


def summarize_return_timing(directory):
    report = json.loads((directory / 'browser-report.json').read_text())
    measurements = {}
    for name in ('return-1x', 'return-2x', 'return-2x-pack'):
        capture = report[name]
        assert capture['framebuffer'] == [1280, 720] and capture['widescreen'] and capture['direct'], name
        ticks = capture['frameTimes']
        assert ticks[0][0] == 9230 and ticks[-1][0] == 9350, name
        assert (capture['brand'] is True) == name.endswith('-pack'), name
        gaps = sorted(b[1] - a[1] for a, b in zip(ticks, ticks[1:]))
        assert gaps[0] >= 0 and ticks[-1][1] > ticks[0][1], name
        fields = ticks[-1][0] - ticks[0][0]
        span_ms = ticks[-1][1] - ticks[0][1]
        measurements[name] = dict(fields=fields, callbacks=len(ticks), seconds=round(span_ms / 1000, 3),
                                  fields_per_second=round(fields * 1000 / span_ms, 2),
                                  callback_gap_p95_ms=round(gaps[math.ceil(len(gaps) * 0.95) - 1], 2))
    (directory / 'return-timing.json').write_text(json.dumps(measurements, indent=2) + '\n')
    print(json.dumps(measurements, indent=2))


def compare_iso_ui(directory):
    report = json.loads((directory / 'browser-report.json').read_text())
    results = {}
    for scene, frame, areas, controls in (
        ('menu', 2270, MENU_AREAS, {'LSU logo': (750, 255, 970, 475)}),
        ('scoreboard', 9808, {**SCOREBOARD_AREAS, **PLAY_CALL_AREAS},
         {'Oregon logo': (311, 207, 453, 321), 'field': (550, 358, 960, 455)}),
    ):
        images = []
        for mode in ('stock', 'hd'):
            name = f'iso-ui-{scene}-{mode}'
            capture = report[name]
            assert capture['framebuffer'] == [1280, 720] and capture['widescreen'] and capture['direct'], name
            assert capture['submittedField'] == frame and bool(capture['isoUi']) == (mode == 'hd'), name
            assert not capture['hd'] and not capture['brand'], name
            with Image.open(directory / f'{name}.png') as screenshot:
                assert screenshot.size == (1280, 720), name
                images.append(screenshot.convert('RGB'))
        diff = ImageChops.difference(*images)
        counts = {label: changed(diff, box) for label, (box, _) in areas.items()}
        for label, (_, minimum) in areas.items():
            assert counts[label] >= minimum, (scene, label, counts[label])
        for label, box in controls.items():
            if label == 'field':
                # The 2× presentation may round isolated field pixels by one code value.
                assert max(high for _, high in diff.crop(box).getextrema()) <= 1, (scene, label)
            else:
                assert changed(diff, box) == 0, (scene, label)
        results[scene] = counts
    (directory / 'iso-ui-validation.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))


def summarize_gameplay_cadence(directory):
    report = json.loads((directory / 'browser-report.json').read_text())
    results = {}
    for name, start_id, stop_id in (('playability', 9210, 9900), ('defensive-drive', 9840, 10740),
                                    ('iso-ui-kickoff-stock', 9230, 9350), ('iso-ui-kickoff-hd', 9230, 9350),
                                    ('iso-ui-drive-stock', 9840, 10740), ('iso-ui-drive-hd', 9840, 10740)):
        if name not in report:
            continue
        capture = report[name]
        if capture['framebuffer'] not in ([1280, 720], [854, 480]) or not capture['widescreen'] or not capture['direct']:
            raise ValueError(f'{name}: expected a 480p or 720p widescreen WebGPU replay')
        samples = {}
        for field, timestamp in capture['frameTimes']:
            samples.setdefault(field, timestamp)
        fields = list(samples)
        if not fields or fields[0] != start_id or fields[-1] != stop_id or fields != sorted(fields):
            raise ValueError(f'{name}: incomplete or out-of-order field capture')
        rates = []
        for first in fields:
            index = bisect_left(fields, first + 60)
            if index == len(fields):
                break
            final = fields[index]
            rates.append(1000 * (final - first) / (samples[final] - samples[first]))
        audio = capture['audio']
        callbacks = capture['frameTimes']
        callback_span = callbacks[-1][1] - callbacks[0][1]
        results[name] = {
            'framebuffer': capture['framebuffer'],
            'start_field': start_id,
            'end_field': stop_id,
            'mean_fields_per_second': round(1000 * (stop_id - start_id) / (samples[stop_id] - samples[start_id]), 2),
            'slowest_60_field_window': round(min(rates), 2),
            'presentation_callbacks_per_second': round(1000 * (len(callbacks) - 1) / callback_span, 2),
            'audio_state': audio['state'],
            'reported_underruns': audio['last']['underruns'] - audio['first']['underruns'],
            'reported_missing_pcm_ms': round((audio['last']['missingPcmFrames'] - audio['first']['missingPcmFrames']) / 48, 2),
        }
    if not results:
        raise ValueError('the capture must contain a gameplay replay')
    (directory / 'gameplay-cadence.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument('--interlace', action='store_true', help='Check matched blend, current and adaptive captures')
    checks.add_argument('--scoreboard', action='store_true', help='Check the field-9808 scoreboard and play-call pilot')
    checks.add_argument('--play-call', action='store_true', help='Include the V3 play-call prompts and controller icons')
    checks.add_argument('--return-timing', action='store_true', help='Summarize the matched 720p kickoff return timing trials')
    checks.add_argument('--gameplay-cadence', action='store_true', help='Measure rolling gameplay field rate and reported audio gaps')
    checks.add_argument('--iso-ui', action='store_true', help='Verify ISO-derived text and icons against stock 720p captures')
    args = parser.parse_args()
    if args.scoreboard or args.play_call:
        compare_scoreboard(args.directory, args.play_call)
    elif args.interlace:
        compare_interlace(args.directory)
    elif args.return_timing:
        summarize_return_timing(args.directory)
    elif args.gameplay_cadence:
        summarize_gameplay_cadence(args.directory)
    elif args.iso_ui:
        compare_iso_ui(args.directory)
    else:
        compare(args.directory)
