import assert from 'node:assert/strict';
import test from 'node:test';
import {gunzipSync} from 'node:zlib';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';

const {rosterPositions,rosterPlayer,rosterIndex,lineupIndex,matchRosters,filterRoster,readStadiumGame}=Function(
  ['announcer','lineup'].map(name=>readFileSync(new URL('../web/'+name+'.js',import.meta.url),'utf8')).join('\n')+
  '\nreturn {rosterPositions,rosterPlayer,rosterIndex,lineupIndex,matchRosters,filterRoster,readStadiumGame}')();
const [plan,guide,source]=JSON.parse(execFileSync('python3',['-c',`
import json,csv
from ncaa_dynasty import dynasty_plan
from ncaa_conferences import season_guide
with open('ncaa_players_2026.csv') as f:
    rows=[[int(r['team']),int(r['position']),int(r['number']),r['first']+' '+r['last']] for r in csv.DictReader(f)]
print(json.dumps([dynasty_plan(),season_guide(),rows]))
`],{cwd:new URL('../scripts/',import.meta.url),maxBuffer:4*1024*1024}));
const schools=new Map(guide.map(s=>[s.id,{...s,fullNames:{...plan.legacyNames[s.id],...plan.fullNames[s.id]}}]));
const players=id=>plan.players[id].map(([pos,n,f,l])=>rosterPlayer(schools.get(id),pos,n,f+' '+l));

test('opening roster restores each full spelling within its team, position and jersey',()=>{
  assert.equal(Object.keys(plan.players).length,120);
  const all=Object.keys(plan.players).flatMap(id=>players(+id).map(p=>[+id,p.pos,p.number,p.full]));
  assert.equal(all.length,8156);
  assert.deepEqual(all.sort(),source.sort());
  assert.equal(Object.values(plan.fullNames).flatMap(Object.keys).length,178);
});

test('legacy names expand only on a matching school, position, number and label',()=>{
  for (const [id,keys] of Object.entries(plan.legacyNames)) {
    const school=schools.get(+id);
    for (const [key,full] of Object.entries(keys)) {
      const [pos,num,short]=key.split('|');
      assert.equal(rosterPlayer(school,+pos,+num,short).full,full);
      assert.equal(rosterPlayer(school,+pos,(+num+1)%100,short).full,short);
      assert.equal(rosterPlayer(school,+pos,+num,'Custom Player').full,'Custom Player');
    }
  }
});

test('the guide covers all 68 slots and distinguishes reserves from named players',()=>{
  const guideTeams=new Map([...schools].map(([id,t])=>[id,{...t,reserves:plan.reserves[id]}]));
  const index=rosterIndex(guideTeams,plan.players);
  assert.equal(index.length,8160);
  for (const id of Object.keys(plan.players)) assert.equal(index.filter(p=>p.team.id===+id).length,68);
  const find=(query,unit='all')=>filterRoster(index,unit,query);
  assert.equal(find('','unnamed').length,4);
  assert.equal(find('Nevada #11').length,3);
  assert.equal(find('FIU #34').length,2);
  for (const q of ['FIU MLB #34','Nevada QB #11','Fresno State ROLB #32','Louisville HB #4']) {
    const matches=find(q);
    assert.equal(matches.length,1,q);
    assert.ok(matches[0].reserve);
    assert.equal(matches[0].full,'');
    assert.deepEqual(find(q,'unnamed'),matches);
    assert.deepEqual(find(q,'short'),[]);
  }
});

test('every opening player is reachable by school, position and number',()=>{
  const index=rosterIndex(schools,plan.players);
  for (const p of index) {
    const query=p.team.name+' '+rosterPositions[p.pos]+' #'+p.number;
    const matches=filterRoster(index,'all',query);
    assert.ok(matches.includes(p),query);
    assert.ok(matches.every(q=>q.team===p.team && q.pos===p.pos && q.number===p.number),query);
  }
});

