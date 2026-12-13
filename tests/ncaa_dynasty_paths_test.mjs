// Optional integration check. Supply a private, aligned pre-bowl checkpoint
// and a C++ compiler. The native helper receives only a RAM slice over stdin.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {gunzipSync} from 'node:zlib';
import test from 'node:test';

const root=fileURLToPath(new URL('../',import.meta.url));
const load=file=>readFileSync(join(root,'web',file),'utf8');
const {football2026,alignDynasty,dynastyTables,dynastyPickSite,dynastySiteOrder,dynastySelection,dynastyTeamPath,dynastyRecords,restorePostseasonVenues,dynastyBowlNames}=
  Function(load('playoff.js')+'\n'+load('dynasty.js')+
    '\nreturn {football2026,alignDynasty,dynastyTables,dynastyPickSite,dynastySiteOrder,dynastySelection,dynastyTeamPath,dynastyRecords,restorePostseasonVenues,dynastyBowlNames}')();
const defaults=['Peach','Fiesta','Cotton','Rose','Orange','Sugar'];
const sites=r=>[4,6,7,5,8,9].map(i=>r.games[i].site);
function* draws(choices=defaults,step=0) {
  const k=[0,1,2,4][step];
  if (k===undefined) { yield choices; return; }
  for (const name of choices.slice(k,k===4?6:4))
    yield* draws(dynastyPickSite(choices,k,name),step+1);
}
test('earlier picks are protected and each route is unique',()=>{
  assert.equal(new Set([...draws()].map(v=>v.join())).size,48);
  for (const [k,name] of [[1,'Peach'],[3,'Rose'],[0,'Orange'],[4,'Cotton'],[0,'Unknown']])
    assert.throws(()=>dynastyPickSite(defaults,k,name),/available/);
  for (const bad of [defaults.slice(1),[...defaults.slice(0,5),'Orange'],defaults.slice().reverse(),Array(6)])
    assert.equal(dynastySiteOrder(bad),null);
});

const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
function storage() {
  const slots=new Map();
  return (value,key)=>{
    if (value!==undefined) slots.set(key,structuredClone(value));
    return slots.get(key);
  };
}
test('selection history is scoped to the card and played season and ignores damaged data',async()=>{
  const slot=storage();
  const field={rows:Array.from({length:12},(_,i)=>({id:i,rank:i+1,seed:i+1,record:'10–2'})),
    outside:[{rank:13},{rank:14}],displaced:[]};
  const report={field,selectionIdentity:'year 1, season A'};
  const load=(r=report,scope='card')=>dynastySelection(r,false,scope,slot,digest);
  assert.equal(await load(),null);
  await dynastySelection(report,true,'card',slot,digest);
  assert.deepEqual(await load(),field);
  assert.equal(await load(report,'other'),null);
  assert.equal(await load({...report,selectionIdentity:'year 1, season B'}),null);
  assert.equal(await dynastySelection(report,true,'card',slot,()=>''),null);
  const stored=await load();
  stored.rows[0].rank=99;
  assert.equal(await load(),null);
  assert.equal(field.rows[0].rank,1);
});

