# SPU2 reference fixtures

These fixtures contain synthetic register/RAM data and numeric outputs, with no
game assets. `spu2-legacy.json` records provenance and uncompressed hashes.

The legacy `.state.gz` files are IOP component streams emitted by pre-FIFO commit
`af3f109`, using stream versions 8 and 10. They are not whole-machine `PS2STATE`
files. Each matching `.pcm.gz` contains the next 64 little-endian, signed 16-bit
stereo frames after restoring that stream in the producer runtime. The scenario
uses the looping source and mixer setup documented in the manifest and the
pre-FIFO `spu2_gaussian_test.cpp`, at pitch `0xE01` after 64 samples.

`spu2-fifo-reference.json` identifies the independent emulator reference source,
executed methods and numeric trace hashes used for `../spu2_fifo_golden.hpp`.
These results establish agreement with the tested reference behavior; they are
not console captures. No third-party emulator implementation is distributed in
these fixtures.

`spu2-reverb-reference.json` records the sources and numeric output hashes for
`../spu2_reverb_golden.hpp`. Its reference runs include enable/disable transitions,
zero output volume, two cores, RAM wrapping and both output PCM/RAM checksums.
