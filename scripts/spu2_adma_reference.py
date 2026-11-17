#!/usr/bin/env python3
"""Regenerate ROM-free clocked ADMA fixtures using pinned PCSX2 public DMA APIs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import spu2_pcm_reference as ref

ROOT = Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=ROOT/'tools/pcsx2-reference/source')
    p.add_argument('--build', type=Path, default=ROOT/'build/pcsx2-gsrunner-reference')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--write-fixture', action='store_true')
    args = p.parse_args()
    source, build, out = (x.resolve() for x in (args.source, args.build, args.out))
    _, primary = ref.verify_source(source)
    out.mkdir(parents=True, exist_ok=False)
    lines = ref.commands(ROOT/'tools/bin/ninja', build, 'pcsx2-gsrunner')
    text = (source/'pcsx2-gsrunner/Main.cpp').read_text()
    entry = 'int main(int argc, char* argv[])\n{'
    assert text.count(entry) == 1
    at = text.index(entry)
    text = text[:at] + (ROOT/'tests/reference/spu2_pcm_capture.inc').read_text() + '\n' + (ROOT/'tests/reference/spu2_adma_capture.inc').read_text() + '\n' + text[at:]
    text = text.replace(entry, entry + '\n    if(argc==5 && std::string_view(argv[1])=="--spu2-adma") return spu2_adma_reference_main(argv[2],std::strtoul(argv[3],nullptr,10),std::strtoul(argv[4],nullptr,10));')
    (out/'Main.cpp').write_text(text)
    text = (source/'pcsx2/SPU2/spu2.cpp').read_text()
    hook = '__forceinline void spu2Output(StereoOut32 out)\n{'
    assert text.count(hook) == 1
    text = text.replace(hook, 'extern "C" void reference_spu2_sample(int,int);\n' + hook + '\n    reference_spu2_sample(clamp_mix(out.Left),clamp_mix(out.Right));\n    return;')
    (out/'spu2.cpp').write_text(text)
    commands = [ref.compile_copy(lines, suffix, out/(name+'.cpp'), out/(name+'.o'), build)
        for name, suffix in [('Main','/pcsx2-gsrunner/Main.cpp'), ('spu2','/pcsx2/SPU2/spu2.cpp')]]
    link = ref.link_command(lines[-1])
    for old, name in [('pcsx2-gsrunner/CMakeFiles/pcsx2-gsrunner.dir/Main.cpp.o','Main.o'), ('pcsx2/CMakeFiles/PCSX2.dir/SPU2/spu2.cpp.o','spu2.o')]:
        link[link.index(old)] = str(out/name)
    runner = build/'pcsx2-gsrunner/pcsx2-spu2-adma-reference'
    link[link.index('-o')+1] = str(runner)
    subprocess.run(link, cwd=build, check=True)
    commands.append(link)
    cases = []
    for core in [0,1]:
        for phase in [0,1,127,128,255,256,383,384,511]:
            prefix = out/f'core{core}-phase{phase}'
            pcm, ram = prefix.with_suffix('.pcm'), prefix.with_suffix('.ram')
            with prefix.with_suffix('.log').open('w') as log:
                subprocess.run([str(runner),'--spu2-adma',str(pcm),str(core),str(phase)],
                    env=dict(os.environ,SPU2_REFERENCE_RAM=str(ram)),stdout=log,stderr=log,check=True,timeout=30)
            assert pcm.stat().st_size == 4096 and ram.stat().st_size == 0x5000
            cases.append(dict(core=core,phase=phase,pcm_sha256=ref.sha(pcm),ram_sha256=ref.sha(ram)))
    report = dict(reference='PCSX2 v2.8.2, unchanged DSP/MMIO/ADMA, raw signed16 DAC before host filtering',
        scope='Two nonconstant stereo channel bursts, both cores, nine global cursor phases,1024 frames and0x2800 words of input/capture RAM. PS1 CD areas seeded with sentinels. Independent emulator proxy, not hardware.',
        reference_source_files=primary,runner_sha256=ref.sha(runner),
        bridge_sha256=ref.sha(ROOT/'tests/reference/spu2_adma_capture.inc'),
        raw_output_bridge_sha256=ref.sha(ROOT/'tests/reference/spu2_pcm_capture.inc'),cases=cases)
    (out/'build.json').write_text(json.dumps(dict(commands=commands),indent=2)+'\n')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    fixture = ROOT/'tests/fixtures/spu2-adma-reference.json'
    if args.write_fixture:
        fixture.write_text(json.dumps(report,indent=2)+'\n')
    else:
        assert cases == json.loads(fixture.read_text())['cases'], 'Independent fixtures changed'
    print(f'{len(cases)} independent ADMA cases reproduced')

if __name__ == '__main__':
    main()
