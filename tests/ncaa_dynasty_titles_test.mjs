// Optional private checkpoints supply real season data. Only detached copies
// have their championship rows reset to simulate the title-week hub.
import assert from 'node:assert/strict';
import test from 'node:test';
import fs from 'node:fs';
import zlib from 'node:zlib';
import {execFileSync} from 'node:child_process';
const {dynastyTitleChanges,applyDynastyTitles,dynastyTables,dynastyRecords,titleFinalists}=
  Function(fs.readFileSync(new URL('../web/dynasty.js',import.meta.url),'utf8')+
    ';return {dynastyTitleChanges,applyDynastyTitles,dynastyTables,dynastyRecords,titleFinalists}')();

test('title bids use league records and never break a tie by school name',()=>{
  const games=new Map(['SEC','Big 12','CUSA','MAC','ACC'].map(league=>[league,
    league==='SEC'?{away:4,home:1}:{completed:true}]));
  const SCHD=Object.assign((i,k)=>({SEWN:15,GATG:4,GHTG:1,GSTA:0})[k],{count:1});
  const teams=[9,8,8,7].map((cw,i)=>({id:i+1,name:'School '+i,league:'SEC',
    cw,cl:9-cw,w:10,l:2,games:[],slot:i}));
  let week=15;
  const read=()=>dynastyTitleChanges({SCHD,SEAI:(i,k)=>k==='SEWN'?week:0},teams,games);
  assert.deepEqual(read(),[]);
  teams[1].games.push({conference:true,slot:2,score:'L 14–21'});
  assert.equal(read()[0].away,3);
  teams[1].games[0].score='W 21–14';
  assert.equal(read()[0].away,2);
  teams[3].cw=8;teams[3].cl=1;
  assert.deepEqual(read(),[]);
  teams[3].cw=7;teams[3].cl=2;
  week=16;
  assert.deepEqual(read(),[]);
  week=15;
  games.get('SEC').homeScore=3;
  assert.deepEqual(read(),[]);
  games.get('SEC').homeScore=0;
  teams[2].w--;
  assert.deepEqual(read(),[]);
});

const files=(process.env.NCAA_TITLE_STATES||'').split(':').filter(Boolean);
for (const file of files) test('review, commit and recheck '+file,()=>{
  const [plan,roster]=JSON.parse(execFileSync('python3',['-B','-c',
    'import json;from ncaa_dynasty import dynasty_plan;from ncaa_conferences import season_guide;print(json.dumps([dynasty_plan(),season_guide()]))'],
    {cwd:new URL('../scripts/',import.meta.url),maxBuffer:4<<20}));
  const bytes=new Uint8Array(zlib.gunzipSync(fs.readFileSync(file)));
  const {SCHD,SEAI}=dynastyTables(bytes);
  const read=()=>dynastyRecords(bytes,plan,roster);
  assert.deepEqual(read().titleChanges,[]);
  SEAI(0,'SEWN',15);
  assert.deepEqual(read().titleChanges,[]);
  for(let i=0;i<SCHD.count;i++) if(SCHD(i,'SEWN')===15)
    for(const k of ['GSTA','GASC','GHSC']) SCHD(i,k,0);
  const before=bytes.slice(), snapshot=read();
  const review={year:snapshot.year,changes:snapshot.titleChanges};
  assert.ok(review.changes.length);
  assert.throws(()=>applyDynastyTitles(bytes,plan,roster,{...review,year:0}),/changed/);
  const edited=structuredClone(review);
  edited.changes[0].home=511;
  assert.throws(()=>applyDynastyTitles(bytes,plan,roster,edited),/changed/);
  assert.deepEqual(bytes,before);
  applyDynastyTitles(bytes,plan,roster,review);
  const after=read();
  assert.deepEqual(after.titleChanges,[]);
  assert.deepEqual(after.teams,snapshot.teams);
  for (const {index,league,away,home,prior} of review.changes) {
    assert.equal(after.championships.get(league).away,away);
    assert.equal(after.championships.get(league).home,home);
    SCHD(index,'GATG',prior[0]);
    SCHD(index,'GHTG',prior[1]);
  }
  assert.deepEqual(bytes,before,'only the reviewed team IDs can change');
});


function table(records) {
  const teams=records.map(([cw,cl],slot)=>({id:slot+1,slot,cw,cl,w:8,l:4,name:'School '+slot,games:[]}));
  function play(i,j,won,scored=won?28:14,conceded=won?14:28) {
    teams[i].games.push({conference:true,slot:j,scored,conceded,score:(won?'W ':'L ')+scored+'–'+conceded});
  }
  return {teams,play};
}

test('a three-way tie for first restarts for the second berth after a sweep',()=>{
  const {teams,play}=table([[2,1],[2,1],[2,1],[1,2]]);
  for(const [winner,loser] of [[2,0],[2,1],[0,1]]) {
    play(winner,loser,true);
    play(loser,winner,false);
  }
  for (const league of ['Big 12','SEC']) {
    const result=titleFinalists(teams,league);
    assert.deepEqual(result.pair.map(t=>t.slot),[2,0]);
    assert.equal(result.reason,'head-to-head');
    assert.equal(result.ordered,true);
  }
});

