import argparse
import gzip
import os
from pathlib import Path
import subprocess
import tempfile
import wave
p=argparse.ArgumentParser();p.add_argument('--runner',type=Path,required=True);args=p.parse_args()
with tempfile.TemporaryDirectory(prefix='ps2-cadence-') as temp:
    root=Path(temp)
    for pal in [False,True]:
        state=root/('pal.state' if pal else 'ntsc.state');parent=root/'parent.txt';child=root/'child.txt';mode=['--pal'] if pal else []
        full, resumed = root/'full.wav', root/'resumed.wav'
        env = dict(os.environ, PS2_DUMP_AUDIO_TAIL='1', PS2_DUMP_AUDIO=str(full))
        subprocess.run([str(args.runner),*mode,'--save',str(state),'--report',str(parent)],check=True,env=env)
        env['PS2_DUMP_AUDIO'] = str(resumed)
        subprocess.run([str(args.runner),*mode,'--load',str(state),'--report',str(child)],check=True,env=env)
        a=list(map(int,parent.read_text().split()));b=list(map(int,child.read_text().split()));assert a[0]-a[1]==b[0] and a[2:]==b[2:],(a,b)
        # The 32-frame sink leaves the last 31 frames pending at this boundary.
        with wave.open(str(full)) as f, wave.open(str(resumed)) as r:
            assert f.getnframes() == (576000 if pal else 480480) - 1 == a[0] + 31
            assert r.getnframes() == b[0] + 31
            f.setpos(a[1])
            assert f.readframes(r.getnframes()) == r.readframes(r.getnframes())
        state.unlink()
    legacy=root/'legacy.state'
    legacy.write_bytes(gzip.decompress((Path(__file__).parent/'fixtures/video-cadence-v14-ntsc.state.gz').read_bytes()))
    subprocess.run([str(args.runner),'--load',str(legacy),'--expect-timer3','58539','--expect-timer3-at','18446744073709551615'],check=True)
    legacy.write_bytes(gzip.decompress((Path(__file__).parent/'fixtures/video-cadence-v14-ntsc-compare.state.gz').read_bytes()))
    subprocess.run([str(args.runner),'--load',str(legacy),'--expect-timer3','58539','--expect-timer3-at','1227228994'],check=True)
print('NTSC/PAL fractional cadence and audible PCM continuation survive checkpoint reload')