test('all-school searches preserve school, spelling and unit for each opening player',()=>{
  const index=rosterIndex(schools,plan.players);
  assert.equal(index.length,8156);
  assert.deepEqual(index.map(p=>[p.team.id,p.pos,p.number,p.full]).sort(),source.slice().sort());
  const find=(query,unit='all')=>filterRoster(index,unit,query);
  assert.equal(find('','short').length,178);
  const initials=index.filter(p=>/^[A-Z]\. /.test(p.short));
  assert.ok(initials.length>=50);
  for (const p of initials) {
    const matches=find(p.short);
    assert.ok(matches.includes(p),p.short);
    assert.ok(matches.every(q=>q.short.startsWith(p.short.slice(0,2))),p.short);
  }
  assert.equal(find('USF QB #3')[0].full,'Michael Van Buren Jr.');
  assert.equal(find('USF QB #3')[0].short,'Michael Van Buren');
  assert.equal(find('LSU WR#2')[0].full,"Tre' Brown");
  assert.equal(find('Cal SS 28')[0].full,"Tre' Harrison");
  assert.equal(find('Andre Otto','short')[0].full,'André Otto');
  assert.equal(find('Jon Jon Stevens Jr.')[0].short,'Jon Jon Stevens Jr.');
  assert.deepEqual(find('Florida State #65'),index.filter(p=>p.team.name==='Florida State' && p.number===65).sort((a,b)=>a.pos-b.pos));
  assert.ok(find('USF QB').every(p=>p.team.id===144 && p.pos===0));
  assert.equal(find('Sam Leavitt')[0].team.name,'LSU');
  assert.equal(find('Trace Johnson')[0].team.name,'Tulane');
  assert.equal(find('Trey’Dez Gréen')[0].team.name,'LSU');
  assert.equal(find('C-Williams','short').find(p=>p.team.id===3).full,'Ryan Coleman-Williams');
  assert.deepEqual(find('C-Williams').map(p=>p.full),['Ryan Coleman-Williams']);
  assert.ok(find('McWilliams').every(p=>p.full.includes('McWilliams')));
  assert.deepEqual(find('Sam Leavitt','defense'),[]);
  assert.equal(find('#10').length,index.filter(p=>p.number===10).length);
  assert.equal(find('QB').length,index.filter(p=>p.pos===0).length);
});

test('search distinguishes duplicate numbers and short position codes',()=>{
  const rows=players(3);
  const [ryan]=filterRoster(rows,'short','coleman');
  assert.equal(ryan.full,'Ryan Coleman-Williams');
  assert.equal(ryan.short,'Ryan C-Williams');
  assert.deepEqual(filterRoster(rows,'offense','#1'),[ryan]);
  assert.deepEqual(filterRoster(rows,'all','C-Williams'),[ryan]);
  for (const [q,pos] of [['C',7],['k',19],['qb',0]]) {
    assert.deepEqual(filterRoster(rows,'all',q),rows.filter(p=>p.pos===pos).sort((a,b)=>a.number-b.number));
  }
  assert.equal(rosterPlayer(schools.get(3),16,1,ryan.short).full,ryan.short);
  assert.equal(rosterPlayer(schools.get(3),3,1,'Other Williams').full,'Other Williams');
});

