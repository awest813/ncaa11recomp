// Optional US checkpoint integration. Run from the repository root with
// NCAA_BOWL_STATE and NCAA_GEAR_DISC and the project Emscripten SDK.
import {execFileSync} from 'node:child_process';
import {readFileSync,openSync,readSync,closeSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import assert from 'node:assert/strict';
import test from 'node:test';
const {NCAA_BOWL_STATE:state,NCAA_GEAR_DISC:disc}=process.env;
test('campus paint preserves the home field and leaves team records unchanged',{skip:!state||!disc},()=>{
  const sdk=process.env.EMSDK_UPSTREAM||'tools/emsdk/upstream';
  const root=sdk+'/emscripten/cache/sysroot';
  const object=execFileSync(sdk+'/bin/clang++',['--target=wasm32-unknown-emscripten',
    '--sysroot='+root,'-isystem',root+'/include/compat','-std=c++20','-Iruntime/include','-Iruntime/src',
    '-O3','-fno-exceptions','-fno-rtti','-ffunction-sections','-fdata-sections','-x','c++','-','-c','-o','-'],
    {maxBuffer:40<<20,input:`#include "disc.cpp"

namespace ps2 { std::uint8_t g_ram[kRamSize]; }
namespace ps2::disc {
static std::uint8_t disk[16*2048], dest[16*2048];
static unsigned reads, fail;
extern "C" unsigned setup(unsigned n) {
    if (n==1) return (unsigned)disk;
    if (n==2) return (unsigned)dest;
    if (n==3) return reads;
    if (n==4) return ncaa::campus_paint(g_ram);
    g_size=2369945600ull;
    g_reader=[](std::uint64_t offset, void *out, std::size_t size) -> std::size_t {
        auto first=(58176-2)*kSector;
        if (++reads==fail || offset<first || offset+size>first+sizeof(disk)) return 0;
        std::memcpy(out,disk+offset-first,size);
        return size;
    };
    return (unsigned)g_ram;
}
extern "C" int fetch_sector(unsigned start, unsigned count, unsigned failure) {
    reads=0;
    fail=failure;
    return read(58176-2+start,count,dest+2048*start);
}
}
`});
  const wasm=execFileSync(sdk+'/bin/wasm-ld',['--no-entry','--export=__wasm_call_ctors','--export=setup',
    '--export=fetch_sector','--initial-memory=37748736','-o','-','/dev/stdin','-L'+root+'/lib/wasm32-emscripten',
    '-lc++-noexcept','-lc++abi-noexcept','-lc','-ldlmalloc','-lstandalonewasm','--allow-undefined'],
    {input:object,maxBuffer:8<<20});
  const fail=()=>{throw Error('unexpected import')};
  const {setup,fetch_sector,memory,__wasm_call_ctors}=new WebAssembly.Instance(new WebAssembly.Module(wasm),
    {env:{__trunctfdf2:fail},wasi_snapshot_preview1:{fd_write:fail,fd_close:fail,fd_seek:fail}}).exports;
  __wasm_call_ctors();
  const load=name=>readFileSync('web/'+name+'.js','utf8');
  const {football2026,alignDynasty,dynastyTables}=Function(load('playoff')+'\n'+load('dynasty')+
    '\nreturn {football2026,alignDynasty,dynastyTables}')();
  const [plan,guide]=JSON.parse(execFileSync('python3',['-B','-c',
    'import json;from ncaa_dynasty import dynasty_plan;from ncaa_conferences import season_guide;print(json.dumps([dynasty_plan(),season_guide()]))'],
    {cwd:'scripts',maxBuffer:4<<20}));
  const file=readFileSync(state);
  const bytes=new Uint8Array(state.endsWith('.gz')?gunzipSync(file):file);
  const first={};
  alignDynasty(bytes,plan,first,football2026(guide,'dynasty'));
  const {BOWL,SCHD,TEAM}=dynastyTables(bytes);
  const base=setup(0),header=setup(1)+4096,out=setup(2)+4096;
  const mem=Buffer.from(memory.buffer),image=Buffer.alloc(32768),raw=image.subarray(4096,28672);
  const fd=openSync(disc,'r');
  try { assert.equal(readSync(fd,image,0,image.length,58174*2048),image.length); }
  finally { closeSync(fd); }
  image.copy(mem,header-4096);
  const ram=mem.subarray(base,base+0x2000000);
  ram.set(bytes.subarray(0x5b4,0x20005b4))
  let game=ram.subarray(0x1dce5e0,0x1dce610)
  const t=id=>Array.from({length:TEAM.count},(_,i)=>i).find(i=>TEAM(i,'TGID')===id)
  for(const match of first.games.slice(0,4)){
   const b=Array.from({length:38},(_,i)=>i).find(i=>BOWL(i,'BNME').startsWith(match.tag))
   const home=match.home.id,away=match.away.id
   game.writeUInt16LE(away,14);game.writeUInt16LE(home,16)
   game[30]=BOWL(b,'SGID')
   game.writeUInt16LE(BOWL(b,'SGNM')<<5,42)
   ram[0x1e86050+15]=18
   // Layout of the two end-zone meshes and midfield at Reser Stadium.
   const addr=0x18de6f0
   const textures=[320,324,328,352]
   function fixture(base,name,id){
     ram.fill(0,base,base+384)
     ram.writeUInt32LE(0x464d53,base)
     ram.writeUInt32LE(0xb000604,base+4)
     ram.write(name,base+8)
     for(const [k,v] of [[36,104],[40,256],[44,292],[52,284],[296,320],[316,336],[348,368]])
       ram.writeUInt32LE(base+v,base+k)
     ram.writeUInt32LE(3,base+292)
     textures.forEach((off,i)=>ram.writeUInt32LE(id+i,base+off))
   }
   fixture(addr,'ezOREGST_1.smf',751)
   fixture(addr+384,'ezWASHIN_1.smf',755)
   fixture(addr+768,'mfOREGST.smf',759)
   const copy=Buffer.from(ram)
   const expected=Buffer.from(ram)
   for(const k of textures) expected.writeUInt32LE(ram.readUInt32LE(addr+k),addr+384+k)
   const check=(failure=0)=>{
     assert.equal(fetch_sector(2,8,failure),failure?0:1)
     assert.equal(setup(3),1)
     assert.ok(mem.subarray(out,out+16384).equals(failure?Buffer.alloc(16384):raw.subarray(0,16384)))
   }
   check(1)
   assert.ok(ram.equals(copy))
   for(const at of [0x1e86050+15,0x1dce5e0+14,0x1dce5e0+30,0x1dba3a0+b*60+7,0x1dba3a0+b*60,0x1dba3a0+b*60+57,
       addr,addr+36,addr+296,addr+384+324,addr+768+10]){
     ram[at]^=4
     check()
     ram[at]^=4
     assert.ok(ram.equals(copy),'unexpected edit with invalid field '+at)
   }
   check()
   check()
   assert.ok(ram.equals(expected))
  }
  const b=Array.from({length:38},(_,i)=>i).find(i=>BOWL(i,'BNME').startsWith('P01'))
  const number=BOWL(b,'SGNM')
  const schedule=Array.from({length:SCHD.count},(_,i)=>i).find(i=>SCHD(i,'SGNM')===number&&SCHD(i,'SEWN')===18)
  const slot=0x1dba3a0+b*60,gameRow=0x1e82c20+schedule*16
  const teams=Array.from({length:201},(_,i)=>i).filter(i=>!TEAM(i,'TTYP'))
  assert.equal(teams.length,120)

  const baseline=Buffer.from(ram)


  let total=0
  for(const a of teams) for(const h of teams){
   if(a===h)continue
   const home=TEAM(h,'TGID'),away=TEAM(a,'TGID')
   game.writeUInt16LE(away,14);game.writeUInt16LE(home,16)
   game[30]=TEAM(h,'SGID')
   game.writeUInt16LE(number<<5,42)
   ram[slot+4]=game[30]
   ram.writeUInt16LE(TEAM(h,'TMFL'),slot)
   ram.writeUInt16LE(away,gameRow+2);ram.writeUInt16LE(home,gameRow+4)
   assert.equal(setup(4),1,away+' at '+home)
   total++
  }
  assert.ok(ram.subarray(0x1ed7260,0x1ed7260+201*184).equals(baseline.subarray(0x1ed7260,0x1ed7260+201*184)))
  assert.ok(mem.subarray(header,header+24576).equals(raw))
  assert.equal(total,14280);
});
