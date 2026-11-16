# Code templates

Some games load code into an area that each image links to other addresses:
Metal Gear Solid 3 keeps every stage's code in `/MGS/STAGE.DAT`, prelinked for
0x252180, and each stage places the same modules (actors, the camera, menus)
in another order. Captured the usual way, as images of a code window, every
stage is a new image: about 20 MB of WebAssembly each, for 152 stages.

With its address fields masked (j/jal targets, the immediates of lui, addi(u),
ori, daddi(u) and loads/stores) that code is the same few modules over and
over: 1.6 M distinct words in shared code for all 152 stages instead of 77 M.
Templates translate each of those once.

## Building them

`eetemplates <load address> <out dir> <image>...` takes every image of the
area. It cuts each into pieces that end after `jr ra` and its delay slot,
takes pieces equal once masked as one piece, and chains pieces that always
follow one another into a template. For every template it writes `T<n>.bin`
(the words of its first place) and `T<n>.txt`:

| line | meaning |
| --- | --- |
| `size <bytes>` | its size |
| `piece <offset> <words> <hash>` | a piece, found at run time by this hash of its masked words |
| `field <offset>` | an immediate that differs between its places: read from memory when it runs |
| `dyn <offset>` | a j/jal whose target differs: read from memory when it runs |
| `int <offset>` | a j/jal into the template itself, rewritten to the template's own base |
| `weak <offset>` | a piece start, or where a word of some image points: code if it decodes as code |
| `at <image> <address>` | an observed place it occupies |
| `search <begin> <end>` | optional lookup range independent of observed places; aligned EE RAM bounds containing every `at` range |

For MGS2 and MGS3, `scripts/mgs_templates.sh <name>` does it all: `mgs_stages`
decrypts and inflates the stage images from the disc (the cipher is described
at the top of `recomp/mgs_stages.cpp`; MGS2's stages load at 0x1EF600) and
`eetemplates` builds `games/<name>/templates`. `port.sh` passes the folder to
the recompiler when it exists.

## Translating them

`eerecomp --templates <dir>` translates each template as a relocatable module
placed at `kTemplateBase` (0x08000000): its addresses are `B + offset`, where
`B` is set by whoever enters it. Fields and dynamic jumps read the instruction
word from memory, internal jumps are direct calls, and a j/jal leaving the
template keeps its absolute target. Every code word becomes a check; one with
bit 0 of its offset set is compared under the mask, as its address field
differs between places.

## Finding them

When dispatch has no translated code at a pc inside the area, it looks for
the piece around it: back to the word after the previous `jr ra` and its delay
slot, forward past the next ones. It hashes the masked words, takes the
template pieces with that hash and the same length, and serves the first whose
checks hold over the piece. The instance (template and base) is cached by
where it starts and spot checked on later calls, like a window image. A pc no
template serves is remembered for 120 frames, so the long lookup is not
repeated each call.

`PS2_NO_TEMPLATES` turns templates off. `PS2_TEMPLATE_STATS` prints how
dispatch used them at exit; set to an absolute path, it also lists the pcs
found without an entry and those no template served.

Lookup first tries a piece beginning at the actual entry. This permits a
generated function immediately after writable metadata, including at the
catalog's lower bound. If it does not match, lookup still searches backward
for the preceding return to support entries inside a piece. Both paths use
the masked hash only to select candidates and retain every instruction check.
A piece's return delay slot must also fit inside the declared area. Installing
a new template catalog clears earlier negative lookups.

## NCAA Football 11 generated readers

The same six-function, 5,636-byte reader body appears at multiple heap
addresses in local snapshots. `games/ncaa11/reader-templates.json` records its
verified code hash, source range and observed placements. It contains no game
code. Prepare its relocatable template with:

```sh
cmake --build build/tools --target eetemplates
python3 scripts/ncaa_reader_templates.py \
  --config games/ncaa11/reader-templates.json \
  --builder build/tools/eetemplates --out games/ncaa11/templates
```

The captured source image must already exist locally. The script verifies the
entire code range's SHA-256 before running the template builder, excludes
neighboring metadata and records the observed placements in template metadata.
It refuses an incomplete or changed capture and preserves existing outputs on
validation failure. The normal port workflow also prepares these templates
when the configured capture is present, then passes them to `eerecomp`.
Captured code, template binaries and generated C++ remain ignored local build
inputs. The fixed window stays available as a fallback for builds without the
template preparation step. Runtime checks are retained on both paths.


Observed placements do not have to bound a runtime-generated reader's lifetime.
NCAA's configuration now supplies `search_area` with hexadecimal `begin`/`end`
strings. The preparer emits a `search` line into each generated template, and
`eerecomp` uses it for catalog lookup. Omission preserves the former min/max
observed-placement behavior. Explicit ranges must be word aligned, start at 8
or later, end at or before 32 MiB, and contain all observed code ranges. Invalid,
malformed, overflowed or duplicate metadata is rejected.

This widens candidate lookup only. The masked hash still selects candidates,
and every existing instruction check and return-delay-slot bound remains in
force. It enables the same compiled reader at future heap placements without
whitelisting another address or accepting a changed function. The replay body
at `0x01A93058` is byte-identical to the original 5,636-byte source; the previous
observed-only range excluded its `0x01A94610` entry. See
`tests/fixtures/ncaa-reader-search.json` for positive, mutation and old-range
controls, strict replay/photo-input runs and checkpoint continuity evidence.
