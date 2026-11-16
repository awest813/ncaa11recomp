import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from ncaa_reader_templates import prepare

parser = argparse.ArgumentParser()
parser.add_argument('--builder', type=Path, required=True)
args, remaining = parser.parse_known_args()
sys.argv = [sys.argv[0]] + remaining


class ReaderTemplates(unittest.TestCase):
    def setup_fixture(self, root):
        body = struct.pack('<3I', 0x24020001, 0x03E00008, 0)
        (root / 'capture.bin').write_bytes(b'head' + body + b'data')
        config = dict(format=1, source='capture.bin', offset=4, bytes=len(body),
                      sha256=hashlib.sha256(body).hexdigest(),
                      placements=[dict(label='first', base='10004'), dict(label='relocated', base='18008')])
        path = root / 'config.json'
        path.write_text(json.dumps(config))
        return path, config, body

    def test_build_and_repeat_preserves_only_verified_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, config, body = self.setup_fixture(root)
            out = root / 'templates'
            result = prepare(path, args.builder, out)
            self.assertEqual(result['templates'], 1)
            self.assertEqual((out / 'T00000.bin').read_bytes(), body)
            text = (out / 'T00000.txt').read_text()
            self.assertIn('at first 10004\n', text)
            self.assertIn('at relocated 18008\n', text)
            self.assertNotIn('field ', text)
            before = {p.name: p.read_bytes() for p in out.iterdir()}
            self.assertEqual(prepare(path, args.builder, out), result)
            self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)

    def test_bad_capture_or_range_keeps_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, config, body = self.setup_fixture(root)
            out = root / 'templates'
            prepare(path, args.builder, out)
            for changes in [dict(sha256='0' * 64), dict(offset=3), dict(bytes=16), dict(bytes=20),
                            dict(bytes=0), dict(bytes=(32 << 20) + 4),
                            dict(placements=[]), dict(placements=[dict(label='bad', base='10005')]),
                            dict(placements=[dict(label='bad label', base='10004')]),
                            dict(placements=[dict(label='outside', base='2000000')])]:
                with self.subTest(changes=changes):
                    path.write_text(json.dumps({**config, **changes}))
                    with self.assertRaises(ValueError):
                        prepare(path, args.builder, out)
                    self.assertEqual((out / 'T00000.bin').read_bytes(), body)

    def test_search_area_preserves_observations_and_rejects_bad_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, config, _ = self.setup_fixture(root)
            out = root / 'templates'
            config['search_area'] = dict(begin='8', end='2000000')
            path.write_text(json.dumps(config))
            result = prepare(path, args.builder, out)
            self.assertEqual(result['search_area'], dict(begin='00000008', end='02000000'))
            text = (out / 'T00000.txt').read_text()
            self.assertIn('search 8 2000000\n', text)
            self.assertIn('at first 10004\n', text)
            before = {p.name: p.read_bytes() for p in out.iterdir()}
            for bounds in [dict(begin='0', end='2000000'), dict(begin='9', end='2000000'),
                           dict(begin='8', end='2000004'), dict(begin='18008', end='10004'),
                           dict(begin='10008', end='2000000'), dict(begin='8', end='18008'),
                           dict(begin='bad!', end='2000000'), dict(begin='8'), None]:
                if bounds is None:
                    continue
                with self.subTest(bounds=bounds):
                    path.write_text(json.dumps({**config, 'search_area': bounds}))
                    with self.assertRaises(ValueError):
                        prepare(path, args.builder, out)
                    self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)

    def test_no_clobber_of_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _, _ = self.setup_fixture(root)
            out = root / 'templates'
            out.mkdir()
            (out / 'keep.txt').write_text('keep')
            with self.assertRaises(ValueError):
                prepare(path, args.builder, out)
            self.assertEqual((out / 'keep.txt').read_text(), 'keep')


if __name__ == '__main__':
    unittest.main()
