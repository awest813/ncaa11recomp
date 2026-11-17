#!/usr/bin/env python3
"""Audit a private cold game SPU2 stream against pinned PCSX2, without shipping audio.

Requires existing native and reference Ninja builds. Builds instrumented source
copies only; the production runtime and independent DSP sources stay untouched.
The trace includes game audio and DMA payloads: keep the output directory private.
"""
import argparse
import contextlib
import gzip
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import threading
import wave
import spu2_pcm_reference as ref

ROOT = Path(__file__).resolve().parents[1]

def replace_once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f'Capture hook missing or ambiguous: {anchor!r}')
    return text.replace(anchor, replacement)

def compress_file(path):
    # Transparent compression preserves bytes and permissions on constrained Macs.
    if os.uname().sysname != 'Darwin':
        return
    temp = path.with_name(path.name+'.hfs-tmp')
    before = path.stat()
    digest = ref.sha(path)
    try:
        subprocess.run(['/usr/bin/ditto','--hfsCompression',str(path),str(temp)],check=True)
        assert ref.sha(temp) == digest and temp.stat().st_mode == before.st_mode
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    os.replace(temp,path)

def build_native(build, out):
    lines = ref.commands(ROOT/'tools/bin/ninja',build,'ps2run')
    source = ROOT/'runtime/src/iop/spu2.cpp'
    text = source.read_text()
    bridge = (ROOT/'tests/reference/spu2_game_capture.inc').read_text()
    text = replace_once(text,'namespace ps2::iop::spu2 {\n\nnamespace {',bridge+'\nnamespace ps2::iop::spu2 {\n\nnamespace {')
    for anchor, replacement in [
        ('void reset() {','void reset() {\n    trace_capture::begin();'),
        ('    g_output[g_output_frames * 2] = out[0];','    trace_capture::sample(g_next_tick,out);\n    g_output[g_output_frames * 2] = out[0];'),
        ('        std::memcpy(&g_ram[kInputBase[core] + slot], ram_ptr(t.madr), bytes);','        trace_capture::consume(core,t.madr,bytes);\n        std::memcpy(&g_ram[kInputBase[core] + slot], ram_ptr(t.madr), bytes);'),
        ('    const std::uint32_t off = a & 0x7FEu;\n    v &= 0xFFFFu;','    trace_capture::write(a,size,v&0xFFFFu);\n    const std::uint32_t off = a & 0x7FEu;\n    v &= 0xFFFFu;'),
        ('std::uint32_t read(std::uint32_t a, unsigned size) {','std::uint32_t read(std::uint32_t a, unsigned size) {\n    if(size==4){const auto low=read(a,2);return low|(read(a+2,2)<<16);}'),
        ('    return value;\n}\n\nvoid write(std::uint32_t a,','    trace_capture::read(a,size,value);\n    return value;\n}\n\nvoid write(std::uint32_t a,'),
        ('    Core &k = g_cores[core];\n    ++g_input_dma[core].generation;','    Core &k = g_cores[core];\n    ++g_input_dma[core].generation;\n    trace_capture::dma(core,madr,words,to_spu,channel,(k.admas&(1u<<core))!=0);'),
        ('void stop_dma(int core) {','void stop_dma(int core) { trace_capture::stop(core);')]:
        text = replace_once(text,anchor,replacement)
    private_source = out/'spu2-capture.cpp'
    private_source.write_text(text)
    command = shlex.split(next(x for x in lines if x.endswith('/runtime/src/iop/spu2.cpp')))
    command[command.index('-o')+1] = str(out/'spu2-capture.o')
    command[command.index('-MF')+1] = str(out/'spu2-capture.d')
    command[-1] = str(private_source)
    command += ['-iquote',str(source.parent)]
    subprocess.run(command,cwd=build,check=True)
    link = ref.link_command(lines[-1])
    runner = out/'ps2run-spu2-capture'
    link[link.index('-o')+1] = str(runner)
    link.insert(link.index('libps2runtime.a'),str(out/'spu2-capture.o'))
    subprocess.run(link,cwd=build,check=True)
    compress_file(runner)
    return runner, [command,link]

