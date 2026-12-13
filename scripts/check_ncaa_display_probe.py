#!/usr/bin/env python3
"""Verify the 720p browser display pack captures against their stock controls."""

import argparse
from bisect import bisect_left, bisect_right
import gzip
import hashlib
import json
import math
import re
from statistics import median
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw


def read_browser_report(directory):
    path = directory / 'browser-report.json'
    if path.is_file():
        return json.loads(path.read_text())
    with gzip.open(path.with_suffix('.json.gz'), 'rt', encoding='utf-8') as stream:
        return json.load(stream)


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


def compare_receivers(directory):
    """Compare matching 720p Xbox and original-symbol passing-play frames."""
    scenes = {
        'packaged-receivers': (60150, {'X': (238, 143, 325, 215), 'Y': (913, 145, 1000, 215),
                                        'B': (1132, 162, 1234, 248)}),
        'packaged-shoulders': (12480, {'RB': (368, 139, 460, 211), 'LB': (790, 127, 875, 196),
                                       'X': (48, 126, 123, 191)}),
    }
    report = read_browser_report(directory)
    counts = {}
    for name, (field, regions) in scenes.items():
        captures = []
        for xbox in (True, False):
            key = name if xbox else name + '-symbols'
            result = report[key]
            if (result['frame'] != field or result['submittedField'] != field or not result['direct']
                    or not result['widescreen'] or result['framebuffer'] != [1280, 720]
                    or bool(result['packagedUi']['xbox']) != xbox):
                raise ValueError(f'{key}: mismatched display, prompt setting or field')
            with Image.open(directory / (key + '.png')) as image:
                if image.size != (1280, 720):
                    raise ValueError(f'{key}: wrong screenshot size')
                captures.append(image.convert('RGB'))
        diff = ImageChops.difference(*captures)
        counts[name] = {}
        for label, box in regions.items():
            count = changed(diff, box)
            if count < 1000:
                raise ValueError(f'{name}: {label} changed only {count} pixels')
            counts[name][label] = count
            diff.paste((0, 0, 0), box)
        if diff.getbbox():
            raise ValueError(f'{name}: pixels outside receiver markers changed')
    print(json.dumps(counts, indent=2))


def compare(directory):
    report = read_browser_report(directory)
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
    report = read_browser_report(directory)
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
    report = read_browser_report(directory)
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
    report = read_browser_report(directory)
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
    report = read_browser_report(directory)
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


def disc_read_window(reads, start_ms, stop_ms):
    # Browser file promises can overlap each other and game execution.
    spans = []
    for _, _, _, first, last in reads:
        if not math.isfinite(first) or not math.isfinite(last) or last < first:
            raise ValueError('invalid browser disc read timestamps')
        if last > start_ms and first < stop_ms:
            spans.append((max(first, start_ms), min(last, stop_ms)))
    covered_until = start_ms
    pending_ms = 0
    for first, last in sorted(spans):
        pending_ms += max(0, last - max(first, covered_until))
        covered_until = max(covered_until, last)
    return {'read_count': len(spans), 'pending_ms': round(pending_ms, 2)}


def disc_wait_window(waits, reads, start_ms, stop_ms):
    totals = dict(before_read_ms=0.0, during_read_ms=0.0, after_read_ms=0.0,
                  slot_space_ms=0.0, unmatched_ms=0.0, local_read_ms=0.0)
    count = 0
    for offset, first, last, reason in waits:
        if not math.isfinite(first) or not math.isfinite(last) or last < first or reason not in ('read', 'space', 'local'):
            raise ValueError('invalid worker disc wait')
        lo, hi = max(first, start_ms), min(last, stop_ms)
        if hi <= lo:
            continue
        count += 1
        if reason == 'local':
            totals['local_read_ms'] += hi - lo
            continue
        if reason == 'space':
            totals['slot_space_ms'] += hi - lo
            continue
        # Match on the whole wait before clipping. A request can start or
        # finish outside the field window, and a chunk may be read again.
        matches = [(a, b) for _, pos, _, a, b in reads if pos == offset and a < last and b > first]
        if len(matches) != 1:
            totals['unmatched_ms'] += hi - lo
            continue
        a, b = matches[0]
        totals['before_read_ms'] += max(0.0, min(hi, a) - lo)
        totals['during_read_ms'] += max(0.0, min(hi, b) - max(lo, a))
        totals['after_read_ms'] += max(0.0, hi - max(lo, b))
    return dict(count=count, total_ms=round(sum(totals.values()), 2),
                **{key: round(value, 2) for key, value in totals.items()})


