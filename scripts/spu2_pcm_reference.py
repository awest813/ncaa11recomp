#!/usr/bin/env python3
"""Capture ROM-free DAC PCM from pinned PCSX2 and compare timed native key-ons.

Requires the existing Ninja PCSX2 GSRunner reference build and native test build.
Writes private source copies and a separate PCSX2 runner; changes no DSP sources.
The default audit records discrepancies. --require-match makes them fail a gate.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT/'tests/fixtures/spu2-pcm-reference.json'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_source(source):
    fixture = json.loads(FIXTURE.read_text())
    primary = {str(path.relative_to(source)): sha(path) for path in sorted((source/'pcsx2/SPU2').glob('*')) if path.suffix in {'.cpp','.h'}}
    if primary != fixture['reference_source_files']:
        raise ValueError('Independent SPU2 sources differ from the pinned v2.8.2 archive')
    return fixture, primary

def commands(ninja, build, target):
    return subprocess.check_output([str(ninja), '-C', str(build), '-t', 'commands', target], text=True).splitlines()

def compile_copy(lines, suffix, source, output, build):
    command = shlex.split(next(line for line in lines if line.endswith(suffix)))
    command[command.index('-o') + 1] = str(output)
    command[command.index('-MF') + 1] = str(output.with_suffix('.d'))
    command[-1] = str(source)
    subprocess.run(command, cwd=build, check=True)
    return command

def link_command(line):
    command = shlex.split(line)
    assert command[:2] == [':', '&&'] and command[-2:] == ['&&', ':']
    return command[2:-2]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=ROOT/'tools/pcsx2-reference/source')
    p.add_argument('--build', type=Path, default=ROOT/'build/pcsx2-gsrunner-reference')
    p.add_argument('--native-build', type=Path, default=ROOT/'build/audit-tests')
    p.add_argument('--out', type=Path, default=ROOT/'build/spu2-pcm-reference')
    p.add_argument('--ninja', type=Path, default=ROOT/'tools/bin/ninja')
    p.add_argument('--require-match', action='store_true')
    args = p.parse_args()
    source, build, native_build, out, ninja = (getattr(args, k).resolve() for k in ['source','build','native_build','out','ninja'])
    fixture, primary = verify_source(source)
    out.mkdir(parents=True, exist_ok=False)
    lines = commands(ninja, build, 'pcsx2-gsrunner')
    original_main = source/'pcsx2-gsrunner/Main.cpp'
    original_spu = source/'pcsx2/SPU2/spu2.cpp'
    text = original_main.read_text()
    entry = 'int main(int argc, char* argv[])\n{'
    assert text.count(entry) == 1
    bridge = (ROOT/'tests/reference/spu2_pcm_capture.inc').read_text()
    at = text.index(entry)
    text = text[:at] + bridge + '\n' + text[at:]
    text = text.replace(entry, entry + '\n    if(argc==4 && std::string_view(argv[1])=="--spu2-reference") return spu2_reference_main(argv[2],static_cast<unsigned>(std::strtoul(argv[3],nullptr,10)));')
    (out/'Main.cpp').write_text(text)
    text = original_spu.read_text()
    hook = '__forceinline void spu2Output(StereoOut32 out)\n{'
    assert text.count(hook) == 1
    text = text.replace(hook, 'extern "C" void reference_spu2_sample(int,int);\n' + hook + '\n    reference_spu2_sample(clamp_mix(out.Left),clamp_mix(out.Right));\n    return;')
    (out/'spu2.cpp').write_text(text)
    built_commands = []
    for name, suffix in [('Main','/pcsx2-gsrunner/Main.cpp'), ('spu2','/pcsx2/SPU2/spu2.cpp')]:
        built_commands.append(compile_copy(lines, suffix, out/(name+'.cpp'), out/(name+'.o'), build))
    command = link_command(lines[-1])
    for old, new in [('pcsx2-gsrunner/CMakeFiles/pcsx2-gsrunner.dir/Main.cpp.o','Main.o'), ('pcsx2/CMakeFiles/PCSX2.dir/SPU2/spu2.cpp.o','spu2.o')]:
        command[command.index(old)] = str(out/new)
    # Retain the reference executable's resource/rpath layout without replacing it.
    runner = build/'pcsx2-gsrunner/pcsx2-spu2-pcm-reference'
    command[command.index('-o') + 1] = str(runner)
    subprocess.run(command, cwd=build, check=True)
    built_commands.append(command)
    native_lines = commands(ninja, native_build, 'spu2_mix_test')
    built_commands.append(compile_copy(native_lines, '/tests/spu2_mix_test.cpp', ROOT/'tests/reference/spu2_pcm_native.cpp', out/'native.o', native_build))
    command = link_command(native_lines[-1])
    command[command.index('CMakeFiles/spu2_mix_test.dir/tests/spu2_mix_test.cpp.o')] = str(out/'native.o')
    native = out/'native'
    command[command.index('-o') + 1] = str(native)
    subprocess.run(command, cwd=native_build, check=True)
    built_commands.append(command)
    expected_reference = {case['keyon_iop_cycle']: case['reference_sha256'] for case in fixture['cases_before_fix']}
    results = []
    keyons = sorted({0,1,767,768,769,24575,24576,24577,*[i*768+1 for i in range(1,34)]})
    for keyon in keyons:
        for kind, exe in [('reference', runner), ('native', native)]:
            command = [str(exe), *(['--spu2-reference'] if kind == 'reference' else []), str(out/f'keyon{keyon}-{kind}.pcm'), str(keyon)]
            with (out/f'keyon{keyon}-{kind}.log').open('w') as log:
                subprocess.run(command, stdout=log, stderr=log, check=True, timeout=30,
                    env=dict(os.environ, SPU2_REFERENCE_RAM=str(out/f'keyon{keyon}-{kind}.ram')))
        a = (out/f'keyon{keyon}-reference.pcm').read_bytes()
        b = (out/f'keyon{keyon}-native.pcm').read_bytes()
        aa, bb = list(struct.iter_unpack('<hh',a)), list(struct.iter_unpack('<hh',b))
        assert len(aa) == len(bb) == 384
        base = (out/'keyon0-reference.pcm').read_bytes()
        shift = keyon // 768
        assert a == bytes(shift*4) + base[:(384-shift)*4], 'Reference violates the fixed sample-clock anchor'
        assert hashlib.sha256(a).hexdigest() == expected_reference[keyon], 'Independent capture differs from the pinned PCM corpus'
        reference_ram = (out/f'keyon{keyon}-reference.ram').read_bytes()
        native_ram = (out/f'keyon{keyon}-native.ram').read_bytes()
        assert len(reference_ram) == len(native_ram) == 0x4000
        results.append(dict(keyon_iop_cycle=keyon, stereo_samples=384,
            reference_sha256=hashlib.sha256(a).hexdigest(), native_sha256=hashlib.sha256(b).hexdigest(),
            equal_samples=sum(x==y for x,y in zip(aa,bb)),
            first_reference_nonzero=next((i for i,x in enumerate(aa) if x!=(0,0)),None),
            first_native_nonzero=next((i for i,x in enumerate(bb) if x!=(0,0)),None),
            max_channel_error=max(abs(x-y) for av,bv in zip(aa,bb) for x,y in zip(av,bv)),
            reference_ring_ram_sha256=hashlib.sha256(reference_ram).hexdigest(),
            native_ring_ram_sha256=hashlib.sha256(native_ram).hexdigest(),
            ring_ram_words_different=sum(x!=y for x,y in zip(struct.iter_unpack('<H',reference_ram),struct.iter_unpack('<H',native_ram)))))
    report = dict(reference='PCSX2 v2.8.2 raw16bit DAC before host DC filter',
        scope='Synthetic looping ADPCM voice and timed MMIO key-on writes; fixed768IOPcycles/sample, no waveform similarity alignment. No game audio qualification.',
        reference_runner_sha256=sha(runner), native_runner_sha256=sha(native),
        unchanged_spu2_source_hashes=primary, host_source_sha256=sha(original_main),
        capture_bridge_sha256=sha(ROOT/'tests/reference/spu2_pcm_capture.inc'),
        native_probe_sha256=sha(ROOT/'tests/reference/spu2_pcm_native.cpp'),
        commands=built_commands, base_reference_pcm_base64=base64.b64encode(base).decode(),
        cases=results, all_match=all(x['equal_samples']==384 and x['ring_ram_words_different']==0 for x in results))
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(f"Independent SPU2: {sum(x['equal_samples']==384 for x in results)}/{len(results)} PCM, "
          f"{sum(x['ring_ram_words_different']==0 for x in results)}/{len(results)} ring-RAM cases match")
    if args.require_match and not report['all_match']:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