def build_reference(source, build, out):
    _, primary = ref.verify_source(source)
    lines = ref.commands(ROOT/'tools/bin/ninja',build,'pcsx2-gsrunner')
    bridge = (ROOT/'tests/reference/spu2_pcm_capture.inc').read_text()
    bridge = replace_once(bridge,'static unsigned reference_samples;','static unsigned reference_samples;\nstatic short reference_last_sample[2];')
    bridge = replace_once(bridge,'    ++reference_samples;','    reference_last_sample[0]=sample[0];reference_last_sample[1]=sample[1];\n    ++reference_samples;')
    text = (source/'pcsx2-gsrunner/Main.cpp').read_text()
    entry = 'int main(int argc, char* argv[])\n{'
    assert text.count(entry) == 1
    at = text.index(entry)
    text = text[:at]+bridge+'\n'+(ROOT/'tests/reference/spu2_game_replay.inc').read_text()+'\n'+text[at:]
    text = replace_once(text,entry,entry+'\n    if(argc==4 && std::string_view(argv[1])=="--spu2-trace") return spu2_trace_main(argv[2],argv[3]);')
    (out/'ReferenceMain.cpp').write_text(text)
    text = (source/'pcsx2/SPU2/spu2.cpp').read_text()
    hook = '__forceinline void spu2Output(StereoOut32 out)\n{'
    text = replace_once(text,hook,'extern "C" void reference_spu2_sample(int,int);\n'+hook+'\n    reference_spu2_sample(clamp_mix(out.Left),clamp_mix(out.Right));\n    return;')
    (out/'ReferenceSpu2.cpp').write_text(text)
    commands = [ref.compile_copy(lines,suffix,out/(name+'.cpp'),out/(name+'.o'),build)
        for name,suffix in [('ReferenceMain','/pcsx2-gsrunner/Main.cpp'),('ReferenceSpu2','/pcsx2/SPU2/spu2.cpp')]]
    link = ref.link_command(lines[-1])
    for old,name in [('pcsx2-gsrunner/CMakeFiles/pcsx2-gsrunner.dir/Main.cpp.o','ReferenceMain.o'),('pcsx2/CMakeFiles/PCSX2.dir/SPU2/spu2.cpp.o','ReferenceSpu2.o')]:
        link[link.index(old)] = str(out/name)
    runner = build/'pcsx2-gsrunner/pcsx2-spu2-game-reference'
    link[link.index('-o')+1] = str(runner)
    subprocess.run(link,cwd=build,check=True)
    compress_file(runner)
    return runner, commands+[link], primary

