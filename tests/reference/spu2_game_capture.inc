namespace ps2::iop::spu2::trace_capture {
static std::FILE *file;
static std::uint64_t records,ticks,writes,reads,dmas,changed;
struct Pending {std::uint32_t madr;std::vector<std::uint8_t> bytes;std::size_t used=0;};
static std::deque<Pending> pending[2];
static void bytes(const void *p,std::size_t n){if(std::fwrite(p,1,n,file)!=n)throw std::runtime_error("SPU2 trace write failed");}
template<class T> static void pod(T value){bytes(&value,sizeof value);}
static void event(std::uint64_t clock,std::uint32_t type,std::uint32_t size){pod(clock);pod(type);pod(size);++records;}
struct Closer {~Closer(){if(!file)return;event(kernel::now(),255,48);for(auto n:{records,ticks,writes,reads,dmas,changed})pod(n);std::fclose(file);file=nullptr;}};
static void begin(){
 if(file)throw std::runtime_error("Repeated SPU2 reset in a cold trace");
 const char *path=std::getenv("PS2_SPU2_TRACE");if(!path)return;
 file=std::fopen(path,"wb");if(!file)throw std::runtime_error("Cannot open SPU2 trace transport");
 static Closer closer;std::setvbuf(file,nullptr,_IOFBF,1u<<20);bytes("SPU2TRC1",8);pod(std::uint32_t(1));pod(std::uint32_t(768));event(0,0,0);
}
static void sample(std::uint64_t clock,const std::int16_t *pcm){if(!file)return;event(clock,5,4);bytes(pcm,4);++ticks;}
static void write(std::uint32_t address,std::uint32_t size,std::uint32_t value){if(!file)return;event(kernel::now(),1,12);pod(address&0x7FEu);pod(size);pod(value);++writes;}
static void read(std::uint32_t address,std::uint32_t size,std::uint32_t value){if(!file)return;event(kernel::now(),2,12);pod(address&0x7FEu);pod(size);pod(value);++reads;}
static void dma(int core,std::uint32_t madr,std::uint32_t words,bool to_spu,int channel,bool adma){
 if(!file)return;if(words>(1u<<19))throw std::runtime_error("Oversized SPU2 trace DMA");
 std::vector<std::uint8_t> data(to_spu?words*4:0);for(std::size_t n=0;n<data.size();++n)data[n]=*ram_ptr(madr+static_cast<std::uint32_t>(n));
 event(kernel::now(),3,20+static_cast<std::uint32_t>(data.size()));pod(std::uint32_t(core));pod(madr);pod(words);pod(std::uint32_t((to_spu?1:0)|(adma?2:0)));pod(std::uint32_t(channel+1));if(!data.empty())bytes(data.data(),data.size());++dmas;
 if(to_spu&&adma)pending[core].push_back(Pending{madr,std::move(data)});
}
static void consume(int core,std::uint32_t madr,std::uint32_t count){
 if(!file)return;if(pending[core].empty())throw std::runtime_error("Missing SPU2 trace DMA source");auto &p=pending[core].front();
 if(madr!=p.madr+p.used||p.used+count>p.bytes.size())throw std::runtime_error("SPU2 trace DMA source range mismatch");
 bool equal=true;for(std::uint32_t n=0;n<count;++n)equal&=p.bytes[p.used+n]==*ram_ptr(madr+n);
 if(!equal){event(kernel::now(),7,12);pod(std::uint32_t(core));pod(madr);pod(count);++changed;}
 p.used+=count;if(p.used==p.bytes.size())pending[core].pop_front();
}
static void stop(int core){if(!file)return;event(kernel::now(),4,8);pod(std::uint32_t(core));pod(std::uint32_t(pending[core].size()));pending[core].clear();}
}
