import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from gt4_core import elf
from windows import extra_windows


class CodeWindows(unittest.TestCase):
    def test_legacy_and_exact_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'windows.txt'
            p.write_text('12340 400\n12340 400 exact # retain executable boundary\n')
            self.assertEqual(extra_windows(p), [(0x10000, 0x400), (0x12340, 0x400)])

    def test_invalid_exact_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'windows.txt'
            for row in ['12341 400 exact', '12340 401 exact', '12340 0 exact', '-4 400 exact', '12340 400 typo']:
                p.write_text(row)
                with self.subTest(row=row), self.assertRaises(ValueError):
                    extra_windows(p)

    def test_capture_excludes_mutable_neighbors(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            boot, ram, config, misses, output = [work / name for name in ['boot.elf', 'ram.bin', 'windows.txt', 'misses.txt', 'overlays']]
            boot.write_bytes(elf(0x10000, [(0x10000, b'\x08\x00\xe0\x03\0\0\0\0')]))
            base, size = 0x12340, 0x400
            image = bytearray(base + size + 16)
            image[base:base + size] = bytes(i % 251 for i in range(size))
            ram.write_bytes(image)
            config.write_text(f'{base:x} {size:x} exact\n')
            misses.write_text(f'{base - 4:x}\n{base + 16:x}\n')
            command = [sys.executable, '-I', str(ROOT / 'scripts/windows.py'), 'capture', str(boot), str(ram),
                       '--extra', str(config), str(output), str(misses)]
            subprocess.run(command, check=True, capture_output=True)
            files = list(output.glob('*.bin'))
            self.assertEqual(len(files), 1)
            self.assertEqual(files[0].read_bytes(), image[base:base + size])
            self.assertTrue(files[0].stem.startswith(f'{base:08X}_'))
            self.assertEqual(misses.read_text().split(), [f'{base - 4:x}', files[0].stem + ':10'])
            image[base - 4:base] = b'changed!'[:4]
            image[base + size:base + size + 4] = b'data'
            ram.write_bytes(image)
            subprocess.run(command, check=True, capture_output=True)
            self.assertEqual(list(output.glob('*.bin')), files)


if __name__ == '__main__':
    unittest.main()