def capture(runner, args, out):
    card = out/'card.ps2'
    shutil.copyfile(args.memcard,card)
    compress_file(card)
    before = ref.sha(card)
    fifo = out/'trace.fifo'
    os.mkfifo(fifo)
    dummy = os.open(fifo,os.O_RDWR|os.O_NONBLOCK)
    errors = []
    def consume():
        try:
            with fifo.open('rb',buffering=0) as src,gzip.open(out/'spu2.trace.gz','wb',compresslevel=1) as dst:
                shutil.copyfileobj(src,dst,1<<18)
        except Exception as exc:
            errors.append(str(exc))
    thread = threading.Thread(target=consume,daemon=True)
    thread.start()
    (out/'frames').mkdir()
    command = [str(runner),str(args.disc),'--ntsc','--widescreen','--frames',str(args.frames),
        '--memcard',str(card),'--frames-dir',str(out/'frames'),'--frame-every',str(args.frame_every),'--misses',str(out/'misses.txt')]
    for flag,values in [('--press',args.press),('--axis',args.axis)]:
        for value in values: command.extend([flag,value])
    env = dict(os.environ,PS2_GS='gpu',PS2_INTERP='0',PS2_SPU2_TRACE=str(fifo))
    if args.compact:
        env.pop('PS2_DUMP_AUDIO',None)
    else:
        env['PS2_DUMP_AUDIO']=str(out/'audio.wav')
    if args.clock_library:
        env['DYLD_INSERT_LIBRARIES'] = str(args.clock_library)
    try:
        with (out/'run.log').open('w') as log:
            result = subprocess.run(command,stdout=log,stderr=log,env=env,timeout=args.timeout)
    finally:
        os.close(dummy)
        thread.join(30)
        fifo.unlink()
    assert result.returncode == 0 and not errors and not thread.is_alive(), (result.returncode,errors)
    log = (out/'run.log').read_text()
    assert f'stopped after {args.frames} frames' in log and 'frame limit reached' in log
    assert not (out/'misses.txt').exists() or not (out/'misses.txt').read_text().strip(), 'Strict EE misses'
    assert before == ref.sha(card), 'Audit changed its isolated memory card'
    return dict(command=command,memcard_sha256=before,strict_ee_misses=0)

