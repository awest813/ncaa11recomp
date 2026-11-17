#!/usr/bin/env python3
"""Build a pinned, headless libgpu2 research reference on macOS.

Requires a separate clean checkout; downloads nothing and changes no upstream
files. Only the unused X11 window is replaced with an aborting host stub.
The original headless display, GS math and upstream behavioural probes remain.
This is another imperfect model, not console qualification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

COMMIT = '89c9c4d5dccf90d890ed26d635c4b70e2b60014a'
MODULES = ('addrconv libgpu2 pre1 pre3 slong div txm_div texfunc param pcalc '
           'dbg clut bitblt xif memory memif dda pcrtc txm gpu2 gpu2reg '
           'drawprim gpu2vec').split()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(source):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=source, text=True).strip()
    if git('rev-parse', 'HEAD') != COMMIT or git('status', '--porcelain'):
        raise ValueError('Expected a clean libgpu2 checkout at ' + COMMIT)
    files = [source/p for p in git('ls-files').splitlines()
             if p.startswith(('src/', 'include/', 'tools/'))]
    return {str(p.relative_to(source)): sha(p) for p in files if p.is_file()}


def build(source, out):
    if sys.platform != 'darwin':
        raise ValueError('This host adapter currently supports macOS only')
    inputs = verify(source)
    out.mkdir(parents=True, exist_ok=False)
    for directory in ['include', 'src']:
        shutil.copytree(source/directory, out/directory)
    header = out/'include/xif.h'
    text = header.read_text()
    start, end = text.index('class XWindow :'), text.index('/* A rectangle')
    original = text[start:end]
    stub = '''class XWindow : public Xifbase {
public:
 XWindow() { abort(); }
 XWindow(char*) { abort(); }
 XWindow(char*,int,int) { abort(); }
 void PrepareImgBuffer(int,int) { abort(); }
 void DrawPixel(int,int,int,int,int) { abort(); }
 void DrawPixel(int,int,int,int,int,int) { abort(); }
 void DisplayPixel(int,int,int,int) { abort(); }
 void Resize(int,int) { abort(); }
 void ClearDisplay() { abort(); }
 void SetBackground(int,int,int) { abort(); }
 void Flush() { abort(); }
};
'''
    # Upstream __LINE__ values are load-bearing; retain the headless classes
    # verbatim and at their original line numbers.
    assert stub.count('\n') <= original.count('\n')
    text = text[:start] + stub + '\n'*(original.count('\n')-stub.count('\n')) + text[end:]
    text = text.replace('#include <X11/Xlib.h>', '').replace('#include <X11/Xutil.h>', '')
    header.write_text(text)
    for name in ['pcrtc.h', 'gpu2vec.h']:
        path = out/'include'/name
        path.write_text(path.read_text().replace('#include <X11/Xlib.h>', ''))
    # This TU contains only real-XWindow methods, never the headless renderer.
    (out/'src/xif.c').write_text('#include "xif.h"\n')
    shim = (source/'tools/shims-modern.c').read_text() + '''
extern "C" __attribute__((noreturn)) void __assert_fail(
 const char* e,const char* f,unsigned l,const char* fn) {
 fprintf(stderr,"%s:%u %s: %s\\n",f,l,fn,e); abort();
}
'''
    (out/'shims.cpp').write_text(shim)
    flags = ['-O2', '-fno-exceptions', '-fno-rtti', '-fno-strict-aliasing',
             '-fwrapv', '-ffp-contract=off', '-w', '-I'+str(out/'include'),
             '-include', str(out/'include/modern.h')]
    commands = []

    def run(command):
        commands.append(command)
        subprocess.run(command, check=True, timeout=120)

    for module in MODULES:
        run(['/usr/bin/clang++', *flags, '-x', 'c++', '-c',
             str(out/'src'/f'{module}.c'), '-o', str(out/f'{module}.o')])
    run(['/usr/bin/ar', 'rcs', str(out/'libgpu2.a'),
         *[str(out/f'{m}.o') for m in MODULES]])
    for name in ['probe', 'gsreplay']:
        run(['/usr/bin/clang', '-O2', '-w', '-I'+str(out/'include'),
             '-include', str(source/'tools/compat.h'), '-c',
             str(source/'tools'/f'{name}.c'), '-o', str(out/f'{name}.o')])
        run(['/usr/bin/clang++', *flags, str(out/f'{name}.o'),
             str(out/'shims.cpp'), str(out/'libgpu2.a'), '-o', str(out/name)])
    with (out/'probe.log').open('w') as log:
        subprocess.run([str(out/'probe')], stdout=log, stderr=log,
                       check=True, timeout=60)
    assert (out/'probe.log').read_text().rstrip().endswith('0 failures')
    assert verify(source) == inputs
    report = dict(commit=COMMIT, source=str(source), source_sha256=inputs,
                  commands=commands, script_sha256=sha(Path(__file__)),
                  private_sha256={str(p.relative_to(out)): sha(p)
                                  for d in ['src', 'include']
                                  for p in (out/d).glob('*') if p.is_file()},
                  shim_sha256=sha(out/'shims.cpp'),
                  runner_sha256={n: sha(out/n) for n in ['probe', 'gsreplay']},
                  upstream_probe_passed=True, hardware_accuracy_proven=False,
                  adaptation='Unused X11 class aborts; original headless classes and GS math unchanged. Linux assert symbol shim aborts on macOS.')
    (out/'build.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    build(args.source.resolve(), args.out.resolve())
    print('Built pinned headless model; upstream probes: 0 failures')


if __name__ == '__main__':
    main()
