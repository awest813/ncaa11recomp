#!/usr/bin/env python3
import io
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
from audit_ncaa_assets import Span, merge_annotations, qkl_references, terf_records
from ea_madden import decode_method5
from extract_ncaa_menu_background import decode_indices


def terf(compressed=False, hashed=False):
    chunks = []
    if hashed:
        chunks.append(struct.pack('<4sI8s', b'HSH1', 16, b'\0' * 8))
    chunks.append(struct.pack('<4sI4I8s', b'DIR1', 32, 16, 4, 32, 4, b'\0' * 8))
    if compressed:
        chunks.append(struct.pack('<4sI4I8s', b'COMP', 32, 5, 64, 1, 128, b'\0' * 8))
    chunks.append(struct.pack('<4sI8s4s12s4s12s', b'DATA', 48, b'\0' * 8, b'MMAP', b'\0' * 12, b'DMF\0', b'\0' * 12))
    return struct.pack('<4sIIHH', b'TERF', 16, 0x05000202, 16, 2) + b''.join(chunks)


for compressed in (False, True):
    for hashed in (False, True):
        data = terf(compressed, hashed)
        span = Span(io.BytesIO(data), 0, len(data))
        records, details = terf_records(span)
        assert len(records) == 2
        assert span.read(records[0]['offset'], 4) == b'MMAP'
        assert span.read(records[1]['offset'], 4) == b'DMF\0'
        assert records[0]['decoded_bytes'] == (64 if compressed else 4)
        assert records[1]['compression'] == (1 if compressed else 0)
        assert ('HSH1' in details['chunks']) == hashed

bad = bytearray(terf())
struct.pack_into('<I', bad, 16 + 8, 47)
try:
    terf_records(Span(io.BytesIO(bad), 0, len(bad)))
    raise AssertionError('Out-of-bounds record accepted')
except ValueError:
    pass
ql = struct.pack('<4sII4sII', b'QL01', 12, 120, b'FILS', 108, 2) + b'UNIFORM.DAT'.ljust(48, b'\0') + b'UIS_TMLO.DAT'.ljust(48, b'\0')
assert qkl_references(Span(io.BytesIO(ql), 0, len(ql))) == ['UNIFORM.DAT', 'UIS_TMLO.DAT']
for offset, count in [(-1, 1), (0, -1), (len(ql), 1)]:
    try:
        Span(io.BytesIO(ql), 0, len(ql)).digest(offset, count)
        raise AssertionError('Invalid hash range accepted')
    except ValueError:
        pass
row = dict(stored_sha256='same', status='needs_decode', action='upscale_original')
previous = dict(stored_sha256='same', status='reviewed', action='modern_uniform', width='512', entity_id='team:sample', notes='Keep this annotation')
merged = merge_annotations(dict(row), previous)
assert merged['width'] == '512' and merged['status'] == 'reviewed' and merged['notes'] == previous['notes']
assert merge_annotations(dict(row), dict(previous, stored_sha256='changed')) == row
assert merge_annotations(dict(row), dict(previous, status='parse_error'))['status'] == 'needs_decode'
icon = dict(row, family_hint='memory_card_icons', action='keep_original', status='identified')
old_icon = dict(previous, action='decode_before_deciding', status='needs_decode')
assert merge_annotations(dict(icon), old_icon)['action'] == 'keep_original'
assert merge_annotations(dict(icon), old_icon)['status'] == 'identified'
assert merge_annotations(dict(icon), dict(old_icon, action='review_variant'))['action'] == 'review_variant'

print('TERF indexing, HSH1/COMP handling, bounded spans, QKL references and annotation preservation passed')

# Four canonical two-bit symbols for A, B, end-of-block and length three.
# The single distance code selects distance two, exercising overlap.
main_lengths = ''.join('0010' if symbol in (65, 66, 256, 257) else '0000'
                       for symbol in range(285))
distance_lengths = ''.join('0001' if symbol == 1 else '0000' for symbol in range(30))
bitstream = '0' + main_lengths + distance_lengths + '00' + '01' + '11' + '0' + '10'
bitstream = bitstream.ljust((len(bitstream) + 7) // 8 * 8, '0')
compressed = bytes(int(bitstream[i:i + 8], 2) for i in range(0, len(bitstream), 8))
assert decode_method5(compressed, 5) == b'ABABA'
for source, size in ((compressed[:-1], 5), (compressed, 4), (compressed, 6), (b'\x80', 1)):
    try:
        decode_method5(source, size)
        raise AssertionError('Invalid or unsupported method 5 stream accepted')
    except ValueError:
        pass

mode3 = b'\x00\x82AB\x03\x02\x00\x00'
assert decode_indices(mode3, 5) == b'ABABA'
for source, size in ((mode3[:-1], 5), (mode3, 4), (mode3 + b'\0', 5), (b'\0\1\0\0\0', 1)):
    try:
        decode_indices(source, size)
        raise AssertionError('Invalid MMAP mode 3 stream accepted')
    except ValueError:
        pass
print('Bounded method 5 and MMAP mode 3 decoding passed')