test('common opponents with equal standings use different SEC and Big 12 procedures',()=>{
  const {teams,play}=table([[3,0],[2,1],[2,1],[1,2],[1,2],[0,3]]);
  for(const [i,j,w] of [[1,3,true],[1,4,false],[2,3,false],[2,4,true],[3,4,false],[4,3,true],
    [1,5,true],[2,5,true]]) play(i,j,w);
  assert.equal(titleFinalists(teams,'Big 12'),null);
  const pick=titleFinalists(teams,'SEC');
  assert.equal(pick.pair[1],teams[2]);
  assert.equal(pick.reason,'highest common opponents');
  assert.match(pick.details[0],/Against School 4/);
});

test('Big 12 counts at most one lower-division win and never uses alphabetical order',()=>{
  const {teams,play}=table([[2,0],[1,1],[1,1],[0,2],[0,2]]);
  for(const i of [1,2]) {play(i,3,true); play(i,4,false);}
  teams[1].w=9;
  teams[1].games.push(...Array.from({length:2},()=>({score:'W 21–7',lowerDivision:true})));
  assert.equal(titleFinalists(teams,'Big 12'),null);
  teams[1].games.at(-1).lowerDivision=false;
  const pick=titleFinalists(teams,'Big 12');
  assert.equal(pick.pair[1],teams[1]);
  assert.equal(pick.reason,'season wins');
  teams[1].games.push(teams[1].games[0]);
  assert.equal(titleFinalists(teams,'Big 12'),null);
});

test('SEC margin caps scoring offense and leaves an undefined average unresolved',()=>{
  const {teams,play}=table([[2,0],[1,1],[1,1],[0,2],[0,2]]);
  for(const i of [1,2]) {
    play(i,3,true,i===1?63:40,10);
    play(i,4,false,14,i===1?35:28);
  }
  for(const t of teams.slice(3)) t.games=Array.from({length:12},()=>({scored:20,conceded:20}));
  const pick=titleFinalists(teams,'SEC');
  assert.equal(pick.pair[1],teams[2]);
  assert.equal(pick.reason,'relative scoring margin');
  teams[4].games.forEach(g=>g.scored=0);
  assert.equal(titleFinalists(teams,'SEC'),null);
});

test('ACC compares matching losses or wins across different schedule lengths',()=>{
  for (const records of [
    [[9,0],[8,1],[7,1],[6,3]],
    [[9,0],[7,1],[7,2],[6,3]]
  ]) {
    const {teams,play}=table(records);
    assert.equal(titleFinalists(teams,'ACC'),null);
    play(1,2,false); play(2,1,true);
    const pick=titleFinalists(teams,'ACC');
    assert.deepEqual(pick.pair,[teams[0],teams[2]]);
    assert.match(pick.details[0],/wins or losses/);
    assert.match(pick.details[1],/School 2 beat School 1/);
  }
});

test('ACC restarts from the highest remaining percentage after deciding first place',()=>{
  const {teams,play}=table([[8,1],[7,1],[7,2],[6,3]]);
  play(0,1,true);play(1,0,false);
  // The 7-2 team enters only after 8-1 wins the first spot.
  assert.equal(titleFinalists(teams,'ACC'),null);
  play(1,2,false);play(2,1,true);
  assert.deepEqual(titleFinalists(teams,'ACC').pair,[teams[0],teams[2]]);
  const other=table([[8,1],[7,1],[7,2],[6,3]]);
  other.play(1,0,true);other.play(0,1,false);
  assert.deepEqual(titleFinalists(other.teams,'ACC').pair,[other.teams[1],other.teams[0]]);
});

test('ACC incomplete ties remove a universal loser and preserve unresolved draws',()=>{
  const {teams,play}=table([[8,1],[8,1],[7,1],[5,4]]);
  for (const i of [0,1]) {play(i,2,true);play(2,i,false);}
  assert.deepEqual(titleFinalists(teams,'ACC').pair,teams.slice(0,2));
  const loop=table([[7,2],[7,2],[7,2],[3,6]]);
  for (const i of [0,1,2]) {
    loop.play(i,(i+1)%3,true);loop.play(i,(i+2)%3,false);
  }
  assert.equal(titleFinalists(loop.teams,'ACC'),null);
});

test('ACC title review replaces the division winner only with a resolved bid',()=>{
  const {teams,play}=table([[9,0],[8,1],[7,1],[5,4]]);
  teams.forEach(t=>t.league='ACC');
  const titles=new Map(['ACC','SEC','Big 12','MAC','CUSA'].map(league=>[league,
    league==='ACC'?{away:2,home:1}:{completed:true}]));
  const SCHD=Object.assign((i,k)=>({SEWN:15,GATG:2,GHTG:1,GSTA:0})[k],{count:1});
  const read=()=>dynastyTitleChanges({SCHD,SEAI:(i,k)=>k==='SEWN'?15:0},teams,titles);
  assert.deepEqual(read(),[]);
  play(1,2,false);play(2,1,true);
  assert.deepEqual(read().map(c=>[c.league,c.away,c.home]),[['ACC',3,1]]);
  titles.get('ACC').completed=true;
  assert.deepEqual(read(),[]);
});

test('ACC compares a shorter-schedule winner with the next tied team for the last spot',()=>{
  const {teams,play}=table([[9,0],[8,1],[7,1],[7,2],[4,5]]);
  play(2,1,true);play(1,2,false);
  assert.equal(titleFinalists(teams,'ACC'),null);
  play(2,3,false);play(3,2,true);
  assert.deepEqual(titleFinalists(teams,'ACC').pair,[teams[0],teams[3]]);
});
