// Link against the preserved97616d2 runtime; explicitly write its17 wire schema.
#include "iop/iop.hpp"
#include "iop/hw.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include <cstdio>
#include <cstdlib>
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    unsigned core=std::strtoul(argv[2],nullptr,10);if(core>1)return 2;
    using namespace ps2;iop::reset();const unsigned base=core?0x1F801500:0x1F8010C0;
    const auto write=[](unsigned a,unsigned v){iop::hw::write(a,v,4);};
    const auto start=[&](unsigned words){write(base,0x10000);write(base+4,words);write(base+8,0x01000201);};
    iop::spu2::write(core*0x400+0x19A,0x8020,2);start(128);iop::run(512*8ull);write(base+8,0);start(512);
    state::Writer saved;saved.set_version(17);iop::state(saved);
    auto *file=std::fopen(argv[1],"wb");if(!file)return 3;
    auto count=std::fwrite(saved.out.data(),1,saved.out.size(),file);std::fclose(file);
    // The original reader must accept the exact bytes before freezing a fixture.
    state::Reader reader(saved.out.data(),saved.out.size());reader.set_version(17);iop::state(reader);
    return count==saved.out.size()?0:4;
}