const path=process.env.NCAA_MATCH_STATE;
test('older Oregon and LSU save, edited names and malformed player rows',{skip:!path},()=>{
  const start=0x5b4+0x1db0000;
  const bytes=readFileSync(path).subarray(start,start+0x27000);
  const before=Buffer.from(bytes);
  const sides=matchRosters(bytes,schools);
  assert.deepEqual(sides.map(s=>s.school.name),['Oregon','LSU']);
  assert.ok(sides.every(s=>s.players.length===68 && s.players.every(p=>!p.full)));
  const legacy=filterRoster(sides[1].players,'all','QB #9');
  assert.equal(legacy.length,1);
  assert.equal(legacy[0].full,'');
  assert.deepEqual(bytes,before);
  const qb=readStadiumGame(bytes,schools).visitor;
  const away=bytes.readUInt16LE(0x10680+14);
  for(let i=0;i<136;i++){
    const p=0x24120+i*64;
    if(Math.floor(bytes.readUInt16LE(p)/70)!==away || bytes[p+49]>>1!==qb.number || (bytes[p+59]&31)!==0) continue;
    bytes.fill(0,p+10,p+33);
    bytes.write('Adam',p+10);
    bytes.write('B-Jones',p+20);
  }
  const name=()=>readStadiumGame(bytes,schools).visitor.player;
  assert.equal(name(),'Adam B-Jones');
  schools.get(qb.id).fullNames={['0|'+qb.number+'|Adam B-Jones']:'Adam Baker-Jones'};
  assert.equal(name(),'Adam Baker-Jones');
  assert.equal(filterRoster(matchRosters(bytes,schools)[0].players,'short','Baker')[0].full,name());
  bytes[0x24120+59]=31;
  assert.deepEqual(matchRosters(bytes,schools),[]);
  before.copy(bytes);
  bytes.writeUInt16LE(bytes.readUInt16LE(0x24120),0x24120+64);
  assert.deepEqual(matchRosters(bytes,schools),[]);
});

// Optional private 0x27000-byte match database snapshot taken during a
// fresh 2026 Play Now game between two schools with full opening rosters.
const active=process.env.NCAA_OPENING_MATCH_DB;
test('both live lineups match opening data independent of game row order',{skip:!active},()=>{
  const bytes=readFileSync(active);
  const before=Buffer.from(bytes);
  const sides=matchRosters(bytes,schools);
  assert.equal(sides.length,2);
  const game=readStadiumGame(bytes,schools);
  for(const [i,side] of sides.entries()){
    const expected=players(side.school.id);
    assert.equal(expected.length,68);
    assert.deepEqual(filterRoster(side.players,'all',''),filterRoster(expected,'all',''));
    const qb=i===0?game.visitor:game.host;
    assert.equal(expected.find(p=>p.pos===0 && p.number===qb.number)?.full,qb.player);
  }
  assert.deepEqual(bytes,before);
});

// Replay the opening roster through the live Play Now layout in memory.
// Preserve the captured row IDs and depth chart, including the two QB slots.
test('all 120 schools round-trip through the live player fields',{skip:!active},()=>{
  const b=readFileSync(active);
  const match=readStadiumGame(b,schools);
  const visitor=b.readUInt16LE(0x10680+14);
  const sides=[visitor,1-visitor];
  const qbRows=sides.map((side,i)=>{
    const starter=i===0?match.visitor:match.host;
    for(let row=0x24120;row<0x24120+136*64;row+=64){
      if(Math.floor(b.readUInt16LE(row)/70)===side && (b[row+59]&31)===0 &&
         b[row+49]>>1===starter.number) return row;
    }
    assert.fail('Missing captured quarterback');
  });
  const expected=new Map(source.map(([id,pos,n,name])=>[[id,pos,n].join('|'),name]));
  const ids=Object.keys(plan.players).map(Number);
  let reserves=0;
  for(let k=0;k<ids.length;k+=2){
    const pair=ids.slice(k,k+2);
    for(const [i,id] of pair.entries()){
      const side=sides[i];
      const school=0x14a50+104*side+90;
      b.writeUInt32LE(((b.readUInt32LE(school)&~(511<<9))|(id<<9))>>>0,school);
      const slots=[...plan.players[id],...(plan.reserves[id]||[])];
      const starter=slots.splice(slots.findIndex(p=>p[0]===0),1)[0];
      assert.equal(starter[0],0);
      for(let row=0x24120;row<0x24120+136*64;row+=64){
        if(Math.floor(b.readUInt16LE(row)/70)!==side) continue;
        const [pos,num,first='',last='']=row===qbRows[i]?starter:slots.pop();
        b.fill(0,row+10,row+33);
        b.write(first,row+10,9,'ascii');
        b.write(last,row+20,12,'ascii');
        b[row+49]=(num<<1)|(b[row+49]&1);
        b[row+59]=(b[row+59]&224)|pos;
      }
      assert.equal(slots.length,0);
    }
    const game=readStadiumGame(b,schools);
    const result=matchRosters(b,schools);
    assert.deepEqual(result.map(t=>t.school.id),pair);
    for(const [i,team] of result.entries()){
      const qb=i===0?game.visitor:game.host;
      assert.equal(qb.player,expected.get([pair[i],0,qb.number].join('|')));
      for(const p of team.players){
        const key=[pair[i],p.pos,p.number].join('|');
        if(expected.has(key)){
          assert.equal(p.full,expected.get(key),key);
          expected.delete(key);
        } else {
          assert.ok(plan.reserves[pair[i]]?.some(([pos,n])=>pos===p.pos && n===p.number));
          assert.equal(p.full,'');
          reserves++;
        }
      }
    }
  }
  assert.equal(expected.size,0);
  assert.equal(reserves,4);
});

