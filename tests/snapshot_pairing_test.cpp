#include "iop/iop.hpp"
#include "iop/sio2.hpp"
#include "ps2/file.hpp"
#include "ps2/memory.hpp"
#include "ps2/state_file.hpp"
#include "ps2/system.hpp"
#include <chrono>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <vector>

int main() {
    using namespace ps2;
    namespace fs = std::filesystem;
    setenv("PS2_GS", "cpu", 1);
    const auto dir=fs::temp_directory_path()/("snapshot-pair-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directory(dir);
    struct Cleanup { fs::path p; ~Cleanup(){std::error_code ec;fs::remove_all(p,ec);} } cleanup{dir};
    int failed=0;
    auto check=[&](bool ok,const char *why){if(!ok){std::fprintf(stderr,"FAIL: %s\n",why);++failed;}};
    auto read=[](const fs::path &p){std::ifstream f(p,std::ios::binary);return std::vector<std::uint8_t>{std::istreambuf_iterator<char>(f),{}};};
    auto write_byte=[](unsigned value){using namespace iop::sio2;write(0x1F808268,0xC);write(0x1F808200,2u|(4u<<8)|(8u<<18));for(auto b:{0x81u,0x42u,1u,value})write(0x1F808260,b);};
    check(state::checksum(reinterpret_cast<const std::uint8_t *>("123456789"),9)==0xCBF43926u,"standard CRC-32 vector");
    const auto card=dir/"card.ps2", snap=dir/"game.state";
    std::vector<std::uint8_t> blank(528*0x4000,0xFF);
    check(write_file_atomic(card.string(),blank.data(),blank.size()),"create card");
    g_options.memcard_path=card.string();g_options.widescreen=true;
    st32(0x10000,0x24030023);st32(0x10004,0x0000000C);boot(0x10000,{});
    write_byte(0x42); // Intentionally still dirty: snapshot must retain pending card data.
    check(save_state(snap.string()),"capture pending card and machine together");
    const auto bytes=read(snap);const auto info=state::inspect_file(bytes.data(),bytes.size());
    check(info.has_card()&&info.widescreen(),"file records card and display shape");
    write_byte(0x99);check(iop::sio2::flush_cards(true),"write newer card");
    check(read(card)[1]==0x99,"newer persisted card differs from the checkpoint");
    g_options.widescreen=false;g_cpu.pc=0x23450;
    check(load_state(bytes.data(),bytes.size()),"restore paired snapshot");
    check(read(card).front()==0x42&&read(card)[1]==0xFF&&g_options.widescreen,"restore pending card bytes and display shape");
    check(iop::sio2::card_checksum()==info.card,"restored card checksum matches metadata");
    auto damaged=bytes;damaged[10000]^=1;
    g_cpu.pc=0x34560;st32(0x9000,0xDEADBEEF);const auto before=read(card);
    check(!load_state(damaged.data(),damaged.size()),"reject damaged body");
    check(g_cpu.pc==0x34560&&ld32(0x9000)==0xDEADBEEF&&read(card)==before,"damage rejection leaves CPU, RAM and card intact");
    auto wrong=bytes;wrong[wrong.size()-16]^=1;auto crc=state::checksum(wrong.data(),wrong.size()-4);std::memcpy(wrong.data()+wrong.size()-4,&crc,4);
    check(!load_state(wrong.data(),wrong.size()),"reject different executable even with valid checksum");
    check(g_cpu.pc==0x34560&&read(card)==before,"game mismatch rejected before mutation");
    check(!load_state(bytes.data(),bytes.size()-20),"reject truncation before mutation");
    check(g_cpu.pc==0x34560&&read(card)==before,"truncation preserves current machine/card");
    write_byte(0x77);check(iop::sio2::flush_cards(true),"persist current card before failure checks");
    const auto current=read(card);const auto current_crc=iop::sio2::card_checksum();
    auto inconsistent=bytes;inconsistent[inconsistent.size()-8]&=~1u;
    crc=state::checksum(inconsistent.data(),inconsistent.size()-4);std::memcpy(inconsistent.data()+inconsistent.size()-4,&crc,4);
    check(!load_state(inconsistent.data(),inconsistent.size()),"reject inconsistent card metadata");
    check(read(card)==current&&iop::sio2::card_checksum()==current_crc,"late parse/metadata failure cannot commit staged card data");
    fs::create_directory(dir/"blocked");g_options.memcard_path=(dir/"blocked").string();
    check(!load_state(bytes.data(),bytes.size()),"failed card replacement reports failed restore");
    g_options.memcard_path=card.string();iop::sio2::flush_cards(true);
    check(read(card)==current&&iop::sio2::card_checksum()==current_crc,"failed replacement restores prior device data and cannot flush the failed rollback later");
    if(failed)return 1;
    std::puts("Snapshot pairing, pending card restore, shape, corruption and game binding passed");
}
