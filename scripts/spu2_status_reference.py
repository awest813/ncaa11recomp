#!/usr/bin/env python3
"""Capture ROM-free SPU2 status transitions from pinned public PCSX2 MMIO/DMA APIs."""
import argparse
import json
from pathlib import Path
import subprocess
import spu2_pcm_reference as ref
from spu2_game_audio_audit import compress_file, replace_once
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=ROOT/'tools/pcsx2-reference/source')
    p.add_argument('--build',type=Path,default=ROOT/'build/pcsx2-gsrunner-reference')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--write-fixture',action='store_true')
    a=p.parse_args();source,build,out=(x.resolve() for x in (a.source,a.build,a.out))
    _,primary=ref.verify_source(source);out.mkdir(parents=True,exist_ok=False)
    lines=ref.commands(ROOT/'tools/bin/ninja',build,'pcsx2-gsrunner')
    bridge=(ROOT/'tests/reference/spu2_status_capture.inc').read_text().replace('"spu2_status_sequence.hpp"',json.dumps(str(ROOT/'tests/reference/spu2_status_sequence.hpp')))
    text=(source/'pcsx2-gsrunner/Main.cpp').read_text();entry='int main(int argc, char* argv[])\n{';assert text.count(entry)==1;at=text.index(entry)
    text=text[:at]+(ROOT/'tests/reference/spu2_pcm_capture.inc').read_text()+'\n'+bridge+'\n'+text[at:]
    text=replace_once(text,entry,entry+'\n    if(argc==3 && std::string_view(argv[1])=="--spu2-status") return spu2_status_reference_main(argv[2]);')
    (out/'Main.cpp').write_text(text)
    text=(source/'pcsx2/SPU2/spu2.cpp').read_text();hook='__forceinline void spu2Output(StereoOut32 out)\n{'
    text=replace_once(text,hook,'extern "C" void reference_spu2_sample(int,int);\n'+hook+'\n    reference_spu2_sample(clamp_mix(out.Left),clamp_mix(out.Right));\n    return;')
    (out/'spu2.cpp').write_text(text)
    commands=[ref.compile_copy(lines,suffix,out/(name+'.cpp'),out/(name+'.o'),build) for name,suffix in [('Main','/pcsx2-gsrunner/Main.cpp'),('spu2','/pcsx2/SPU2/spu2.cpp')]]
    link=ref.link_command(lines[-1])
    for old,name in [('pcsx2-gsrunner/CMakeFiles/pcsx2-gsrunner.dir/Main.cpp.o','Main.o'),('pcsx2/CMakeFiles/PCSX2.dir/SPU2/spu2.cpp.o','spu2.o')]:link[link.index(old)]=str(out/name)
    runner=build/'pcsx2-gsrunner/pcsx2-spu2-status-reference';link[link.index('-o')+1]=str(runner)
    subprocess.run(link,cwd=build,check=True);compress_file(runner);commands.append(link)
    with (out/'run.log').open('w') as log:subprocess.run([str(runner),'--spu2-status',str(out/'status.csv')],stdout=log,stderr=log,check=True,timeout=30)
    result=(out/'status.csv').read_text()
    report=dict(reference='PCSX2 v2.8.2 independent emulator proxy, not console hardware',scope='Public status MMIO, mode changes, repeated reads, ordinary DMA deadlines and ADMA completion on both cores.',reference_source_files=primary,runner_sha256=ref.sha(runner),source_hashes={str(p.relative_to(ROOT)):ref.sha(p) for p in [ROOT/'tests/reference/spu2_status_sequence.hpp',ROOT/'tests/reference/spu2_status_capture.inc']},status_csv=result,observations=len(result.splitlines()))
    (out/'build.json').write_text(json.dumps(dict(commands=commands),indent=2)+'\n');(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    fixture=ROOT/'tests/fixtures/spu2-status-reference.json'
    if a.write_fixture:fixture.write_text(json.dumps(report,indent=2)+'\n')
    else:assert result==json.loads(fixture.read_text())['status_csv']
    print(f'{len(result.splitlines())} independent SPU2 status observations captured')
if __name__=='__main__':main()