// A match saved before the initial-only change keeps its original short
// labels. Check those exact labels as well as the expanded identities.
const legacy=process.env.NCAA_LEGACY_MATCH_DB;
test('saved match retains previous spellings and full names',{skip:!legacy},()=>{
  const bytes=readFileSync(legacy);
  const before=Buffer.from(bytes);
  const sides=matchRosters(bytes,schools);
  assert.equal(sides.length,2);
  let differences=0;
  for (const {school,players:live} of sides) {
    const previous=Object.entries(plan.legacyNames[school.id] || {});
    const expected=players(school.id).map(p=>{
      const old=previous.find(([key,full])=>full===p.full && key.startsWith(p.pos+'|'+p.number+'|'));
      if (!old) return p;
      differences++;
      return {...p,short:old[0].split('|')[2]};
    });
    assert.deepEqual(filterRoster(live,'all',''),filterRoster(expected,'all',''));
  }
  assert.ok(differences>0);
  assert.deepEqual(bytes,before);
});

test('roster lookup combines school, name, role and jersey without changing game labels',()=>{
  const index=rosterIndex(schools,plan.players);
  const find=(q,group='all')=>filterRoster(index,group,q);
  for (const key of ['USF','usf','U.S.F.']) {
    assert.equal(find(key).length,68);
    assert.ok(find(key).every(p=>p.team.name==='USF'));
  }
  assert.ok(find('Washington').some(p=>p.full.endsWith(' Washington')));
  const qb=find('USF QB #3');
  for(const q of ['USF Van Buren','USF Michael Van Buren Jr.','USF QB Van Buren #3','USF Van Buren#3'])
    assert.deepEqual(find(q),qb,q);
  assert.deepEqual(find('USF Van Buren','short'),qb);
  assert.deepEqual(find('USF Van Buren','defense'),[]);
  assert.deepEqual(find('USF WR Van Buren'),[]);
  assert.deepEqual(find('USF Van Buren #92'),[]);
  assert.deepEqual(find('Florida State Andre Otto'),find('Andre Otto'));
  assert.equal(find('Florida State').length,68);
  assert.deepEqual(find('LSU WR Brown #2'),find('LSU WR #2'));
  assert.deepEqual(filterRoster(players(144),'all','Van Buren #3').map(p=>p.full),qb.map(p=>p.full));
});

test('two-team search keeps saved edits and unnamed players isolated from opening rosters',()=>{
  const saved=[
    {school:schools.get(21),players:[{pos:0,number:2,short:'',full:''}]},
    {school:schools.get(45),players:[{pos:0,number:2,short:'Ed Smith',full:'Ed Smith'}]}
  ];
  const both=lineupIndex(saved);
  const find=(q,unit='all')=>filterRoster(both,unit,q);
  assert.equal(find('#2').length,2);
  assert.equal(find('Clemson QB #2','unnamed')[0].player,saved[0].players[0]);
  assert.equal(find('LSU Smith #2')[0].player,saved[1].players[0]);
  assert.deepEqual(find('Reynolds'),[]);
  assert.deepEqual(find('USF QB'),[]);
  assert.deepEqual(find('LSU','unnamed'),[]);
});