const input=process.env.NCAA_BOWL_STATE;
test('native round advancement with every 2026 bowl path', {skip:!input},async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dynasty-paths-'));
  try {
    const helper=join(dir,'advance');
    writeFileSync(helper+'.cpp',`
#include "ncaa_dynasty.hpp"
#include <cstdio>
static std::uint8_t ram[0x2000000];
int main() {
    auto *data = ram + 0x1dba000;
    constexpr unsigned size = 0x1e87000 - 0x1dba000;
    if (std::fread(data,1,size,stdin)!=size) return 1;
    ps2::ncaa::advance_playoff(ram);
    return std::fwrite(data,1,size,stdout)==size ? 0 : 2;
}
`);
    execFileSync(process.env.CXX||'c++',['-std=c++17','-Iruntime/src',helper+'.cpp','-o',helper],{cwd:root});
    const [plan,roster]=JSON.parse(execFileSync('python3',['-c',
      'import json;from ncaa_dynasty import dynasty_plan;from ncaa_conferences import season_guide;print(json.dumps([dynasty_plan(),season_guide()]))'],
      {cwd:join(root,'scripts'),maxBuffer:4<<20}));
    const file=readFileSync(input);
    const original=input.endsWith('.gz')?gunzipSync(file):file;
    const bytes=new Uint8Array(original);
    const rules=football2026(roster,'dynasty');
    const read=(ruleset=rules)=>{
      const report={};
      alignDynasty(bytes,plan,report,ruleset);
      return report;
    };
    const records=()=>dynastyRecords(bytes,plan,roster,rules);
    const pre=records();
    assert.equal(pre.postseason,undefined);
    assert.equal(pre.postseasonError,undefined);
    assert.equal(digest(bytes),digest(original));
    const first=read();
    assert.equal(pre.tenBid?.id,first.field.rows.find(t=>t.reason.startsWith('Big Ten ')).id);
    assert.ok(first.changed);
    const {BOWL,SCHD,SEAI,TEAM}=dynastyTables(bytes);
    const stock=dynastyTables(original).BOWL;
    const teamRows=new Map(Array.from({length:TEAM.count},(_,i)=>[TEAM(i,'TGID'),i]));
    const rows=Array.from({length:BOWL.count},(_,i)=>i);
    const stadiums=new Map(rows.map(i=>[dynastyBowlNames[stock(i,'BIDX')],stock(i,'SGID')]));
    const logos=new Map(rows.map(i=>[dynastyBowlNames[stock(i,'BIDX')],stock(i,'BLGO')]));
    const fields=new Map(rows.map(i=>[dynastyBowlNames[stock(i,'BIDX')],stock(i,'BMFD')]));
    function checkVenues(report) {
      const campus=new Map(report.games.slice(0,4).map(g=>[g.tag,g.home.id]));
      for (const i of rows) {
        const name=BOWL(i,'BNME'),id=campus.get(name.slice(0,3));
        const originalId=stock(i,'BIDX');
        const expected=id ? TEAM(teamRows.get(id),'SGID') :
          originalId>=32 ? stock(i,'SGID') : stadiums.get(name.replace(/^P\d{2} (?:QF|SF) - /,''));
        assert.equal(BOWL(i,'SGID'),expected,name);
        const logo=id ? 37 : originalId>=32 ? stock(i,'BLGO') :
          logos.get(name.replace(/^P\d{2} (?:QF|SF) - /,''));
        assert.equal(BOWL(i,'BLGO'),logo,name);
        const midfield=id ? TEAM(teamRows.get(id),'TMFL') : originalId>=32 ? stock(i,'BMFD') :
          fields.get(name.replace(/^P\d{2} (?:QF|SF) - /,''));
        assert.equal(BOWL(i,'BMFD'),midfield,name);
        for (const key of ['BIDX','UTID','SGNM','SEWN','GTOD','BPLO']) assert.equal(BOWL(i,key),stock(i,key));
      }
      for (const game of report.games.slice(0,4)) {
        assert.equal(game.host,game.home.id);
        assert.equal(dynastyTeamPath(report,game.home.id).games[0].venue,'Home');
        assert.equal(dynastyTeamPath(report,game.away.id).games[0].venue,'Away');
      }
    }
    checkVenues(first);
    bytes.set(original);
    const custom=rows.find(i=>BOWL(i,'BIDX')===17);
    BOWL(custom,'BMFD',66);
    read();
    for (const i of rows) assert.equal(BOWL(i,'BMFD'),i===custom?66:stock(i,'BMFD'));
    restorePostseasonVenues(BOWL,TEAM,teamRows);
    assert.equal(BOWL(custom,'BMFD'),66);
    bytes.set(original);
    BOWL(custom,'SGID',66);
    assert.ok(read().games.every(g=>!g.host));
    for (const i of rows) assert.equal(BOWL(i,'SGID'),i===custom?66:stock(i,'SGID'));
    const region=bytes.subarray(0x5b4+0x1dba000,0x5b4+0x1e87000);
    for (const choices of draws()) {
      bytes.set(original);
      const preview=read({...rules,sites:choices});
      checkVenues(preview);
      assert.deepEqual(sites(preview),choices);
      assert.deepEqual(preview.field,first.field);
      assert.deepEqual(preview.bowls,first.bowls);
      const participants=[...preview.field.rows,...preview.bowls.flatMap(g=>g.sides)];
      assert.equal(new Set(participants.map(t=>t.id)).size,56);
      for (const t of participants) {
        const {games}=dynastyTeamPath(preview,t.id);
        assert.equal(games.length,t.seed?(t.seed<=4?3:4):1);
        if (t.seed<=4) assert.equal(games[0].title,choices[t.seed-1]+' Bowl');
      }
      const slot=storage();
      await dynastySelection(preview,true,'local',slot,digest);
      const before=region.slice();
      const reopened=read();
      assert.equal(reopened.changed,false);
      assert.deepEqual(reopened.games,preview.games);
      assert.deepEqual(await dynastySelection(reopened,false,'local',slot,digest),preview.field);
      assert.deepEqual(region,before);
      for (const [week,start,end] of [[18,0,4],[19,4,8],[20,8,10],[21,10,11]]) {
        SEAI(0,'SEWN',week);
        const report=read();
        for (const game of report.games.slice(start,end)) {
          const b=Array.from({length:BOWL.count},(_,i)=>i).find(i=>BOWL(i,'BNME').startsWith(game.tag+' '));
          const row=Array.from({length:SCHD.count},(_,i)=>i).find(i=>SCHD(i,'SEWN')===week && SCHD(i,'SGNM')===BOWL(b,'SGNM'));
          assert.equal(SCHD(row,'GATG'),game.away.id);
          assert.equal(SCHD(row,'GHTG'),game.home.id);
          SCHD(row,'GASC',game.away.seed>game.home.seed?21:7);
          SCHD(row,'GHSC',14);
          SCHD(row,'GSTA',1);
          // Read the native state after each individual result, as a player
          // returning to the bracket before completing the other games would.
          region.set(execFileSync(helper,[],{input:region}));
          const partial=read();
          const winner=game.away.seed>game.home.seed?game.away:game.home;
          const loser=winner===game.away?game.home:game.away;
          assert.equal(dynastyTeamPath(partial,loser.id).games.at(-1).result,'Loss');
          if (week===21) continue;
          const next=dynastyTeamPath(partial,winner.id).games.find(g=>g.result==='Next' || g.result==='Waiting');
          const pending=partial.games.find(g=>g.tag===next.opponent.from);
          if (pending) {
            assert.equal(next.result,'Waiting');
            assert.deepEqual(next.contenders.map(t=>t.id),[pending.away.id,pending.home.id]);
            assert.ok(next.contenders.every(t=>t.id && t.id!==loser.id));
          } else {
            assert.equal(next.result,'Next');
            assert.ok(next.opponent.id && !next.contenders);
          }
        }
      }
      const final=read();
      const saved=region.slice();
      const snapshot=records();
      assert.deepEqual(region,saved);
      assert.deepEqual(snapshot.postseason,final);
      assert.deepEqual(snapshot.teams,pre.teams);
      assert.deepEqual(snapshot.tenBid,pre.tenBid);
      assert.deepEqual(dynastyTeamPath(final,final.champion).games.map(g=>g.result),Array(4).fill('Win'));
      assert.equal(final.champion,first.field.rows[11].id);
      assert.equal(final.completed,11);
      assert.deepEqual(await dynastySelection(final,false,'local',slot,digest),preview.field);
      assert.deepEqual(sites(final),choices);
      assert.deepEqual(final.bowls,first.bowls);
      checkVenues(final);
      restorePostseasonVenues(BOWL,TEAM,teamRows);
      for (const i of rows) for (const key of ['SGID','BLGO','BMFD'])
        assert.equal(BOWL(i,key),stock(i,key));
    }
  } finally { rmSync(dir,{recursive:true,force:true}); }
});
