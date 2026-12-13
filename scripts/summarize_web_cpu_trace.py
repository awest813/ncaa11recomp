#!/usr/bin/env python3
"""Summarize Chromium V8 self samples between two submitted NCAA fields."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path


def summarize(events, first, last, focus=None):
    marks, threads = {}, {}
    profiles = defaultdict(list)
    for event in events:
        name = event['name']
        if name == 'thread_name':
            threads[event['pid'], event['tid']] = event['args']['name']
        elif name in ('Profile', 'ProfileChunk'):
            # Chromium emits chunks on sampler threads. Use the profile ID
            # within its process and take the sampled thread from Profile.
            profiles[event['pid'], event['id']].append(event)
        elif name.startswith('ncaa-field-'):
            marks[int(name.removeprefix('ncaa-field-'))] = event['ts']
    if first not in marks or last not in marks or marks[first] >= marks[last]:
        raise ValueError('Requested submitted-field markers are missing or out of order')

    results = []
    for (pid, profile_id), chunks in profiles.items():
        header = next((event for event in chunks if event['name'] == 'Profile'), None)
        if header is None:
            continue
        timestamp = header['args']['data']['startTime']
        nodes, parents, samples = {}, {}, []
        for event in sorted(chunks, key=lambda e: e['ts']):
            if event['name'] != 'ProfileChunk':
                continue
            data = event['args']['data']
            profile = data.get('cpuProfile', {})
            for node in profile.get('nodes', []):
                nodes[node['id']] = node['callFrame']['functionName'] or '(anonymous)'
                parents[node['id']] = node.get('parent')
            indices, deltas = profile.get('samples', []), data.get('timeDeltas', [])
            if len(indices) != len(deltas):
                raise ValueError(f'Incomplete sample timestamps in profile {profile_id}')
            for index, delta in zip(indices, deltas):
                timestamp += delta
                samples.append((timestamp, index))
        # Samples can arrive slightly out of order. Clip intervals to the
        # requested window so startup and trace teardown do not enter totals.
        samples.sort(key=lambda sample: sample[0])
        counts = Counter()
        caller_counts = Counter()
        paths = {}
        for (start, node), (end, _) in zip(samples, samples[1:]):
            elapsed = min(end, marks[last]) - max(start, marks[first])
            if elapsed > 0:
                counts[nodes.get(node, '(unknown)')] += elapsed
                if focus:
                    if node not in paths:
                        ancestor = node
                        while ancestor in nodes and focus not in nodes[ancestor]:
                            ancestor = parents[ancestor]
                        paths[node] = nodes.get(parents[ancestor], '(root)') if ancestor in nodes else None
                    if paths[node] is not None:
                        caller_counts[paths[node]] += elapsed
        total = sum(counts.values())
        if total:
            results.append(dict(thread=threads.get((pid, header['tid']), 'unnamed'), pid=pid, tid=header['tid'],
                                sampled_seconds=round(total / 1e6, 3),
                                self_percent={name: round(100 * value / total, 2)
                                              for name, value in counts.most_common(20)}))
            if focus:
                results[-1]['focus'] = focus
                results[-1]['inclusive_percent_by_caller'] = {
                    name: round(100 * value / total, 2) for name, value in caller_counts.most_common()
                }
    if not results:
        raise ValueError('No V8 samples between the requested submitted fields')
    return dict(first_field=first, last_field=last, profiles=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path, help='*-cpu.json.gz from the web gameplay probe')
    parser.add_argument('--first', type=int)
    parser.add_argument('--last', type=int)
    parser.add_argument('--slowest', action='store_true',
                        help='Use the slowest measured 60-field window in the adjacent gameplay-cadence.json')
    parser.add_argument('--focus', help='Group inclusive samples by the immediate caller of the nearest matching function')
    args = parser.parse_args()
    if args.slowest:
        if args.first is not None or args.last is not None:
            parser.error('--slowest selects both endpoints')
        cadence = json.loads(args.trace.with_name('gameplay-cadence.json').read_text())
        scenario = args.trace.name.removesuffix('-cpu.json.gz')
        if scenario not in cadence:
            parser.error('No matching cadence result for ' + scenario)
        first, last = cadence[scenario]['slowest_window_fields']
    else:
        first = 9840 if args.first is None else args.first
        last = args.last if args.last is not None else (13440 if args.trace.name == 'season-minute-cpu.json.gz' else 10740)
    with gzip.open(args.trace, 'rt') as stream:
        events = json.load(stream)['traceEvents']
    print(json.dumps(summarize(events, first, last, args.focus), indent=2))