def extract_pcm(path, output):
    import struct
    counts = {}
    last_clock = 0
    footer = None
    digest = hashlib.sha256()
    with gzip.open(path,'rb') as src,(output.open('wb') if output else contextlib.nullcontext()) as dst:
        assert src.read(16) == b'SPU2TRC1'+struct.pack('<II',1,768)
        while True:
            header = src.read(16)
            if not header: break
            assert len(header) == 16
            clock,kind,size = struct.unpack('<QII',header)
            assert clock >= last_clock and size <= 4<<20
            payload = src.read(size)
            assert len(payload) == size
            last_clock = clock
            counts[kind] = counts.get(kind,0)+1
            if kind == 5:
                assert size == 4 and clock == counts[kind]*768
                digest.update(payload)
                if dst: dst.write(payload)
            if kind == 255:
                assert size == 48 and footer is None
                footer = struct.unpack('<6Q',payload)
    assert footer and footer[0] == sum(counts.values()) and footer[1] == counts.get(5,0)
    assert not counts.get(4,0) and not counts.get(7,0), 'DMA stop/source mutation needs extended replay support'
    return dict(event_counts=counts,raw_stereo_frames=counts.get(5,0),raw_pcm_sha256=digest.hexdigest(),footer=footer,last_clock=last_clock)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--disc',type=Path,default=ROOT/'games/ncaa11/disc.iso')
    p.add_argument('--memcard',type=Path,default=ROOT/'games/ncaa11/probes/strict-offline-exhibition-gameplay/audit.ps2')
    p.add_argument('--native-build',type=Path,default=ROOT/'build/native-ncaa11')
    p.add_argument('--reference-source',type=Path,default=ROOT/'tools/pcsx2-reference/source')
    p.add_argument('--reference-build',type=Path,default=ROOT/'build/pcsx2-gsrunner-reference')
    p.add_argument('--clock-library',type=Path)
    p.add_argument('--frames',type=int,default=1200)
    p.add_argument('--frame-every',type=int,default=300)
    p.add_argument('--timeout',type=int,default=180)
    p.add_argument('--press',action='append',default=[],help='Scripted field:button press, passed to native runner')
    p.add_argument('--axis',action='append',default=[],help='Scripted field:axis:value:duration, passed to native runner')
    p.add_argument('--compact',action='store_true',help='Retain trace and all sample comparisons; omit redundant PCM/WAV files and the host-block check')
    p.add_argument('--require-match',action='store_true',help='Require exact raw PCM; MMIO discrepancies remain reported')
    args = p.parse_args()
    if not 1 <= args.frames <= 216000 or args.frame_every < 1:
        p.error('Use1..216000 fields and a positive capture interval (up to one hour of NTSC trace)')
    for key,value in vars(args).items():
        if isinstance(value,Path): setattr(args,key,value.resolve())
    out = args.out
    out.mkdir(parents=True,exist_ok=False)
    # Validate the independent source before expensive native capture.
    ref.verify_source(args.reference_source)
    source_paths = [ROOT/'runtime/src/iop/spu2.cpp',ROOT/'runtime/src/iop/hw.cpp',ROOT/'runtime/src/system.cpp',
        ROOT/'runtime/include/ps2/state_file.hpp',ROOT/'tests/reference/spu2_game_capture.inc',
        ROOT/'tests/reference/spu2_game_replay.inc',ROOT/'tests/reference/spu2_pcm_capture.inc',Path(__file__).resolve()]
    source_hashes = {str(p.relative_to(ROOT)):ref.sha(p) for p in source_paths}
    runtime_hash = ref.sha(args.native_build/'libps2runtime.a')
    game_hash = ref.sha(args.native_build/'libps2game.a')
    native, native_commands = build_native(args.native_build,out)
    report = capture(native,args,out)
    report.update(extract_pcm(out/'spu2.trace.gz',None if args.compact else out/'native-raw.pcm'))
    reference, reference_commands, primary = build_reference(args.reference_source,args.reference_build,out)
    reference_env = dict(os.environ)
    reference_env.pop('SPU2_REFERENCE_DISCARD_PCM',None)
    if args.compact: reference_env['SPU2_REFERENCE_DISCARD_PCM']='1'
    with (out/'reference.log').open('w') as log:
        subprocess.run([str(reference),'--spu2-trace',str(out/'spu2.trace.gz'),str(out/'reference-raw.pcm')],stdout=log,stderr=log,check=True,timeout=args.timeout,
            env=reference_env)
    comparison = json.loads((out/'reference-raw.pcm.json').read_text())
    exact = comparison['stereo_samples']==comparison['exact_sample_frames'] and comparison['max_channel_error']==0
    host_frames = None
    if not args.compact:
        assert exact == ((out/'native-raw.pcm').read_bytes() == (out/'reference-raw.pcm').read_bytes())
        with wave.open(str(out/'audio.wav')) as wav:
            assert (wav.getnchannels(),wav.getsampwidth(),wav.getframerate()) == (2,2,48000)
            host = wav.readframes(wav.getnframes())
        raw = (out/'native-raw.pcm').read_bytes()
        assert raw[:len(host)] == host and 0 <= len(raw)-len(host) < 128
        host_frames = len(host)//4
    assert source_hashes == {str(p.relative_to(ROOT)):ref.sha(p) for p in source_paths}, 'Sources changed during capture'
    report.update(reference=comparison,pcm_exact=exact,host_stereo_frames=host_frames,host_transport_checked=not args.compact,
        classification='Independent emulator proxy, not console hardware; Reset-started sequence with recorded input script; raw DAC before host audio filtering.',
        reference_source_files=primary,native_runner_sha256=ref.sha(native),reference_runner_sha256=ref.sha(reference),
        commands=native_commands+reference_commands,
        source_hashes=source_hashes,native_runtime_archive_sha256=runtime_hash,native_game_archive_sha256=game_hash,
        evidence_sha256={p.name:ref.sha(p) for p in [out/'spu2.trace.gz',out/'native-raw.pcm',out/'reference-raw.pcm'] if p.exists()})
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    for path in [out/'native-raw.pcm',out/'reference-raw.pcm',out/'audio.wav',*(out/'frames').glob('*.ppm')]:
        if path.exists(): compress_file(path)
    print(f"Game audio: {comparison['exact_sample_frames']}/{comparison['stereo_samples']} frames exact; {comparison['read_mismatches']} MMIO differences; {comparison['overlapping_reference_dmas']} overlapping DMAs")
    if args.require_match and not exact: raise SystemExit(1)

if __name__ == '__main__':
    main()
