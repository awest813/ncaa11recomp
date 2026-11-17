// Host transport only. The independent GS packet dispatch and renderer stay intact.
#include <cstdio>
#include <cstdlib>
#include <cstring>
namespace GSReferenceStream {
static std::FILE *file;
static bool failed;
static std::vector<u8> bytes;
static GSDumpFile::GSData packet;
static u64 records, vsyncs;
static bool read(void *data,size_t count) { return !count || std::fread(data,1,count,file)==count; }
static void open() {
    const char *path=std::getenv("PS2_GS_REFERENCE_STREAM");
    if(!path)return;
    file=std::fopen(path,"rb");
    if(!file){failed=true;Console.Error("[gs-stream] cannot open transport");}
}
static bool next() {
    unsigned char kind;
    if(!read(&kind,1)) {
        if(!std::feof(file))failed=true;
        std::fprintf(stderr,"[gs-stream] end records %llu vsyncs %llu failed %u\n",static_cast<unsigned long long>(records),static_cast<unsigned long long>(vsyncs),failed);
        return false;
    }
    packet.id=static_cast<GSDumpTypes::GSType>(kind);
    size_t size=0, offset=0;
    if(kind==0){
        unsigned char path;u32 length;
        if(!read(&path,1)||!read(&length,4)||path>3||length>(16u<<20)||(length&15u)){failed=true;return false;}
        packet.path=static_cast<GSDumpTypes::GSTransferPath>(path);
        if(path==0){if(length>16384){failed=true;return false;}offset=16384-length;bytes.resize(16384);}
        else bytes.resize(length);
        size=length;
    } else if(kind==1){size=1;bytes.resize(size);++vsyncs;}
    else if(kind==2){size=4;bytes.resize(size);}
    else if(kind==3){size=8192;bytes.resize(size);}
    else {failed=true;return false;}
    if(!read(bytes.data()+offset,size)){failed=true;return false;}
    if(kind==2){u32 qwc;std::memcpy(&qwc,bytes.data(),4);if(qwc>(1u<<20)){failed=true;return false;}}
    packet.data=bytes.data();packet.length=size;++records;
    return true;
}
}
bool gs_reference_stream_failed() { return GSReferenceStream::failed; }
