#!/usr/bin/env python3
"""Build a bounded-memory host transport for the existing pinned GSRunner.

Changes only its dump input and screenshot selection. The GS dispatch switch,
freeze load and renderer sources are preserved. Requires an existing reference build.
"""
import argparse
import json
from pathlib import Path
import subprocess
import spu2_pcm_reference as ref
from spu2_game_audio_audit import compress_file,replace_once
ROOT=Path(__file__).resolve().parents[1]
def verify_source(source):
 fixture=json.loads((ROOT/'tests/fixtures/gs-stream-source.json').read_text())
 for group in ['source_files','host_source_files']:
  for path,expected in fixture[group].items():
   if ref.sha(source/path)!=expected:
    raise ValueError('Independent GS source differs from the pinned input: '+path)
 return fixture
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=ROOT/'tools/pcsx2-reference/source');p.add_argument('--build',type=Path,default=ROOT/'build/pcsx2-gsrunner-reference');p.add_argument('--out',type=Path,required=True);a=p.parse_args();source,build,out=(x.resolve() for x in (a.source,a.build,a.out));out.mkdir(parents=True,exist_ok=False)
 fixture=verify_source(source)
 lines=ref.commands(ROOT/'tools/bin/ninja',build,'pcsx2-gsrunner');original=source/'pcsx2/GSDumpReplayer.cpp';text=original.read_text();anchor='static std::unique_ptr<GSDumpFile> s_dump_file;';text=replace_once(text,anchor,(ROOT/'tests/reference/gs_stream_reader.inc').read_text()+'\n'+anchor)
 anchor='\tConsole.WriteLn("(GSDumpReplayer) Read file in %.2f ms.", timer.GetTimeMilliseconds());';text=replace_once(text,anchor,'\tGSReferenceStream::open();\n\tif(GSReferenceStream::failed)return false;\n'+anchor)
 start=text.index('\tconst GSDumpFile::GSData& packet = s_dump_file->GetPackets()[s_current_packet];');end=text.index('\n\tswitch (packet.id)',start);old=text[start:end];new='''\tconst GSDumpFile::GSData *selected;
\tif(GSReferenceStream::file){
\t\tif(!GSReferenceStream::next()){
\t\t\tHost::RequestVMShutdown(false,false,false);s_dump_running=false;return;
\t\t}
\t\tselected=&GSReferenceStream::packet;
\t} else {
'''+old.replace('\tconst GSDumpFile::GSData& packet = s_dump_file->GetPackets()[s_current_packet];','\tselected = &s_dump_file->GetPackets()[s_current_packet];')+'\n\t}\n\tconst GSDumpFile::GSData &packet=*selected;\n';text=text[:start]+new+text[end:];(out/'GSDumpReplayer.cpp').write_text(text)
 original_main=source/'pcsx2-gsrunner/Main.cpp';text=original_main.read_text();anchor='void Host::BeginPresentFrame()\n{';helper='''extern bool gs_reference_stream_failed();
static bool reference_keep_frame(u32 frame) {
 const char *value=std::getenv("PS2_GS_REFERENCE_KEEP");if(!value)return true;
 while(*value){char *end;auto next=std::strtoul(value,&end,10);if(end==value)break;if(next==frame)return true;value=*end==','?end+1:end;}
 return false;
}
''';text=replace_once(text,anchor,helper+'\n'+anchor);text=replace_once(text,'if (s_loop_number == 0 && !s_output_prefix.empty())','if (s_loop_number == 0 && !s_output_prefix.empty() && reference_keep_frame(s_dump_frame_number))');text=replace_once(text,'ret->store(EXIT_SUCCESS);','ret->store(gs_reference_stream_failed()?EXIT_FAILURE:EXIT_SUCCESS);');(out/'Main.cpp').write_text(text)
 commands=[ref.compile_copy(lines,suffix,out/(name+'.cpp'),out/(name+'.o'),build) for name,suffix in [('GSDumpReplayer','/pcsx2/GSDumpReplayer.cpp'),('Main','/pcsx2-gsrunner/Main.cpp')]]
 link=ref.link_command(lines[-1]);link[link.index('pcsx2/CMakeFiles/PCSX2.dir/GSDumpReplayer.cpp.o')]=str(out/'GSDumpReplayer.o');link[link.index('pcsx2-gsrunner/CMakeFiles/pcsx2-gsrunner.dir/Main.cpp.o')]=str(out/'Main.o');runner=build/'pcsx2-gsrunner/pcsx2-gs-stream-reference';link[link.index('-o')+1]=str(runner);subprocess.run(link,cwd=build,check=True);compress_file(runner);commands.append(link)
 report=dict(runner=str(runner),runner_sha256=ref.sha(runner),commands=commands,source_inputs={str(p.relative_to(source)):ref.sha(p) for p in [original,original_main]},bridge_sha256=ref.sha(ROOT/'tests/reference/gs_stream_reader.inc'),scope='Host transport and selected screenshots only. Existing initial freeze load, GS packet dispatch switch and independent renderer unchanged. Calibration against canonical replay required.')
 report['pinned_source_verification']=fixture
 verify_source(source)
 (out/'build.json').write_text(json.dumps(report,indent=2)+'\n');print(runner)
if __name__=='__main__':main()
