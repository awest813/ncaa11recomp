#!/usr/bin/env python3
"""Compare a generated RAM polling loop with ordinary code across event boundaries."""
import argparse
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--recompiler', type=Path, required=True)
args = parser.parse_args()
compiler = shutil.which('clang++')
if not compiler:
    raise SystemExit('clang++ required for generated tail calls')
with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    # lw v0,8(gp); beq v0,v1,done; addiu a0,a0,-1; bne a0,zero,loop; nop; break
    words = [0x8F820008, 0x10430003, 0x2484FFFF, 0x1480FFFC, 0, 0x0000000D]
    elf = bytearray(0x118)
    elf[:7] = b'\x7fELF\x01\x01\x01'
    struct.pack_into('<HHIIIIIHHHHHH', elf, 16, 2, 8, 1, 0x100000, 52, 0, 0, 52, 32, 1, 40, 0, 0)
    struct.pack_into('<8I', elf, 52, 1, 0x100, 0x100000, 0, 24, 24, 5, 4)
    struct.pack_into('<6I', elf, 0x100, *words)
    (work / 'input.elf').write_bytes(elf)
    (work / 'polls').write_text('100000 400\n')
    objects = []
    for name in ('ordinary', 'batched'):
        folder = work / name
        command = [args.recompiler.resolve(), work / 'input.elf', '--out', folder]
        if name == 'batched':
            command += ['--ram-polls', work / 'polls']
        subprocess.run(command, check=True)
        unit = folder / 'unit_0000.cpp'
        assert ('const auto affordable' in unit.read_text()) == (name == 'batched')
        obj = work / (name + '.o')
        subprocess.run([compiler, '-std=c++20', '-O2', '-I' + str(ROOT / 'runtime/include'),
                        '-Dgen=' + name, '-c', unit, '-o', obj], check=True)
        objects.append(obj)

    harness = work / 'test.cpp'
    harness.write_text(r"""
#include "ps2/generated.hpp"
#include <cassert>
#include <cstring>
#include <cstdlib>
#include <vector>
namespace ordinary { void unit_0000(ps2::Cpu &, unsigned, unsigned); }
namespace batched { void unit_0000(ps2::Cpu &, unsigned, unsigned); }
namespace ps2 {
std::uint8_t g_ram[2048], g_spr[kScratchpadSize];
static unsigned loads;
static std::vector<int> events;
std::uint32_t slow_ld32(std::uint32_t) { return ++loads < 4 ? 0u : 7u; }
void dispatch(Cpu &, unsigned, unsigned) {}
void bad_entry(Cpu &, unsigned) { std::abort(); }
void breakpoint(Cpu &, unsigned) {}
bool preempt(Cpu &c) {
    events.push_back(c.budget);
    events.push_back(static_cast<int>(c.r[4].w[0]));
    if (events.size() == 4 && load<unsigned>(g_ram + 0x400) != 0xffffffffu) {
        store(g_ram + 0x400, 7u);
        store(g_ram + 0x404, 7u);
    }
    c.budget = 67;
    return events.size() == 10;
}
}
int main() {
    using namespace ps2;
    for (auto address : {0x400u, 0x404u, 0x10000008u})
        for (auto count : {0u, 1u, 2u, 14u, 100u, 0x80000000u})
            for (auto word : {0u, 7u, 0xffffffffu})
                for (int budget = -2; budget <= 71; ++budget) {
                    Cpu reference{};
                    std::vector<int> expected;
                    unsigned expected_loads = 0;
                    for (auto function : {ordinary::unit_0000, batched::unit_0000}) {
                        Cpu cpu{};
                        cpu.r[28].w[0] = address - 8;
                        cpu.r[3].d[0] = 7;
                        cpu.r[4].w[0] = count;
                        cpu.budget = budget;
                        store(g_ram + 0x400, word);
                        store(g_ram + 0x404, word);
                        loads = 0;
                        events.clear();
                        function(cpu, 1, 0);
                        if (function == ordinary::unit_0000) {
                            reference = cpu;
                            expected = events;
                            expected_loads = loads;
                        } else {
                            assert(!std::memcmp(cpu.r, reference.r, sizeof cpu.r));
                            assert(cpu.pc == reference.pc && cpu.budget == reference.budget);
                            assert(events == expected && loads == expected_loads);
                        }
                    }
                }
}
""")
    exe = work / 'test'
    subprocess.run([compiler, '-std=c++20', '-O2', '-I' + str(ROOT / 'runtime/include'),
                    harness, *objects, '-o', exe], check=True)
    subprocess.run([exe], check=True)

    # A probe inside a loop must still observe every iteration.
    (work / 'probes').write_text('100000\n')
    subprocess.run(command + ['--probes', work / 'probes'], check=True)
    assert 'const auto affordable' not in unit.read_text()
    # A load that writes the countdown register changes it on every read.
    struct.pack_into('<I', elf, 0x100, 0x8F840008)
    struct.pack_into('<I', elf, 0x104, 0x10830003)
    (work / 'input.elf').write_bytes(elf)
    subprocess.run(command, check=True)
    assert 'const auto affordable' not in unit.read_text()
