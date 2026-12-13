"""Check intermediate replay comparisons with synthetic 720p captures."""
import base64
import gzip
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_ncaa_display_probe import animation_timing, announcer_transcript, check_reset_audio, compare_season_replay, observed_cadence, presentation_coverage
from check_ncaa_display_probe import playback_failures, refresh_gaps, submission_details, held_field_details

from probe_ncaa_season import check_opening_match, unpack_captures


class CaptureTest(unittest.TestCase):
    trial = 'season-reset'
    image = b'CAPTURE season-reset.png ' + base64.b64encode(b'pixels') + b'\n'

    def packet(self, trial):
        return b'CAPTURE browser-report.json.gz ' + base64.b64encode(
            gzip.compress(json.dumps({trial: {}}).encode())) + b'\n'

    def test_summary_and_retained_captures_agree(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            raw = self.image + self.packet(self.trial)
            report = unpack_captures(raw, self.trial, output, True)
            self.assertEqual(list(output.iterdir()), [])
            self.assertEqual(report, unpack_captures(raw, self.trial, output, False))
            self.assertEqual((output / 'season-reset.png').read_bytes(), b'pixels')
            self.assertEqual(json.loads(gzip.decompress((output / 'browser-report.json.gz').read_bytes())), report)

    def test_reject_duplicate_incomplete_and_unrelated_captures(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            for raw in (self.image, self.packet(self.trial), self.image * 2,
                        self.image + self.packet('season-drive'), b'CAPTURE ../out AAAA'):
                for summary in (True, False):
                    with self.assertRaises((ValueError, RuntimeError)):
                        unpack_captures(raw, self.trial, output, summary)
                    self.assertEqual(list(output.iterdir()), [])


class OpeningMatchTest(unittest.TestCase):
    def setUp(self):
        from ncaa_dynasty import dynasty_plan

        players = dynasty_plan()['players']
        self.capture = {
            'seasonAudio': {'rosterEnabled': True, 'openingPlayers': 8156},
            'openingMatch': [
                dict(id=team, name=name, rows=[[pos, number, first + ' ' + last]
                                               for pos, number, first, last in reversed(players[team])])
                for team, name in ((96, 'Tulane'), (45, 'LSU'))
            ]
        }

    def test_match_identity_ignores_table_order_but_checks_each_slot(self):
        self.assertIn('136', check_opening_match(self.capture))
        rows = self.capture['openingMatch'][0]['rows']
        for field, value in enumerate((-1, 100, 'Wrong Player')):
            with self.subTest(field=field):
                original = rows[0][field]
                rows[0][field] = value
                with self.assertRaisesRegex(ValueError, 'Tulane'):
                    check_opening_match(self.capture)
                rows[0][field] = original
        rows[0] = rows[1]
        with self.assertRaisesRegex(ValueError, 'Tulane'):
            check_opening_match(self.capture)

    def test_requires_both_teams_and_complete_roster(self):
        self.capture['seasonAudio']['openingPlayers'] -= 1
        with self.assertRaisesRegex(ValueError, 'complete opening'):
            check_opening_match(self.capture)
        self.capture['seasonAudio']['openingPlayers'] += 1
        self.capture['openingMatch'].reverse()
        with self.assertRaisesRegex(ValueError, 'Tulane at LSU'):
            check_opening_match(self.capture)


class CadenceTest(unittest.TestCase):
    def test_require_59_uses_rolling_minimum_and_complete_evidence(self):
        good = dict(framebuffer=[1280, 720], artwork_groups=7, start_field=9840, end_field=17040,
                    artwork_texture_keys=4437, duration_ms=120054, audio_rendered_ms=120000, non_silent_frames=5754239,
                    distinct_submissions=7201, unobserved_submissions=0, fewest_updates_in_one_second=59,
                    refresh_observed_fields_per_second=59.97, seconds_at_least_59=120, complete_seconds=120,
                    audio_state='running', reported_underruns=0, reported_missing_pcm_ms=0, missing_audio_percent=0)
        self.assertEqual(playback_failures(good), [])
        for key, value in dict(framebuffer=[854, 480], artwork_groups=3, distinct_submissions=7200,
                               artwork_texture_keys=0, audio_rendered_ms=118000, non_silent_frames=0,
                               unobserved_submissions=1, fewest_updates_in_one_second=58,
                               audio_state='suspended', reported_underruns=1, reported_missing_pcm_ms=.02).items():
            with self.subTest(key=key):
                self.assertTrue(playback_failures({**good, key:value}))
                self.assertTrue(playback_failures({k:v for k,v in good.items() if k != key}))
        del good['missing_audio_percent']
        self.assertTrue(playback_failures(good))

    def test_repeats_track_the_display_acknowledgement_and_producer(self):
        refresh = [(1, 2), (1, 18), (1, 35), (2, 52)]
        rows = [dict(field=1, arrival=18, emulated=2, acknowledgementPending=True, queuedAudioMs=120.125),
                dict(field=1, arrival=35, emulated=3, acknowledgementPending=False, queuedAudioMs=104)]
        result = held_field_details(refresh, rows)
        self.assertEqual([r['producer_lead'] for r in result], [1, 2])
        self.assertEqual([r['acknowledgement_pending'] for r in result], [True, False])
        self.assertEqual(held_field_details([(1, 2), (2, 18)], []), [])
        for bad in (rows[:1], rows[::-1], [rows[0], dict(rows[1], acknowledgementPending=1)],
                    [dict(rows[0], queuedAudioMs=float('nan')), rows[1]]):
            with self.assertRaises(ValueError):
                held_field_details(refresh, bad)

    def test_refresh_gaps_align_costs_across_skipped_and_repeated_fields(self):
        samples = {10: 0, 11: 10, 12: 18, 13: 42}
        refresh = [(10, 2), (10, 17), (12, 35), (13, 51)]
        animation = [(10, 0), (10, 16), (12, 17), (13, 50)]
        costs = dict(columns=['field', 'emulated', 'gpuMs', 'emuIdleMs', 'renderIdleMs', 'queuedAudioMs'],
                     rows=[[10, 12, 4, 2, 0, 170], [11, 12, 5, 3, 1, 155],
                           [12, 12, 8, 7, 6, 150], [13, 13, 10, 7, 9, 140]])
        first, second = refresh_gaps(samples, refresh, animation, costs)
        held, skipped = refresh_gaps(samples, refresh, animation, costs, all_callbacks=True)
        self.assertEqual(held['repeated_callbacks'], 1)
        self.assertEqual(held['longest_tick_ms'], 16)
        self.assertEqual(held['submission_after_last_repeat_ms'], 1)
        self.assertEqual(skipped['repeated_callbacks'], 0)
        self.assertEqual(skipped['longest_tick_ms'], 33)
        self.assertIsNone(skipped['submission_after_last_repeat_ms'])
        distinct = [refresh[0], *refresh[2:]]
        self.assertEqual(observed_cadence(samples, refresh, 0, 51), observed_cadence(samples, distinct, 0, 51))
        details = submission_details(samples, refresh, costs['rows'])
        self.assertEqual(details, dict(lowest_queue_ms=140, lowest_queue_field=13,
                                      unobserved_fields=[dict(field=11, producer_lead=1,
                                                              queued_audio_ms=155, next_submission_ms=8)]))
        tail = submission_details(samples, refresh[:-1], costs['rows'])['unobserved_fields'][-1]
        self.assertEqual(tail['field'], 13)
        self.assertIsNone(tail['next_submission_ms'])
        self.assertEqual(first, dict(fields=[10, 12], wall_ms=33, animation_ms=17,
                                     submission_ms=18, producer_lead=[2, 0], queued_audio_ms=[170, 150],
                                     gpu_ms=4, emulation_idle_ms=5, render_idle_ms=6))
        self.assertEqual(second['animation_ms'], 33)
        self.assertEqual(second['wall_ms'], 16)
        for rows in (costs['rows'][:-1], costs['rows'][::-1], costs['rows'][:3] + [[13]*5+[float('nan')]]):
            with self.assertRaises(ValueError):
                refresh_gaps(samples, refresh, animation, dict(costs, rows=rows))

    def test_browser_timing_keeps_callback_delay_separate(self):
        arrivals = [(1, 2), (2, 36), (3, 52)]
        clock = [(1, 0), (2, 17), (3, 50)]
        result = animation_timing(range(1, 4), arrivals, clock)
        self.assertEqual(result['animation_intervals_over_25ms'], 1)
        self.assertEqual(result['longest_callback_gap'],
                         dict(fields=[1, 2], wall_ms=34, animation_ms=17, delay_change_ms=17))
        for bad in (clock[:-1], clock[::-1], [(1, 0), (2, 17), (3, 10)], [(1, 0), (2, float('nan')), (3, 50)]):
            with self.assertRaises(ValueError):
                animation_timing(range(1, 4), arrivals, bad)

    def test_refresh_tail_and_sustained_rate(self):
        # 59 distinct fields in (0,1000], 58 in (1000,2000], then a partial bin.
        refresh = [(i, i * 17 - 3) for i in range(1, 60)]
        refresh += [(59, 1010)] + [(60 + i, 1050 + i * 16) for i in range(58)]
        refresh += [(118, 2020), (119, 2101)]
        result = observed_cadence(range(1, 120), refresh, 0, 2100)
        self.assertEqual(result['complete_seconds'], 2)
        self.assertEqual(result['seconds_at_least_59'], 1)
        self.assertEqual(result['refresh_intervals_over_25ms'], 2)
        self.assertEqual(result['refresh_interval_p99_ms'], 50)
        self.assertEqual(result['longest_refresh_interval_ms'], 58)
        self.assertEqual(result['longest_refresh_interval_fields'], [117, 118])
        empty = observed_cadence([], [], 0, 1000)
        self.assertEqual(empty['seconds_at_least_59'], 0)
        self.assertNotIn('refresh_interval_p99_ms', empty)

    def test_observations_include_last_refresh_but_exclude_other_fields(self):
        refresh = [(1, 10), (2, 20), (2, 25), (4, 45)]
        samples = {2: 19, 3: 30, 4: 40}
        self.assertEqual(presentation_coverage(samples, refresh),
                         dict(distinct_submissions=3, distinct_observations=2, unobserved_submissions=1))
        self.assertEqual(observed_cadence(samples, refresh, 19, 40)['refresh_observed_fields_per_second'], 47.62)
        timing = observed_cadence(samples, refresh, 19, 45)['longest_refresh_timing']
        self.assertEqual(timing, dict(submission_interval_ms=21, first_observation_delay_ms=1,
                                     last_observation_delay_ms=5, intervening_submissions=1))

    def test_rolling_second_and_duplicates(self):
        refresh = [(1, 10), (1, 20), (2, 100), (3, 1101), (4, 1200), (5, 1300)]
        result = observed_cadence(range(1, 6), refresh, 0, 1250)
        self.assertEqual(result['refresh_observed_fields_per_second'], 3.2)
        self.assertEqual(result['fewest_updates_in_one_second'], 0)
        self.assertEqual(result['worst_second_start_ms'], 100)

    def test_rolling_duration_counts_cross_boundary_dips(self):
        # Both whole seconds pass. The first update of the second second
        # arrives 12 ms later than its counterpart in the first.
        times = [10 + i * 16 for i in range(59)]
        times += [1022] + [1010 + i * 16 for i in range(1, 59)]
        result = observed_cadence(range(118), list(enumerate(times)), 0, 2000)
        self.assertEqual(result['seconds_at_least_59'], 2)
        self.assertEqual(result['fewest_updates_in_one_second'], 58)
        self.assertEqual(result['rolling_window_span_ms'], 1000)
        self.assertEqual(result['rolling_below_59_ms'], 12)
        self.assertEqual(result['longest_rolling_dip_ms'], 12)
        self.assertEqual(observed_cadence([], [], 0, 1000)['rolling_below_59_ms'], 0)
        self.assertEqual(observed_cadence([], [], 0, 3000)['longest_rolling_dip_ms'], 2000)

    def test_boundary_and_short_replay(self):
        refresh = [(1, 0), (2, 500), (3, 1000), (4, 1500)]
        result = observed_cadence(range(1, 5), refresh, 0, 1500)
        self.assertEqual(result['fewest_updates_in_one_second'], 2)
        self.assertNotIn('fewest_updates_in_one_second', observed_cadence([], [], 0, 999))
        with self.assertRaises(ValueError):
            observed_cadence(range(1, 5), refresh[::-1], 0, 1500)


class AnnouncerTest(unittest.TestCase):
    def test_voice_must_finish_and_match(self):
        speech = [['start', 5, 'Local', 'First down.', None], ['end', 12, 'Local', 'First down.', None]]
        audio = dict(announcer='voice', calls=[[4, 'Passing', 'First down.']], speech=speech)
        self.assertEqual(announcer_transcript(dict(seasonAudio=audio))[2], ['First down.'])
        for bad in ([], speech[:1], speech[::-1], [speech[0], ['error', 6, 'Local', 'First down.', 'canceled']],
                    [speech[0], ['end', 13, 'Local', 'Other.', None]]):
            with self.assertRaises(ValueError):
                announcer_transcript(dict(seasonAudio=dict(audio, speech=bad)))
        audio.update(announcer='captions', speech=None)
        self.assertEqual(announcer_transcript(dict(seasonAudio=audio))[2], [])


class ReplayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.before, self.after = Path(temp.name) / 'before', Path(temp.name) / 'after'
        self.fields = {str(f): f'{f:064x}' for f in (9880, 9935, 9941, 10000, 10136, 10400, 10650, 10740)}
        for directory in (self.before, self.after):
            directory.mkdir()
            Image.new('RGB', (1280, 720)).save(directory / 'season-drive.png')
            self.report(directory, self.fields)

    def report(self, directory, fields, name="season-drive", end=10740):
        capture = dict(framebuffer=[1280, 720], widescreen=True, direct=True, frame=end,
                       submittedField=end, packagedUi=dict(groups=7), iso='test.iso',
                       interlace='default', smoothEdges=False,
                       logs=[f'[ee] stopped after {end} frames, 123 cycles: frame limit reached'],
                       spu2Pcm=dict(stereoFrames=100, wavSha256='a' * 64))
        if fields is not None:
            capture['fieldRgbaSha256'] = fields
        (directory / 'browser-report.json').write_text(json.dumps({name: capture}))

    def test_cold_boot_checks_the_drive_and_quarter_transition(self):
        name = 'season-offense'
        fields = {str(f): f'{f:064x}' for f in (4500, 7200, 7505, 7995, 8564, 9267, 9491,
                                                10379, 12092, 13440, 15000, 16200)}
        for directory in (self.before, self.after):
            (directory / 'season-drive.png').rename(directory / (name + '.png'))
            self.report(directory, fields, name, 16200)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            compare_season_replay(self.after, self.before)
        self.assertEqual(json.loads(out.getvalue())[name]['matching_canvas_fields'], list(map(int, fields)))
        self.report(self.after, {**fields, '12092': 'f' * 64}, name, 16200)
        with self.assertRaisesRegex(ValueError, 'field 12092'):
            compare_season_replay(self.after, self.before)

    def test_transition_checks_scene_change_without_play_selection(self):
        name = 'season-transition'
        fields = {str(f): f'{f:064x}' for f in (9880, 10380, 10440, 10460, 10474, 10480,
                                                10482, 10486, 10492, 10512, 10560, 10740)}
        for directory in (self.before, self.after):
            (directory / 'season-drive.png').rename(directory / (name + '.png'))
            self.report(directory, fields, name, 10740)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            compare_season_replay(self.after, self.before)
        self.assertEqual(json.loads(out.getvalue())[name]['matching_canvas_fields'], list(map(int, fields)))
        self.report(self.after, {**fields, '10480': 'c' * 64}, name, 10740)
        with self.assertRaisesRegex(ValueError, 'pixels changed at field 10480'):
            compare_season_replay(self.after, self.before)

    def test_extended_replay_checks_the_second_minute(self):
        self.check_long_replay('season-extended', 17040)

    def test_three_minute_replay_checks_last_ten_seconds(self):
        self.check_long_replay('season-three-minute', 20640)

    def check_long_replay(self, name, end):
        fields = dict(self.fields)
        for f in (11480, 12500, 12860, 13160, 13220, 13340, 13440,
                  *range(14040, end+1, 600)):
            fields[str(f)] = f'{f:064x}'
        for directory in (self.before, self.after):
            (directory / 'season-drive.png').rename(directory / (name + '.png'))
            self.report(directory, fields, name, end)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            compare_season_replay(self.after, self.before)
        self.assertEqual(json.loads(out.getvalue())[name]['matching_canvas_fields'], list(map(int, fields)))
        self.report(self.after, {**fields, str(end-600): 'b' * 64}, name, end)
        with self.assertRaisesRegex(ValueError, f'pixels changed at field {end-600}'):
            compare_season_replay(self.after, self.before)
        self.report(self.after, fields, name, end-3600)
        with self.assertRaisesRegex(ValueError, f'field {end}'):
            compare_season_replay(self.after, self.before)

    def test_changed_field_with_identical_endpoint(self):
        self.report(self.after, {**self.fields, '9935': 'b' * 64})
        with self.assertRaisesRegex(ValueError, 'pixels changed at field 9935'):
            compare_season_replay(self.after, self.before)

    def test_artwork_identity_precedes_pixel_comparison(self):
        def identify(directory, digest):
            path = directory / 'browser-report.json'
            data = json.loads(path.read_text())
            data['season-drive']['packagedUi']['artSha256'] = digest
            path.write_text(json.dumps(data))

        identify(self.before, 'a' * 64)
        identify(self.after, 'b' * 64)
        with self.assertRaisesRegex(ValueError, 'mounted artwork changed'):
            compare_season_replay(self.after, self.before)
        identify(self.after, 'a' * 64)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            compare_season_replay(self.after, self.before)
        self.assertEqual(json.loads(out.getvalue())['season-drive']['verified_artwork_sha256'], 'a' * 64)

    def test_incomplete_or_frozen(self):
        for fields in (None, {}, dict.fromkeys(self.fields, 'a' * 64), {**self.fields, '9941': 'bad'}):
            self.report(self.after, fields)
            with self.assertRaisesRegex(ValueError, 'canvas samples'):
                compare_season_replay(self.after, self.before)

    def test_matched_and_legacy(self):
        for fields in (self.fields, None):
            for directory in (self.before, self.after):
                self.report(directory, fields)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                compare_season_replay(self.after, self.before)
            result = json.loads(out.getvalue())['season-drive']
            self.assertEqual(result.get('matching_canvas_fields', []), list(map(int, fields or {})))

    def test_cold_reference_rejects_clock_drift_and_partial_audio(self):
        capture = dict(framebuffer=[1280, 720], widescreen=True, direct=True, frame=2400,
                       submittedField=2400, packagedUi=dict(groups=7),
                       reset=dict(presses=['1260:start'], cardSha256=
                                  '9bb456c94db092b62141c46cdc712899bf6ed0a6155016a815c22d9548932aa3'),
                       logs=['[ee] stopped after 2400 frames, 11808276482 cycles: frame limit reached'],
                       spu2Pcm=dict(stereoFrames=1921919, pcmSha256=
                                    '80e5cfd3de0183a8b2772d1b03f164ba07e00aa5a04a66a93080072b6889afce'))

        native = json.loads((Path(__file__).parent / 'fixtures/ncaa-reset-clock.json').read_text())
        capture['logs'].extend(native['season-reset']['commands'])

        def verify(**changes):
            report = {'season-reset': {**capture, **changes}}
            (self.after / 'browser-report.json').write_text(json.dumps(report))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check_reset_audio(self.after), check_reset_audio(self.after, report=report))

        verify()
        # Timing and sound are separate verdicts. Keep the sound result
        # even when the same replay ends a single CPU cycle early.
        diagnostics = {}
        logs = [capture['logs'][0].replace('11808276482', '11808276481'), *capture['logs'][1:]]
        with self.assertRaisesRegex(ValueError, 'EE cycles'):
            check_reset_audio(self.after, report={'season-reset': {**capture, 'logs': logs}},
                              diagnostics=diagnostics)
        self.assertTrue(diagnostics['season-reset']['audio_matches'])
        self.assertTrue(diagnostics['season-reset']['command_counts_match'])
        self.assertEqual(diagnostics['season-reset']['observed_cycles'], ['11808276481'])
        with self.assertRaisesRegex(ValueError, 'counters changed'):
            verify(logs=capture['logs'][:-1])
        with self.assertRaisesRegex(ValueError, 'EE cycles'):
            verify(logs=['[ee] stopped after 2400 frames, 11840554604 cycles: frame limit reached'])
        with self.assertRaisesRegex(ValueError, 'stereo frames'):
            verify(spu2Pcm={**capture['spu2Pcm'], 'stereoFrames': 1921888})
        with self.assertRaisesRegex(ValueError, 'stereo frames'):
            verify(spu2Pcm={**capture['spu2Pcm'], 'pcmSha256': '0' * 64})
        with self.assertRaisesRegex(ValueError, 'reset'):
            verify(logs=['[state] loaded frame 100', *capture['logs']])


if __name__ == '__main__':
    unittest.main()
