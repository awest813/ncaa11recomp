#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
int main(int argc,char**argv){
 if(argc!=3)return 2;
 using namespace ps2::iop;
 const unsigned keyon=static_cast<unsigned>(std::strtoul(argv[2],nullptr,10));
 if(keyon>=384u*768u)return 2;
 auto *f=std::fopen(argv[1],"wb");if(!f)return 3;
 reset();unsigned samples=0;
 spu2::set_sink([&](const short*p,std::size_t n){std::fwrite(p,2,n*2,f);samples+=n;});
 const auto write=[](unsigned a,unsigned v){spu2::write(a,v,2);};
 for(unsigned core=0;core<2;++core){
  for(unsigned reg:{0x188u,0x18Cu,0x190u,0x194u}){write(core*0x400+reg,0xFFFF);write(core*0x400+reg+2,0xFF);}
  write(core*0x400+0x198,core?0xFFC:0xFF0);
  for(unsigned reg:{0u,2u})write(0x760+core*0x28+reg,0x3FFF);
  for(unsigned reg:{8u,10u,12u,14u})write(0x760+core*0x28+reg,0x7FFF);
 }
 auto *ram=spu2::ram();ram[0x4000]=0x0700;for(unsigned i=1;i<8;++i)ram[0x4000+i]=0x7777;
 write(0,0x3FFF);write(2,0x2000);write(4,0x1000);write(6,0x00FF);write(8,0x1FC0);write(0x1C0,0);write(0x1C2,0x4000);
 run(keyon*8ull);write(0x1A0,1);run((384*768+1-keyon)*8ull);
 if(const char *path=std::getenv("SPU2_REFERENCE_RAM")){
  auto *dump=std::fopen(path,"wb");if(!dump)return 5;
  std::fwrite(spu2::ram(),2,0x2000,dump);std::fclose(dump);
 }
 spu2::set_sink({});std::fclose(f);std::printf("native samples %u keyon IOP cycle %u\n",samples,keyon);return samples==384?0:4;
}
