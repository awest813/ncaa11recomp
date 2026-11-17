#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "ps2/state_file.hpp"
#include "spu2_test_setup.hpp"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <vector>

int main() {
    using namespace ps2;
    iop::reset(); connect_spu_test_mixer();
    auto *ram = iop::spu2::ram(); ram[0x4000] = 0x0700;
    for (unsigned n=1;n<8;++n) ram[0x4000+n] = 0x1357u ^ (n * 0x1101u);
    const auto write=[](unsigned at,unsigned value){iop::spu2::write(at,value,2);};
    write(0,0x3FFF); write(2,0x2800); write(4,0x1345);
    write(6,0x00FF); write(8,0x1FC0); write(0x1C0,0); write(0x1C2,0x4000); write(0x1A0,1);
    std::vector<std::int16_t> pcm;
    iop::spu2::set_sink([&](const std::int16_t *samples,std::size_t count){pcm.insert(pcm.end(),samples,samples+count*2);});
    constexpr auto checkpoint = 17ull*768+381;
    iop::run(checkpoint*8);
    if (!pcm.empty()) return 1; //17 rendered samples have not filled the32-frame host block.
    state::Writer saved; saved.set_version(state::kFileVersion); iop::state(saved);
    constexpr auto tail = (512ull*768+1-checkpoint)*8;
    iop::run(tail);
    const auto expected = pcm;
    const std::vector<std::uint16_t> expected_ram(ram,ram+(1u<<20));
    if (expected.size()!=512*2 || std::all_of(expected.begin(),expected.end(),[](auto v){return !v;})) return 2;
    pcm.clear();
    state::Reader reader(saved.out.data(),saved.out.size()); reader.set_version(state::kFileVersion); iop::state(reader);
    iop::run(tail);
    if (pcm!=expected || !std::equal(expected_ram.begin(),expected_ram.end(),iop::spu2::ram())) {
        std::fprintf(stderr,"Partial host block, sample deadline or wrapped SPU RAM failed checkpoint continuation\n"); return 3;
    }
    iop::spu2::set_sink({});
    state::Writer component; component.set_version(state::kFileVersion); iop::spu2::state(component);
    for (bool bad_cursor : {false,true}) {
        auto bytes=component.out;
        // Version16 extension: u16 ring cursor, u32 pending count, 64*s16 PCM.
        if (bad_cursor) {bytes[bytes.size()-134]=0;bytes[bytes.size()-133]=2;}
        else {const std::uint32_t invalid=32;std::memcpy(bytes.data()+bytes.size()-132,&invalid,4);}
        bool rejected=false;
        try {state::Reader bad(bytes.data(),bytes.size());bad.set_version(state::kFileVersion);iop::spu2::state(bad);}
        catch (const std::runtime_error &) {rejected=true;}
        if (!rejected) return 4;
    }
    std::puts("Partial17-frame output, fractional sample deadline, wrapped ring RAM and malformed state checks passed");
}
