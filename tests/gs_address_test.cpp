#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
namespace {
struct AddressGroup { unsigned psm, bp, bw, address[64]; };
#include "gs_address_golden.hpp"
constexpr unsigned xs[] = {0,7,31,63,64,127,128,255};
constexpr unsigned ys[] = {0,31,63,64,127,128,255,256};
unsigned bits(unsigned p) { return p==20?4:p==19?8:(p==2||p==10||p==50||p==58)?16:32; }
unsigned mask(unsigned b) { return b==32?~0u:(1u<<b)-1; }
void physical_write(std::uint8_t *mem, unsigned address, unsigned b, unsigned value) {
    address &= (ps2::gs::kMemorySize*8/b)-1;
    if(b==4) { auto &v=mem[address/2]; unsigned shift=(address&1)*4; v=(v&~(15u<<shift))|((value&15u)<<shift); }
    else std::memcpy(mem+address*(b/8), &value, b/8);
}
unsigned color(unsigned raw,unsigned p) {
    if(p==19||p==20)return 0x80000000u|raw;
    if(bits(p)==16)return ((raw&31)<<3)|(((raw>>5)&31)<<11)|(((raw>>10)&31)<<19)|((raw&0x8000?128u:64u)<<24);
    return raw;
}
}
int main(int argc,char **argv) {
    using namespace ps2::gs;
    const bool gpu_mode=argc==2&&std::strcmp(argv[1],"--gpu")==0;
    setenv("PS2_GS",gpu_mode?"gpu":"cpu",1);init();
#ifdef PS2_GPU
    if(gpu_mode&&gpu::mode()==gpu::Mode::off)return 77;
#else
    if(gpu_mode)return 77;
#endif
    std::vector<std::uint32_t> initial(kMemorySize/4),palette(512);
    std::vector<std::uint8_t> actual(kMemorySize),expected(kMemorySize);
    for(unsigned i=0;i<512;++i)palette[i]=0x80000000u|(i&255);
    unsigned checked=0,uploads=0;
    for(const auto &g:kAddressGroups) {
        const unsigned b=bits(g.psm),unitmask=kMemorySize*8/b-1;
        // The output page must not alias any sampled physical address.
        unsigned framebuffer=511;
        while(std::any_of(std::begin(g.address),std::end(g.address),[&](unsigned a){return ((a&unitmask)*b/8)/8192==framebuffer;}))--framebuffer;
        for(unsigned pass=0;pass<(23+b-1)/b;++pass) {
            const unsigned shift=pass*b;
            for(unsigned i=0;i<kMemorySize*8/b;++i)physical_write(memory(),i,b,(i>>shift)&mask(b));
            State s{};s.prmodecont=s.colclamp=1;s.prim=16|256;s.texa=64|(128ull<<32);
            for(unsigned i=0;i<512;++i)s.clut[i]=palette[i];
            auto &c=s.ctx[0];c.frame=framebuffer|(1ull<<16);c.zbuf=1ull<<32;c.scissor=7ull<<16|7ull<<48;
            c.tex0=g.bp|(std::uint64_t(g.bw)<<14)|(std::uint64_t(g.psm)<<20)|(9ull<<26)|(9ull<<30)|(1ull<<34)|(1ull<<35);
#ifdef PS2_GPU
            if(gpu_mode) { std::memcpy(initial.data(),memory(),kMemorySize);gpu::write_state(initial,1,palette);++g_setup_generation;
                // 128 points also exercise the predecoder; PS2_DECODE=0 checks
                // direct Fmt addressing separately with exactly the same gold.
                for(unsigned repeat=0;repeat<2;++repeat)for(unsigned i=0;i<64;++i) {
                    Vertex v{};v.x=(i%8)*16;v.y=(i/8)*16;v.u=xs[i%8]*16;v.v=ys[i/8]*16;v.q=1;v.r=v.g=v.b=v.a=128;
                    gpu::draw(s,&v,1);
                }
                gpu::flush();gpu::download(actual.data());std::memcpy(memory(),actual.data(),kMemorySize);
            }
#endif
            for(unsigned i=0;i<64;++i) {
                const unsigned raw=((g.address[i]&unitmask)>>shift)&mask(b);
                const unsigned want=gpu_mode?color(raw,g.psm):raw;
                const unsigned got=gpu_mode?read_pixel(PSMCT32,framebuffer*32,1,i%8,i/8):read_pixel(g.psm,g.bp,g.bw,xs[i%8],ys[i/8]);
                if(got!=want) {std::fprintf(stderr,"%s address PSM %u BP %u BW %u x%u y%u pass%u: %08x expected %08x\n",gpu_mode?"GPU":"CPU",g.psm,g.bp,g.bw,xs[i%8],ys[i/8],pass,got,want);return 1;}
                ++checked;
            }
        }
        // Independent physical writes build the entire expected VRAM image.
        // Uploads use locate(), while texture/decode reads exercise addr().
        std::fill(initial.begin(),initial.end(),0);std::fill(expected.begin(),expected.end(),0);std::memset(memory(),0,kMemorySize);
#ifdef PS2_GPU
        if(gpu_mode)gpu::write_state(initial,1,palette);
#endif
        for(unsigned i=0;i<64;++i) {
            physical_write(expected.data(),g.address[i],b,mask(b));
            write(0x50,(std::uint64_t(g.bp)<<32)|(std::uint64_t(g.bw)<<48)|(std::uint64_t(g.psm)<<56));
            write(0x51,(std::uint64_t(xs[i%8])<<32)|(std::uint64_t(ys[i/8])<<48));
            write(0x52,1ull|(1ull<<32));write(0x53,0);
            const std::array<std::uint32_t,4> data{~0u,~0u,~0u,~0u};write_image(reinterpret_cast<const std::uint8_t*>(data.data()),1);++uploads;
        }
#ifdef PS2_GPU
        if(gpu_mode){gpu::flush();gpu::download(memory());}
#endif
        if(!std::equal(expected.begin(),expected.end(),memory())) {std::fprintf(stderr,"%s independent upload address mismatch PSM %u BP %u BW %u\n",gpu_mode?"GPU":"CPU",g.psm,g.bp,g.bw);return 2;}
    }
#ifdef PS2_GPU
    if(gpu_mode)gpu::stats();
#endif
    std::printf("%u %s independent address read channels and %u uploads passed\n",checked,gpu_mode?"GPU":"CPU",uploads);
}
