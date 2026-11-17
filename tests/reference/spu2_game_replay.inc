#include "pcsx2/IopHw.h"
#include <zlib.h>
#include <map>
#include <array>
#include <cstring>
#include <limits>
#include <utility>
static bool trace_read(gzFile f,void *out,unsigned size){return !size||gzread(f,out,size)==static_cast<int>(size);}
static int spu2_trace_main(const char *input,const char *output){
 struct Cleanup {bool cpu=false,spu=false;gzFile in=nullptr;std::FILE *diag=nullptr;~Cleanup(){if(reference_pcm){std::fclose(reference_pcm);reference_pcm=nullptr;}if(in)gzclose(in);if(diag)std::fclose(diag);if(spu)SPU2::Close();if(cpu)VMManager::Internal::CPUThreadShutdown();}} cleanup;
 GSRunner::InitializeConsole();if(!GSRunner::InitializeConfig())return 20;GSRunner::SettingsOverride();if(!VMManager::Internal::CPUThreadInitialize())return 21;cleanup.cpu=true;VMManager::ApplySettings();psxRegs.cycle=0;if(!SPU2::Open())return 22;cleanup.spu=true;
 auto f=gzopen(input,"rb");if(!f)return 23;cleanup.in=f;char magic[8];unsigned schema,period;if(!trace_read(f,magic,8)||std::memcmp(magic,"SPU2TRC1",8)||!trace_read(f,&schema,4)||!trace_read(f,&period,4)||schema!=1||period!=768)return 24;
 const bool discard_pcm=std::getenv("SPU2_REFERENCE_DISCARD_PCM")!=nullptr;
#ifdef _WIN32
 const char *null_pcm="NUL";
#else
 const char *null_pcm="/dev/null";
#endif
 reference_pcm=std::fopen(discard_pcm?null_pcm:output,"wb");if(!reference_pcm)return 25;
 std::uint64_t last_clock=0,events=0,samples=0,equal=0,read_count=0,read_bad=0,dmas=0,overlaps=0,first_bad=UINT64_MAX,squared_error=0,peak_dma_bytes=0;unsigned max_error=0;bool footer=false;std::map<unsigned,std::uint64_t> bad_registers;std::array<std::vector<u16>,2> dma_storage;std::vector<unsigned char> payload;
 std::FILE *diagnostic=std::fopen((std::string(output)+".differences.txt").c_str(),"w");
 if(!diagnostic)return 38;cleanup.diag=diagnostic;
 const auto advance=[](std::uint64_t clock){for(;;){auto next=lClocks+768;for(const auto &core:Cores)if(core.DMAICounter>0)next=std::min<std::uint64_t>(next,core.LastClock+static_cast<unsigned>(core.DMAICounter));if(next>clock)break;psxRegs.cycle=next;TimeUpdate(next);}psxRegs.cycle=clock;TimeUpdate(clock);};
 while(true){
  std::uint64_t clock;unsigned type,size;const int got=gzread(f,&clock,8);if(!got)break;if(got!=8||!trace_read(f,&type,4)||!trace_read(f,&size,4)||size>(4u<<20)||clock<last_clock)return 26;payload.resize(size);if(!trace_read(f,payload.data(),size))return 27;last_clock=clock;++events;
  const auto word=[&](unsigned offset){unsigned v;std::memcpy(&v,payload.data()+offset,4);return v;};
  if(type!=255)advance(clock); // Footer observes the exclusive native endpoint; it is not a sample/MMIO event.
  if(type==0){if(size||events!=1)return 28;}
  else if(type==1){if(size!=12||word(4)!=2)return 29;SPU2write(0x1F900000u+word(0),static_cast<u16>(word(8)));}
  else if(type==2){if(size!=12||word(4)!=2)return 30;const auto value=SPU2read(0x1F900000u+word(0));++read_count;if(value!=word(8)){if(read_bad<32)std::fprintf(diagnostic,"read clock %llu address %03X native %04X reference %04X\n",static_cast<unsigned long long>(clock),word(0),word(8),value);++read_bad;++bad_registers[word(0)];}}
  else if(type==3){
   if(size<20)return 31;const unsigned core=word(0),madr=word(4),words=word(8),flags=word(12);if(core>1||!(flags&1)||words>(size-20)/4||size!=20+words*4)return 32;
   if(Cores[core].ReadSize||Cores[core].InputDataLeft||Cores[core].DMAICounter>0)++overlaps;
   // Each core retains only its current DMAPtr. Keep the old allocation alive
   // through replacement, then transfer ownership of the new allocation.
   std::vector<u16> buffer(words*2);if(words)std::memcpy(buffer.data(),payload.data()+20,words*4);
   peak_dma_bytes=std::max<std::uint64_t>(peak_dma_bytes,(dma_storage[0].capacity()+dma_storage[1].capacity()+buffer.capacity())*sizeof(u16));
   if(core==0){HW_DMA4_MADR=madr;HW_DMA4_TADR=madr+words*4;HW_DMA4_CHCR=0x01000201;SPU2writeDMA4Mem(buffer.data(),words*2);}else{HW_DMA7_MADR=madr;HW_DMA7_TADR=madr+words*4;HW_DMA7_CHCR=0x01000201;SPU2writeDMA7Mem(buffer.data(),words*2);}dma_storage[core]=std::move(buffer);++dmas;
  }
  else if(type==5){
   if(size!=4||reference_samples!=samples+1)return 33;short native[2];std::memcpy(native,payload.data(),4);const bool exact=native[0]==reference_last_sample[0]&&native[1]==reference_last_sample[1];if(exact)++equal;else if(first_bad==UINT64_MAX){first_bad=samples;std::fprintf(diagnostic,"first PCM mismatch sample %llu clock %llu native %d/%d reference %d/%d\n",static_cast<unsigned long long>(samples),static_cast<unsigned long long>(clock),native[0],native[1],reference_last_sample[0],reference_last_sample[1]);}for(unsigned s=0;s<2;++s){const auto error=std::abs(static_cast<int>(native[s])-reference_last_sample[s]);max_error=std::max(max_error,static_cast<unsigned>(error));squared_error+=static_cast<std::uint64_t>(error)*error;}++samples;
  }
  else if(type==255){if(size!=48)return 34;footer=true;}
  else return 35;
 }
 if(!footer||samples!=reference_samples)return 36;gzclose(f);cleanup.in=nullptr;std::fclose(reference_pcm);reference_pcm=nullptr;std::fclose(diagnostic);cleanup.diag=nullptr;
 auto report=std::fopen((std::string(output)+".json").c_str(),"w");if(!report)return 37;
 std::fprintf(report,"{\n\"events\":%llu,\"stereo_samples\":%llu,\"exact_sample_frames\":%llu,\"first_differing_sample\":%lld,\"max_channel_error\":%u,\"squared_channel_error_sum\":%llu,\"read_events\":%llu,\"read_mismatches\":%llu,\"dma_events\":%llu,\"overlapping_reference_dmas\":%llu,\"last_clock\":%llu,\"mismatches_by_register\":{",static_cast<unsigned long long>(events),static_cast<unsigned long long>(samples),static_cast<unsigned long long>(equal),first_bad==UINT64_MAX?-1ll:static_cast<long long>(first_bad),max_error,static_cast<unsigned long long>(squared_error),static_cast<unsigned long long>(read_count),static_cast<unsigned long long>(read_bad),static_cast<unsigned long long>(dmas),static_cast<unsigned long long>(overlaps),static_cast<unsigned long long>(last_clock));bool first=true;for(auto [reg,count]:bad_registers){std::fprintf(report,"%s\"0x%03X\":%llu",first?"":",",reg,static_cast<unsigned long long>(count));first=false;}std::fprintf(report,"},\"peak_dma_storage_bytes\":%llu}\n",static_cast<unsigned long long>(peak_dma_bytes));std::fclose(report);
 std::printf("Game SPU2 reference: %llu/%llu sample frames exact, reads %llu mismatches, DMAs %llu overlaps %llu\n",static_cast<unsigned long long>(equal),static_cast<unsigned long long>(samples),static_cast<unsigned long long>(read_bad),static_cast<unsigned long long>(dmas),static_cast<unsigned long long>(overlaps));return 0;
}