def compare_logo_drive(directory):
    """Compare two executions of the same replay, not independent console captures."""
    report = read_browser_report(directory)
    images, signatures = [], []
    groups = {'stock-drive': 0, 'logos-drive': 3}
    if 'season-drive' in report:
        groups['season-drive'] = 7
    for name, expected in groups.items():
        capture = report[name]
        if (capture['framebuffer'] != [1280, 720] or not capture['widescreen'] or not capture['direct']
                or capture['frame'] != 10740 or capture['submittedField'] != 10740
                or capture['hd'] or capture['isoUi'] or capture['brand']):
            raise ValueError(f'{name}: expected the original UI at field 10740 in widescreen 720p')
        if capture.get('packagedUi', {}).get('groups', 0) != expected:
            raise ValueError(f'{name}: unexpected logo groups')
        pcm = capture.get('spu2Pcm', {})
        if not pcm.get('stereoFrames') or not re.fullmatch('[0-9a-f]{64}', pcm.get('wavSha256', '')):
            raise ValueError('Capture both trials with PLAYABILITY_PCM_DIGEST=1')
        cycles = re.findall(r'\[ee\] stopped after 10740 frames, (\d+) cycles: frame limit reached',
                            '\n'.join(capture['logs']))
        if len(cycles) != 1:
            raise ValueError(f'{name}: missing or ambiguous EE endpoint')
        signatures.append((capture['iso'], capture['interlace'], capture['smoothEdges'], cycles[0], pcm))
        with Image.open(directory / (name + '.png')) as image:
            if image.size != (1280, 720):
                raise ValueError(f'{name}: wrong capture size')
            images.append(image.convert('RGB'))
    if any(signature != signatures[0] for signature in signatures[1:]):
        raise ValueError('Disc, video settings, EE cycles or generated PCM differ')
    diff = ImageChops.difference(*images[:2])
    result = dict(ee_cycles=int(signatures[0][3]), pcm=signatures[0][4],
                  changed_pixels=changed(diff, (0, 0, 1280, 720)), bounds=diff.getbbox())
    # The Oregon at LSU checkpoint shows the midfield paint and a distant
    # stadium banner. Any other change needs separate visual review.
    if changed(diff, (320, 228, 804, 396)) < 1000:
        raise ValueError('Missing custom midfield mark')
    if len(images) == 3:
        # Both squads are featured. Isolate jerseys, helmets and sideline
        # players from the scoreboard, crowd, paint and all other pixels.
        uniforms = ImageChops.difference(images[1], images[2])
        result['uniform_pixels'] = changed(uniforms, (0, 0, 1280, 720))
        if result['uniform_pixels'] < 500:
            raise ValueError('Featured uniform changes missing')
        for box in ((64, 305, 84, 328), (210, 260, 260, 310), (410, 390, 480, 470),
                    (500, 255, 720, 535), (750, 385, 808, 465), (990, 255, 1046, 305),
                    (1224, 165, 1280, 205),
                    # The 2026 hip/thigh textures extend below the old
                    # jersey masks on LSU players and the far sideline.
                    (210, 310, 230, 319), (422, 470, 446, 492), (720, 388, 722, 389),
                    (758, 465, 796, 480), (1018, 305, 1040, 309), (1266, 205, 1280, 210)):
            uniforms.paste((0, 0, 0), box)
        if uniforms.getbbox():
            raise ValueError('Unexpected changes outside the team and sideline areas')
    # The campus pack also paints the far end zone.
    for box in ((320, 228, 804, 396), (744, 104, 770, 122), (320, 126, 925, 146)):
        diff.paste((0, 0, 0), box)
    if diff.getbbox():
        raise ValueError('Unexpected changes outside midfield, end zone and banner regions')
    (directory / 'logo-drive.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    summarize_gameplay_cadence(directory)


def announcer_transcript(capture):
    """Check completed local speech events separately from generated SPU2 PCM."""
    audio = capture.get('seasonAudio', {})
    mode = audio.get('announcer')
    calls = audio.get('calls')
    if mode not in ('voice', 'captions') or not calls:
        raise ValueError('No stadium calls recorded')
    captions = [(label, text) for _, label, text in calls]
    spoken = []
    if mode == 'voice':
        pending = None
        for event, field, voice, text, error in audio.get('speech') or []:
            if error or not voice or not text:
                raise ValueError('Stadium voice playback error')
            if event == 'start' and pending is None:
                pending = (field, voice, text)
            elif event == 'end' and pending and pending[1:] == (voice, text) and field >= pending[0]:
                spoken.append(text)
                pending = None
            else:
                raise ValueError('Unexpected stadium voice event')
        if pending or len(spoken) != len(captions):
            raise ValueError('Incomplete stadium voice playback')
    return mode, captions, spoken


def compare_season_replay(directory, baseline, verify_calls=False):
    """Check endpoints and optionally intermediate 720p canvas samples."""
    old, new = [read_browser_report(d) for d in (baseline, directory)]
    checked = {}
    for name, end in [('season-drive', 10740), ('season-transition', 10740), ('season-minute', 13440), ('season-extended', 17040), ('season-three-minute', 20640),
                      ('season-offense', 16200)]:
        if name not in old:
            continue
        if name not in new:
            raise ValueError(f'{name}: missing candidate replay')
        signatures = []
        for capture in (old[name], new[name]):
            if (capture['framebuffer'] != [1280, 720] or not capture['widescreen'] or not capture['direct']
                    or capture['frame'] != end or capture['submittedField'] != end
                    or capture.get('packagedUi', {}).get('groups') != 7):
                raise ValueError(f'{name}: expected 720p, all school artwork and field {end}')
            pcm = capture.get('spu2Pcm', {})
            cycles = re.findall(rf'\[ee\] stopped after {end} frames, (\d+) cycles: frame limit reached',
                                '\n'.join(capture['logs']))
            if len(cycles) != 1 or not pcm.get('stereoFrames') or not re.fullmatch('[0-9a-f]{64}', pcm.get('wavSha256', '')):
                raise ValueError(f'{name}: missing EE endpoint or generated PCM digest')
            signatures.append((capture['iso'], capture['interlace'], capture['smoothEdges'], cycles[0], pcm))
        if signatures[0] != signatures[1]:
            raise ValueError(f'{name}: disc, display settings, EE cycles or PCM changed')
        fields = []
        if any('fieldRgbaSha256' in capture for capture in (old[name], new[name])):
            artwork = [capture['packagedUi'].get('artSha256') for capture in (old[name], new[name])]
            if any(h is not None and (not isinstance(h, str) or not re.fullmatch('[0-9a-f]{64}', h))
                   for h in artwork):
                raise ValueError(f'{name}: invalid mounted artwork digest')
            if all(artwork) and artwork[0] != artwork[1]:
                raise ValueError(f'{name}: mounted artwork changed, repeat with the same pack')
            fields = [f for f in (9880, 9935, 9941, 10000, 10136, 10400, 10650, 10740,
                                  11480, 12500, 12860, 13160, 13220, 13340, 13440,
                                  14040, 14640, 15240, 15840, 16440, 17040,
                                  17640, 18240, 18840, 19440, 20040, 20640) if f <= end]
            if name == 'season-transition':
                fields = [9880, 10380, 10440, 10460, 10474, 10480, 10482, 10486, 10492, 10512, 10560, 10740]
            if name == 'season-offense':
                fields = [4500, 7200, 7505, 7995, 8564, 9267, 9491, 10379, 12092, 13440, 15000, 16200]
            for capture in (old[name], new[name]):
                hashes = capture.get('fieldRgbaSha256')
                if (not isinstance(hashes, dict) or set(hashes) != set(map(str, fields))
                        or any(not isinstance(h, str) or not re.fullmatch('[0-9a-f]{64}', h) for h in hashes.values())
                        or len(set(hashes.values())) < 2):
                    raise ValueError(f'{name}: missing, invalid or frozen canvas samples')
            for field in fields:
                if old[name]['fieldRgbaSha256'][str(field)] != new[name]['fieldRgbaSha256'][str(field)]:
                    raise ValueError(f'{name}: canvas pixels changed at field {field}')
        with Image.open(baseline / (name + '.png')) as before, Image.open(directory / (name + '.png')) as after:
            if before.size != (1280, 720) or after.size != before.size or ImageChops.difference(
                    before.convert('RGB'), after.convert('RGB')).getbbox():
                raise ValueError(f'{name}: endpoint pixels changed')
        checked[name] = dict(field=end, ee_cycles=int(cycles[0]), pcm=pcm, changed_pixels=0)
        if verify_calls:
            transcript = announcer_transcript(old[name])
            if transcript != announcer_transcript(new[name]):
                raise ValueError(f'{name}: stadium transcript changed')
            checked[name]['matching_captions'] = len(transcript[1])
            checked[name]['completed_voice_calls'] = len(transcript[2])
        if fields:
            checked[name]['matching_canvas_fields'] = fields
            checked[name]['verified_artwork_sha256'] = artwork[0] if all(artwork) else None
    if not checked:
        raise ValueError('Expected season-drive, season-transition, season-minute, season-extended, season-three-minute or season-offense in baseline')
    print(json.dumps(checked, indent=2))


def check_reset_audio(directory, *, report=None, diagnostics=None):
    """Compare raw browser DAC output against pinned independent SPU2 replays."""
    fixtures = Path(__file__).resolve().parents[1] / 'tests' / 'fixtures'
    native = json.loads((fixtures / 'ncaa-reset-clock.json').read_text())
    menu = json.loads((fixtures / 'spu2-status-game-audit.json').read_text())['game_audio']
    game = json.loads((fixtures / 'spu2-offensive-exhibition-audit.json').read_text())
    if report is None:
        report = read_browser_report(directory)
    checked = {}
    for name, reference, digest, presses in (
        ('season-reset', menu['reference'], menu['capture_hashes']['reference-raw.pcm'],
         menu['input_script']),
        ('season-offense', game['reference'], game['trace']['raw_pcm_sha256'],
         game['press'] + ['6900:lup:180']),
    ):
        if name not in report:
            continue
        capture = report[name]
        target = native[name]
        end, cycles = target['fields'], target['ee_cycles']
        if (target.get('native_pcm_sha256', digest) != digest
                or not game['passed'] or game['axis'] != ['6900:ly:0:180']
                or reference['exact_sample_frames'] != reference['stereo_samples']
                or reference['max_channel_error'] or reference['read_mismatches']):
            raise ValueError('Reference audit does not establish exact PCM')
        if (capture['framebuffer'] != [1280, 720] or not capture['widescreen'] or not capture['direct']
                or capture['frame'] != end or capture['submittedField'] != end
                or capture.get('packagedUi', {}).get('groups') != 7
                or capture.get('reset') != dict(cardSha256=game['card_before'], presses=presses)
                or any('[state] loaded frame' in line for line in capture['logs'])):
            raise ValueError(f'{name}: wrong reset, card, script, artwork or display')
        stopped = re.findall(rf'\[ee\] stopped after {end} frames, (\d+) cycles: frame limit reached',
                             '\n'.join(capture['logs']))
        commands = [line for line in capture['logs']
                    if line.startswith(('[dma] starts:', '[gif] path ', '[vif0]', '[vif1]'))]
        pcm = capture.get('spu2Pcm', {})
        commands_match = commands == target['commands']
        audio_matches = (pcm.get('stereoFrames') == reference['stereo_samples']
                         and pcm.get('pcmSha256') == digest)
        if diagnostics is not None:
            diagnostics[name] = dict(fields=end, expected_cycles=cycles, observed_cycles=stopped,
                                     command_counts_match=commands_match,
                                     stereo_frames=pcm.get('stereoFrames'), pcm_sha256=pcm.get('pcmSha256'),
                                     audio_matches=audio_matches)
        mismatches = []
        if stopped != [str(cycles)]:
            mismatches.append(f'expected {cycles} EE cycles, got {stopped}')
        if not commands_match:
            mismatches.append('DMA, GIF or VIF counters changed')
        if not audio_matches:
            mismatches.append(f'expected {reference["stereo_samples"]} stereo frames and {digest}, got {pcm}')
        if mismatches:
            raise ValueError(f'{name}: ' + ', '.join(mismatches))
        checked[name] = dict(fields=end, ee_cycles=cycles, command_counts_match=True,
                             stereo_frames=pcm['stereoFrames'], pcm_sha256=digest)
        if 'previous_ee_cycles' in target:
            checked[name]['historical_cycle_delta'] = cycles - target['previous_ee_cycles']
    if not checked:
        raise ValueError('Expected at least one cold season capture')
    print(json.dumps(checked, indent=2))
    return checked


def observed_cadence(samples, refresh, start, stop):
    """Count distinct fields for the replay and the worst complete second."""
    observed = []
    previous = -math.inf
    for field, timestamp in refresh:
        if not math.isfinite(timestamp) or timestamp < previous:
            raise ValueError('invalid browser refresh timestamps')
        previous = timestamp
        if not start < timestamp <= stop or field not in samples:
            continue
        if observed and field < observed[-1][0]:
            raise ValueError('out-of-order observed fields')
        if not observed or field != observed[-1][0]:
            observed.append((field, timestamp))
    times = [timestamp for _, timestamp in observed]
    result = dict(refresh_observed_fields_per_second=round(1000 * len(times) / (stop - start), 2))
    # A run can average 59 while repeatedly holding individual frames. Use
    # complete intervals only, without counting a partial startup or tail.
    if len(times) >= 2:
        intervals = [(b - a, i) for i, (a, b) in enumerate(zip(times, times[1:]))]
        longest, index = max(intervals, key=lambda pair: pair[0])
        ordered = sorted(dt for dt, _ in intervals)
        result.update(refresh_interval_p99_ms=round(ordered[math.ceil(.99 * len(ordered)) - 1], 2),
                      refresh_intervals_over_25ms=sum(dt > 25 for dt in ordered),
                      longest_refresh_interval_ms=round(longest, 2),
                      longest_refresh_interval_fields=[observed[index][0], observed[index + 1][0]])
        if isinstance(samples, dict):
            # A refresh gap spans the time between submissions plus the
            # change in browser observation delay. The two can overlap.
            (left, a), (right, b) = observed[index:index + 2]
            result['longest_refresh_timing'] = dict(
                submission_interval_ms=round(samples[right] - samples[left], 2),
                first_observation_delay_ms=round(a - samples[left], 2),
                last_observation_delay_ms=round(b - samples[right], 2),
                intervening_submissions=sum(left < field < right for field in samples))
    if stop - start >= 1000:
        # For (t, t+1000] the count can decrease only when an observation
        # exits the left edge. Include the initial interval for startup stalls.
        windows = [(bisect_right(times, start + 1000), start)]
        for t in times:
            if t + 1000 > stop:
                break
            windows.append((bisect_right(times, t + 1000) - bisect_right(times, t), t))
        count, at = min(windows)
        result.update(fewest_updates_in_one_second=count, worst_second_start_ms=round(at - start, 2))
        # Between consecutive left-edge exits, only the right edge
        # can gain updates. The 59th arrival ends a below-target span.
        limit = stop - 1000
        below = longest_dip = run = 0.0
        left = start
        for i in range(len(times) + 1):
            if left >= limit:
                break
            right = min(limit, times[i]) if i < len(times) else limit
            reached = times[i + 58] - 1000 if i + 58 < len(times) else limit
            duration = max(0.0, min(right, reached) - left)
            below += duration
            run += duration
            longest_dip = max(longest_dip, run)
            if reached < right:
                run = 0.0
            left = right
        result.update(rolling_window_span_ms=round(limit - start, 2),
                      rolling_below_59_ms=round(below, 2),
                      longest_rolling_dip_ms=round(longest_dip, 2))
        # Equal-duration bins show how much of a run sustains the target.
        # Avoid overweighting faster sections by sampling on the clock.
        seconds = int((stop - start) // 1000)
        boundaries = [bisect_right(times, start + i * 1000) for i in range(seconds + 1)]
        result.update(complete_seconds=seconds,
                      seconds_at_least_59=sum(b - a >= 59 for a, b in zip(boundaries, boundaries[1:])))
    return result


def animation_timing(samples, refresh, animation):
    """Attribute callback jitter without changing the wall-clock FPS check."""
    if len(animation) != len(refresh):
        raise ValueError('incomplete animation timeline')
    last = -math.inf
    delays, gaps = [], []
    previous = None
    for (field, arrived), (key, stamp) in zip(refresh, animation):
        if key != field or not math.isfinite(stamp) or stamp < last or not math.isfinite(arrived):
            raise ValueError('invalid animation timeline')
        last = stamp
        if field not in samples:
            continue
        delays.append(arrived - stamp)
        if previous is not None:
            left, start, seen = previous
            gaps.append((arrived - seen, stamp - start, left, field))
        previous = field, stamp, arrived
    if not gaps:
        return {}
    elapsed, interval, left, right = max(gaps)
    return dict(animation_intervals_over_25ms=sum(dt > 25 for _, dt, _, _ in gaps),
                longest_animation_interval_ms=round(max(g[1] for g in gaps), 2),
                callback_delay_p99_ms=round(sorted(delays)[math.ceil(.99 * len(delays)) - 1], 2),
                longest_callback_gap=dict(fields=[left, right], wall_ms=round(elapsed, 2),
                                          animation_ms=round(interval, 2),
                                          delay_change_ms=round(elapsed - interval, 2)))


def refresh_gaps(samples, refresh, animation, costs, all_callbacks=False):
    """Join distinct refresh gaps to field counters, without assigning a cause."""
    columns = ['field', 'emulated', 'gpuMs', 'emuIdleMs', 'renderIdleMs', 'queuedAudioMs']
    rows = costs.get('rows', [])
    if (costs.get('columns') != columns or len(rows) != len(samples) or
            any(len(row) != len(columns) or row[0] != field or
                not all(math.isfinite(v) for v in row) for field, row in zip(samples, rows))):
        raise ValueError('incomplete field cost timeline')
    counters = {row[0]: row for row in rows}
    gaps = []
    previous = None
    repeats = 0
    last_tick = last_repeat = None
    max_tick_ms = 0
    for (field, arrived), (_, stamp) in zip(refresh, animation):
        if field not in samples:
            continue
        if last_tick is not None:
            max_tick_ms = max(max_tick_ms, stamp - last_tick)
        last_tick = stamp
        if previous and previous[0] == field:
            repeats += 1
            last_repeat = arrived
            continue
        if previous:
            left, start, seen = previous
            wall, clock = arrived - seen, stamp - start
            if max(wall, clock) > 25:
                a, b = counters[left], counters[field]
                gaps.append(dict(fields=[left, field], wall_ms=round(wall, 2),
                                 animation_ms=round(clock, 2),
                                 submission_ms=round(samples[field] - samples[left], 2),
                                 producer_lead=[a[1] - left, b[1] - field],
                                 queued_audio_ms=[round(a[5], 2), round(b[5], 2)],
                                 gpu_ms=round(b[2] - a[2], 2),
                                 emulation_idle_ms=round(b[3] - a[3], 2),
                                 render_idle_ms=round(b[4] - a[4], 2)))
                if all_callbacks:
                    gaps[-1].update(repeated_callbacks=repeats, longest_tick_ms=round(max_tick_ms, 2),
                                    submission_after_last_repeat_ms=round(samples[field] - last_repeat, 2)
                                    if repeats else None)
        previous = field, stamp, arrived
        repeats = 0
        max_tick_ms = 0
    return gaps


def held_field_details(refresh, observations):
    """Require one queue snapshot per repeated refresh, in callback order."""
    expected = [(field, at) for (prior, _), (field, at) in zip(refresh, refresh[1:]) if field == prior]
    if len(expected) != len(observations):
        raise ValueError('incomplete held field observations')
    for (field, at), row in zip(expected, observations):
        if (row.get('field') != field or row.get('arrival') != at or
                type(row.get('emulated')) is not int or type(row.get('acknowledgementPending')) is not bool or
                not isinstance(row.get('queuedAudioMs'), (int, float)) or not math.isfinite(row['queuedAudioMs'])):
            raise ValueError('invalid held field observation')
    return [dict(field=r['field'], producer_lead=r['emulated'] - r['field'],
                 acknowledgement_pending=r['acknowledgementPending'],
                 queued_audio_ms=round(r['queuedAudioMs'], 2)) for r in observations]


def presentation_coverage(samples, refresh):
    # The last submitted field may reach the next refresh after the timer
    # stops. Count it here without extending the rate measurement.
    seen = {field for field, _ in refresh if field in samples}
    return dict(distinct_submissions=len(samples), distinct_observations=len(seen),
                unobserved_submissions=len(samples) - len(seen))


def submission_details(samples, refresh, rows):
    """Locate unobserved submissions even when refresh callbacks kept up."""
    seen = {field for field, _ in refresh}
    lost = []
    for index, row in enumerate(rows):
        field, emulated, *_, queued = row
        if field in seen:
            continue
        until = samples[rows[index + 1][0]] - samples[field] if index + 1 < len(rows) else None
        lost.append(dict(field=field, producer_lead=emulated - field,
                         queued_audio_ms=round(queued, 2),
                         next_submission_ms=None if until is None else round(until, 2)))
    lowest = min(rows, key=lambda row: row[-1])
    return dict(lowest_queue_ms=round(lowest[-1], 2), lowest_queue_field=lowest[0],
                unobserved_fields=lost)


def playback_failures(result):
    """Check the 720p season target without relying on rounded averages."""
    failures = []
    if (result.get('framebuffer') != [1280, 720] or result.get('artwork_groups') != 7
            or not result.get('artwork_texture_keys')):
        failures.append('expected 720p with all three artwork groups enabled')
    if result.get('distinct_submissions') != result['end_field'] - result['start_field'] + 1:
        failures.append('missing submitted fields or refresh data')
    if result.get('unobserved_submissions') != 0:
        failures.append('incomplete browser observations')
    if result.get('fewest_updates_in_one_second', 0) < 59:
        failures.append('fewer than 59 updates in a rolling second')
    # The worklet publishes counters once per second. Reject a stalled
    # device even if it returned to running by the end of the replay.
    if (result.get('audio_state') != 'running' or result.get('reported_underruns') != 0
            or result.get('audio_rendered_ms', 0) < result['duration_ms'] - 1000
            or not result.get('non_silent_frames')
            or result.get('reported_missing_pcm_ms') != 0 or result.get('missing_audio_percent') != 0):
        failures.append('missing audio evidence or interrupted playback')
    return failures


def summarize_gameplay_cadence(directory, require_59=False, *, report=None):
    if report is None:
        report = read_browser_report(directory)
    results = {}
    for name, start_id, stop_id in (('season-reset', 1, 2400), ('season-offense', 1, 16200),
                                    ('playability', 9210, 9900), ('defensive-drive', 9840, 10740),
                                    ('season-transition', 9840, 10740), ('season-minute', 9840, 13440), ('season-extended', 9840, 17040),
                                    ('season-three-minute', 9840, 20640),
                                    ('season-drive', 9840, 10740), ('stock-drive', 9840, 10740), ('logos-drive', 9840, 10740),
                                    ('packaged-drive', 9840, 10740), ('packaged-fourth-down', 16260, 17160),
                                    ('iso-ui-kickoff-stock', 9230, 9350), ('iso-ui-kickoff-hd', 9230, 9350),
                                    ('iso-ui-drive-stock', 9840, 10740), ('iso-ui-drive-hd', 9840, 10740)):
        if name not in report:
            continue
        capture = report[name]
        if capture['framebuffer'] not in ([1280, 720], [854, 480]) or not capture['widescreen'] or not capture['direct']:
            raise ValueError(f'{name}: expected a 480p or 720p widescreen WebGPU replay')
        samples = {}
        previous_field, previous_timestamp = -1, -math.inf
        for field, timestamp in capture['frameTimes']:
            if field < previous_field or not math.isfinite(timestamp) or timestamp < previous_timestamp:
                raise ValueError(f'{name}: invalid field timestamp sequence')
            samples.setdefault(field, timestamp)
            previous_field, previous_timestamp = field, timestamp
        fields = list(samples)
        if not fields or fields[0] != start_id or fields[-1] != stop_id or fields != sorted(fields):
            raise ValueError(f'{name}: incomplete or out-of-order field capture')
        windows = []
        for first in fields:
            index = bisect_left(fields, first + 60)
            if index == len(fields):
                break
            final = fields[index]
            rate = 1000 * (final - first) / (samples[final] - samples[first])
            windows.append((rate, first, final))
        slowest_rate, slowest_start, slowest_end = min(windows)
        audio = capture['audio']
        sample_rate = audio.get('sampleRate', 48000)
        if sample_rate is None and audio.get('state') != 'running':
            sample_rate = 48000
        if sample_rate not in (48000, 48048):
            raise ValueError(f'{name}: unexpected output sample rate {sample_rate}')
        frames_per_ms = sample_rate / 1000
        callbacks = capture['frameTimes']
        callback_span = callbacks[-1][1] - callbacks[0][1]
        results[name] = {
            'framebuffer': capture['framebuffer'],
            'start_field': start_id,
            'end_field': stop_id,
            'duration_ms': round(callback_span, 2),
            'mean_fields_per_second': round(1000 * (stop_id - start_id) / (samples[stop_id] - samples[start_id]), 2),
            'slowest_60_field_window': round(slowest_rate, 2),
            'slowest_window_fields': [slowest_start, slowest_end],
            'presentation_callbacks_per_second': round(1000 * (len(callbacks) - 1) / callback_span, 2),
            'audio_state': audio['state'],
            'output_sample_rate': sample_rate,
            'audio_buffer_setting': audio.get('mode', 'unrecorded'),
            'final_audio_target_ms': audio.get('bufferMs'),
            'artwork_groups': capture.get('packagedUi', {}).get('groups'),
            'artwork_texture_keys': capture.get('packagedUi', {}).get('textureKeys'),
            'reported_underruns': audio['last']['underruns'] - audio['first']['underruns'],
            'reported_missing_pcm_ms': round((audio['last']['missingPcmFrames'] - audio['first']['missingPcmFrames']) / frames_per_ms, 2),
        }
        if 'renderedFrames' in audio['first'] and 'renderedFrames' in audio['last']:
            output_frames = audio['last']['renderedFrames'] - audio['first']['renderedFrames']
            missing_frames = audio['last']['missingPcmFrames'] - audio['first']['missingPcmFrames']
            if not 0 <= missing_frames <= output_frames:
                raise ValueError(f'{name}: invalid AudioWorklet frame counters')
            if output_frames:
                results[name]['audio_rendered_ms'] = round(output_frames / frames_per_ms, 2)
                if 'nonSilentFrames' in audio['last'] and 'nonSilentFrames' in audio['first']:
                    audible = audio['last']['nonSilentFrames'] - audio['first']['nonSilentFrames']
                    if not 0 <= audible <= output_frames:
                        raise ValueError(f'{name}: invalid non-silent frame count')
                    results[name]['non_silent_frames'] = audible
                results[name]['missing_audio_percent'] = round(100 * missing_frames / output_frames, 2)
            if 'refillWaitFrames' in audio['last'] and 'refillWaitFrames' in audio['first']:
                waiting = audio['last']['refillWaitFrames'] - audio['first']['refillWaitFrames']
                short = audio['last']['shortRecoveries'] - audio['first']['shortRecoveries']
                if not 0 <= waiting <= missing_frames or short < 0:
                    raise ValueError(f'{name}: invalid audio refill counters')
                results[name].update(refill_wait_ms=round(waiting / frames_per_ms, 2),
                                     empty_ring_ms=round((missing_frames - waiting) / frames_per_ms, 2),
                                     short_recoveries=short)
        if 'timeline' in audio:
            timeline = audio['timeline']
            endpoints = [[audio[key]['renderedFrames'], audio[key]['missingPcmFrames']] for key in ('first', 'last')]
            if not timeline or [timeline[0][1:], timeline[-1][1:]] != endpoints:
                raise ValueError(f'{name}: AudioWorklet interval endpoints disagree with totals')
            gaps = []
            for (first, rendered, missing), (final, next_rendered, next_missing) in zip(timeline, timeline[1:]):
                total, absent = next_rendered - rendered, next_missing - missing
                if not (start_id <= first < final <= stop_id and total > 0 and 0 <= absent <= total):
                    raise ValueError(f'{name}: invalid AudioWorklet reporting interval')
                gaps.append((100 * absent / total, first, final))
            if gaps:
                worst, first, final = max(gaps)
                results[name]['audio_reporting_intervals'] = len(gaps)
                results[name]['intervals_with_missing_pcm'] = sum(percent > 0 for percent, _, _ in gaps)
                results[name]['worst_interval_missing_audio_percent'] = round(worst, 2)
                results[name]['worst_audio_observation_fields'] = [first, final]
        if 'computeDispatches' in capture:
            counts = capture['computeDispatches']
            if not isinstance(counts, dict) or not counts or 'unknown' in counts:
                raise ValueError(f'{name}: incomplete WebGPU compute pipeline attribution')
            for pipeline, values in counts.items():
                if (not isinstance(values, dict) or
                        any(type(values.get(k)) is not int for k in ('dispatches', 'workgroups')) or
                        values['dispatches'] <= 0 or values['workgroups'] < 0):
                    raise ValueError(f'{name}: invalid compute counters for {pipeline}')
            results[name]['webgpu_compute'] = counts
        if 'queueCalls' in capture:
            rows = capture['queueCalls']
            if (any(not isinstance(row, list) or len(row) != 6 for row in rows)
                    or [row[0] for row in rows] != fields):
                raise ValueError(f'{name}: WebGPU counters are missing field boundaries')
            for i, row in enumerate(rows):
                if any(not math.isfinite(v) or v < 0 for v in row[1:]) or (
                        i and any(before > after for before, after in zip(rows[i-1][1:], row[1:]))):
                    raise ValueError(f'{name}: WebGPU counters are invalid')
            totals = {row[0]: row[1:] for row in rows}
            metrics = {}
            for label, first, last in [('full_replay', start_id, stop_id),
                                       ('slowest_window', slowest_start, slowest_end)]:
                writes, size, write_ms, submits, submit_ms = [
                    b - a for a, b in zip(totals[first], totals[last])]
                metrics[label] = dict(fields=last-first, writes=writes, bytes_written=size, submits=submits,
                                      write_cpu_ms=round(write_ms, 2), submit_cpu_ms=round(submit_ms, 2),
                                      wall_percent=round(100 * (write_ms + submit_ms) /
                                                         (samples[last] - samples[first]), 2))
            results[name]['webgpu_queue'] = metrics
        if 'discReads' in capture:
            results[name]['browser_disc_reads'] = {
                'full_replay': disc_read_window(capture['discReads'], samples[start_id], samples[stop_id]),
                'slowest_window': disc_read_window(capture['discReads'], samples[slowest_start], samples[slowest_end]),
            }
            if 'isoSlices' in capture:
                for window, first, last in [('full_replay', start_id, stop_id),
                                            ('slowest_window', slowest_start, slowest_end)]:
                    sizes = [size for timestamp, size in capture['isoSlices']
                             if samples[first] <= timestamp < samples[last]]
                    results[name]['browser_disc_reads'][window].update(
                        file_slices=len(sizes), file_slice_bytes=sum(sizes))
            if 'discWaits' in capture:
                results[name]['worker_disc_waits'] = {
                    window: disc_wait_window(capture['discWaits'], capture['discReads'], samples[first], samples[last])
                    for window, first, last in [('full_replay', start_id, stop_id),
                                                ('slowest_window', slowest_start, slowest_end)]
                }
        if 'presentGpuMs' in capture:
            spans = sorted(capture['presentGpuMs'])
            if any(not math.isfinite(span) or span < 0 for span in spans):
                raise ValueError(f'{name}: invalid GPU presentation timestamp')
            results[name]['canvas_pass_samples'] = len(spans)
            if spans:
                results[name]['canvas_pass_median_ms'] = round(median(spans), 3)
                results[name]['canvas_pass_p95_ms'] = round(spans[math.ceil(len(spans) * 0.95) - 1], 3)
        if 'refreshTimes' in capture:
            results[name].update(presentation_coverage(samples, capture['refreshTimes']))
            if 'animationTimes' in capture:
                results[name]['browser_timing'] = animation_timing(
                    samples, capture['refreshTimes'], capture['animationTimes'])
                complete = capture.get('allRefreshCallbacks') is True
                timing = results[name]['browser_timing']
                timing['all_callbacks'] = complete
                if complete:
                    seen = [field for field, _ in capture['refreshTimes'] if field in samples]
                    timing['repeated_callbacks'] = len(seen) - len(set(seen))
                if 'heldFields' in capture:
                    results[name]['held_fields'] = held_field_details(capture['refreshTimes'], capture['heldFields'])
                if 'fieldCosts' in capture:
                    results[name]['refresh_gaps'] = refresh_gaps(
                        samples, capture['refreshTimes'], capture['animationTimes'], capture['fieldCosts'], complete)
                    results[name]['submission_details'] = submission_details(
                        samples, capture['refreshTimes'], capture['fieldCosts']['rows'])
            # A new field observable at a browser refresh is a proxy for presentation.
            # Count only observations within the same wall-clock interval as the submissions.
            results[name].update(observed_cadence(samples, capture['refreshTimes'], callbacks[0][1], callbacks[-1][1]))
            if name == 'season-offense':
                # Avoid averaging fast menu screens into the in-game result.
                first = 7200
                if first not in samples:
                    raise ValueError('Missing field 7200 at the start of the gameplay interval')
                portion = {f: t for f, t in samples.items() if first <= f <= stop_id}
                results[name]['gameplay'] = dict(
                    start_field=first, end_field=stop_id,
                    **presentation_coverage(portion, capture['refreshTimes']),
                    **observed_cadence(portion, capture['refreshTimes'], samples[first], samples[stop_id]))
    if not results:
        raise ValueError('the capture must contain a gameplay replay')
    (directory / 'gameplay-cadence.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))
    if require_59:
        failures = [f'{name}: {reason}' for name, result in results.items()
                    for reason in playback_failures(result)]
        if failures:
            raise SystemExit('\n'.join(failures))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument('--interlace', action='store_true', help='Check matched blend, current and adaptive captures')
    checks.add_argument('--scoreboard', action='store_true', help='Check the field-9808 scoreboard and play-call pilot')
    checks.add_argument('--play-call', action='store_true', help='Include the V3 play-call prompts and controller icons')
    checks.add_argument('--return-timing', action='store_true', help='Summarize the matched 720p kickoff return timing trials')
    checks.add_argument('--logo-drive', action='store_true', help='Compare stock and logos-only replay endpoints and measure playback gaps')
    checks.add_argument('--season-baseline', type=Path, help='Compare 720p season pixels, EE cycles and generated stereo PCM with a prior capture')
    checks.add_argument('--reset-audio', action='store_true', help='Verify cold NTSC cycles and complete PCM against the SPU2 audits')
    checks.add_argument('--gameplay-cadence', action='store_true', help='Measure rolling gameplay field rate and reported audio gaps')
    checks.add_argument('--iso-ui', action='store_true', help='Verify ISO-derived text and icons against stock 720p captures')
    checks.add_argument('--receivers', action='store_true', help='Check five Xbox targets against original receiver symbols')
    parser.add_argument('--verify-calls', action='store_true', help='Also compare captions and completed voice lines with --season-baseline')
    parser.add_argument('--require-59', action='store_true',
                        help='Fail gameplay cadence checks below 59 distinct updates in any rolling second at 720p with custom art and continuous sound')
    args = parser.parse_args()
    if args.require_59 and not args.gameplay_cadence:
        parser.error('--require-59 requires --gameplay-cadence')
    if args.verify_calls and not args.season_baseline:
        parser.error('--verify-calls requires --season-baseline')
    if args.scoreboard or args.play_call:
        compare_scoreboard(args.directory, args.play_call)
    elif args.receivers:
        compare_receivers(args.directory)
    elif args.interlace:
        compare_interlace(args.directory)
    elif args.return_timing:
        summarize_return_timing(args.directory)
    elif args.logo_drive:
        compare_logo_drive(args.directory)
    elif args.season_baseline:
        compare_season_replay(args.directory, args.season_baseline, args.verify_calls)
    elif args.reset_audio:
        check_reset_audio(args.directory)
    elif args.gameplay_cadence:
        summarize_gameplay_cadence(args.directory, args.require_59)
    elif args.iso_ui:
        compare_iso_ui(args.directory)
    else:
        compare(args.directory)