test('school aliases work with position, number and surname searches',()=>{
  const teams=[{id:53,name:'Middle Tennessee',aliases:['Mid Tenn State','MTSU']},
               {id:91,name:'Tennessee'}];
  const index=rosterIndex(teams,{53:[[0,7,'Joe','Smith']],91:[[0,7,'Jim','Smith']]});
  for (const q of ['Mid Tenn State QB #7','MTSU Smith','Middle Tennessee #7','MTSU QB Smith'])
    assert.deepEqual(filterRoster(index,'all',q).map(p=>p.team.id),[53],q);
});

// Private snapshots from the US game's live database window. The stock
// careers use position labels. Do not infer opening names from a jersey.
function loadMatch(path){
  const bytes=readFileSync(path);
  return path.endsWith('.gz')?gunzipSync(bytes):bytes;
}
const dynastyMatch=process.env.NCAA_DYNASTY_MATCH_DB;
test('Dynasty reads both clubs, saved names, quarter and score without editing RAM',
  {skip:!dynastyMatch},()=>{
    const b=loadMatch(dynastyMatch),before=Buffer.from(b);
    const read=()=>readStadiumGame(b,schools);
    const game=read();
    assert.ok(game.dynasty);
    const [away,home,awayQB,homeQB,row]=game.visitor.id===62
      ? [62,45,13,9,104]  // North Carolina at LSU
      : [37,76,12,12,105]; // Iowa at Penn State
    assert.deepEqual([game.visitor.id,game.host.id,game.quarter],[away,home,1]);
    assert.deepEqual([game.visitor.number,game.host.number],[awayQB,homeQB]);
    assert.deepEqual([game.visitor.player,game.host.player],['','']);
    const sides=matchRosters(b,schools,true);
    assert.deepEqual(sides.map(s=>[s.school.id,s.players.length]),[[away,68],[home,68]]);
    assert.ok(sides.every(s=>s.dynasty && s.players.every(p=>!p.full)));
    assert.deepEqual(b,before);
    const qb=0x1bb8f0+row*68;
    b.write('Test\0',qb+10);
    b.write('Player\0',qb+20);
    b[0x1e5e0+28]=14;
    b[0x1e5e0+29]=10;
    b[0x1e5e0+43]=3<<5;
    assert.equal(read().visitor.player,'Test Player');
    assert.equal(read().host.player,'');
    assert.deepEqual([read().quarter,read().awayScore,read().homeScore],[3,14,10]);
    assert.ok(matchRosters(b,schools,true)[0].players.some(p=>p.surname==='Player' && p.full==='Test Player'));
    assert.equal(readStadiumGame(b.subarray(0,0x1bdeff),schools),null);
    for (const p of [0x1e35c,0x1d9ac,0x1bb42c,0xd6e4c]) {
      b[p+48]^=1;
      assert.equal(read(),null);
      b[p+48]^=1;
    }
    b.writeUInt16LE(100,qb);
    assert.deepEqual(matchRosters(b,schools),[]);
  });

// Clemson at LSU after applying the packaged Year 1 plan to a copy of
// the same Week 1 save. Check both the game labels and expanded names.
const alignedMatch=process.env.NCAA_DYNASTY_ALIGNED_DB;
test('aligned Dynasty keeps every opening name, position and jersey in the live lineup',
  {skip:!alignedMatch},()=>{
    const b=loadMatch(alignedMatch),before=Buffer.from(b);
    const game=readStadiumGame(b,schools);
    assert.ok(game.dynasty);
    assert.deepEqual([game.visitor.id,game.host.id,game.quarter],[21,45,1]);
    const sides=matchRosters(b,schools);
    assert.deepEqual(sides.map(t=>t.school.id),[21,45]);
    for(const [i,side] of sides.entries()){
      const expected=players(side.school.id);
      assert.ok(side.dynasty);
      assert.equal(side.players.length,68);
      assert.deepEqual(filterRoster(side.players,'all',''),filterRoster(expected,'all',''));
      const qb=i===0?game.visitor:game.host;
      assert.ok(qb.player);
      assert.equal(expected.find(p=>p.pos===0 && p.number===qb.number)?.full,qb.player);
    }
    assert.deepEqual(b,before);
  });
