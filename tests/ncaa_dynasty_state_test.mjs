// Run with one or more local, private .state[.gz] test checkpoints.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {gunzipSync} from 'node:zlib';

const {alignDynasty:align,dynastyWeeks,dynastyTables,scheduleFingerprint,dynastyRecords} = Function(readFileSync(new URL('../web/dynasty.js',import.meta.url),'utf8')+
  '\nreturn {alignDynasty,dynastyWeeks,dynastyTables,scheduleFingerprint,dynastyRecords}')();
const plan = JSON.parse(execFileSync('python3',['-c',
  'import json; from ncaa_dynasty import dynasty_plan; print(json.dumps(dynasty_plan()))'],
  {cwd:new URL('../scripts/',import.meta.url)}));
const roster = JSON.parse(execFileSync('python3',['-c',
  'import json; from ncaa_conferences import season_guide; print(json.dumps(season_guide()))'],
  {cwd:new URL('../scripts/',import.meta.url)}));
const files = process.argv.slice(2);
assert.throws(()=>align(new Uint8Array(100),plan),/Unsupported/);
for (const path of files) {
  const file=readFileSync(path);
  const input=new Uint8Array(path.endsWith('.gz') ? gunzipSync(file) : file);
  if (path.includes('reject-')) {
    const copy=input.slice();
    assert.throws(()=>align(copy,plan));
    assert.ok(Buffer.from(input).equals(Buffer.from(copy)));
    continue;
  }
  const report={};
  const result=align(input.slice(),plan,report);
  const snapshot=dynastyRecords(result,plan,roster);
  assert.equal(snapshot.year,report.year);
  assert.equal(snapshot.teams.length,120);
  assert.equal(snapshot.teams.filter(t=>t.league==='Big Ten').length,18);
  assert.ok(snapshot.teams.every(t=>t.games.length===12 && !t.w && !t.l));
  assert.equal(snapshot.championships.size,0);
  const calendar=snapshot.teams.flatMap(t=>t.games.filter(g=>g.home));
  assert.equal(calendar.filter(g=>g.published!==undefined).length,report.year===1?763:0);
  if (report.year===1) {
    assert.equal(calendar.filter(g=>g.published===0).length,83);
    assert.equal(calendar.filter(g=>g.neutral).length,11);
    const legacy=dynastyRecords(result,{...plan,openingWeeks:undefined},roster);
    assert.ok(legacy.teams.every(t=>t.games.every(g=>g.published===undefined)));
  }
  const schedule=dynastyTables(result).SCHD;
  if (report.year===1) {
    const rivalry=Array.from({length:schedule.count},(_,i)=>i).find(i=>schedule(i,'SEWN')===14);
    assert.equal(schedule(rivalry,'GATG'),57);
    assert.equal(schedule(rivalry,'GHTG'),8);
    schedule(rivalry,'GSTA',2);
    schedule(rivalry,'GASC',17);
    const played=dynastyRecords(result,plan,roster);
    for (const id of [8,57]) {
      const team=played.teams.find(t=>t.id===id);
      assert.equal(team.w,id===57?1:0);
      assert.equal(team.l,id===8?1:0);
      assert.equal(team.cw+team.cl,0);
      assert.equal(team.games.at(-1).conference,false);
    }
    schedule(rivalry,'GSTA',0);
    schedule(rivalry,'GASC',0);
  }
  const titles=Array.from({length:schedule.count},(_,i)=>i).filter(i=>schedule(i,'SEWN')===15);
  assert.equal(titles.length,5);
  const game=titles[0];
  const originalGame=['GATG','GHTG','GSTA','GASC','GHSC'].map(key=>[key,schedule(game,key)]);
  schedule(game,'GATG',71);
  schedule(game,'GHTG',3);
  const records=()=>dynastyRecords(result,plan,roster);
  assert.equal(records().championships.get('SEC').completed,false);
  schedule(game,'GSTA',2);
  schedule(game,'GASC',21);
  schedule(game,'GHSC',23);
  const final=records();
  assert.deepEqual(final.championships.get('SEC'),{away:71,home:3,awayScore:21,homeScore:23,completed:true});
  assert.deepEqual(final.teams,snapshot.teams,'exclude the title game from regular-season totals');
  schedule(game,'GHTG',76);
  assert.equal(records().championships.size,0,'ignore mismatched conferences');
  for (const [key,value] of originalGame) schedule(game,key,value);
  assert.equal(scheduleFingerprint(dynastyTables(result)),report.fingerprint);
  const key=scheduleFingerprint(dynastyTables(input));
  assert.throws(()=>align(input.slice(),plan,{},null,key^2),/career changed/);
  const {TEAM,COCH}=dynastyTables(input);
  const updated=dynastyTables(result).TEAM;
  const teamRows=new Map(Array.from({length:TEAM.count},(_,i)=>[TEAM(i,'TGID'),i]));
  const labels=new Map([[50,'Miami (OH)'],[53,'Middle Tennessee'],[65,'ULM'],[86,'Louisiana'],
    [100,'UConn'],[213,'McNeese'],[215,'Nicholls'],[217,'Sam Houston'],[227,'UT Martin']]);
  const nicknames=new Map([[32,'Rainbow Warriors'],[230,'Panthers']]);
  if (report.year===1) assert.equal(report.teamLabels,11);
  for (const [id,i] of teamRows) {
    for (const key of ['TGID','TOID','TSNA']) assert.equal(updated(i,key),TEAM(i,key));
    assert.equal(updated(i,'TDNA'),labels.get(id) || TEAM(i,'TDNA'));
    assert.equal(updated(i,'TMNA'),nicknames.get(id) || TEAM(i,'TMNA'));
  }
  const assigned=Array.from({length:COCH.count},(_,i)=>i);
  const before=assigned.map(i=>[COCH(i,'TGID'),COCH(i,'CLFN'),COCH(i,'CLLN')]);
  const after=dynastyTables(result).COCH;
  for (const t of snapshot.teams) {
    if (t.openingCoach) {
      assert.ok(report.year>1 && t.coach.endsWith(' Coach'));
      assert.equal(t.openingCoach,plan.coaches[t.id].join(' '));
    }
  }
  if (report.year===1) {
    assert.equal(report.coaches,120);
    assert.equal(report.players,8156);
    const players=dynastyTables(result).PLAY;
    const original=dynastyTables(input).PLAY;
    const expected=new Set(Object.entries(plan.players).flatMap(([team,rows])=>rows.map(row=>[team,...row].join('|'))));
    const name=(i,tag,n)=>{
      let value='';
      for(let j=1;j<=n;j++) {
        const code=players(i,tag+String(j).padStart(2,'0'));
        if(!code) return value;
        value+=" abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-'. "[code];
      }
      assert.fail('Unterminated player name');
    };
    for(let i=0;i<players.count;i++) {
      for(const field of ['PGID','PPOS','POVR','PYER','PHGT','PWGT','PRSD'])
        assert.equal(players(i,field),original(i,field),field);
      if(!players(i,'PF01'))continue;
      const row=[Math.floor(players(i,'PGID')/70),players(i,'PPOS'),players(i,'PJEN'),name(i,'PF',10),name(i,'PL',13)];
      assert.ok(expected.delete(row.join('|')),row.join(' '));
    }
    assert.equal(expected.size,0);
    for (const t of snapshot.teams) assert.equal(t.coach,plan.coaches[t.id].join(' '));
    const custom=input.slice(), staff=dynastyTables(custom).COCH;
    const index=before.findIndex(([id])=>id===45);
    // An older aligned Year 1 save may still contain stock labels.
    // Use aligned team assignments for the legacy schedule read.
    const current=[after(index,'CLFN'),after(index,'CLLN')];
    after(index,'CLFN','');
    after(index,'CLLN',before[index][2]);
    const placeholder=records().teams.find(t=>t.id===45);
    assert.equal(placeholder.openingCoach,plan.coaches[45].join(' '));
    assert.equal(after(index,'CLLN'),before[index][2]);
    after(index,'CLFN',current[0]);
    after(index,'CLLN',current[1]);
    const protect=dynastyTables(custom).PLAY;
    protect(0,'PF01',40);
    staff(index,'CLFN','Custom');
    staff(index,'CLLN','Staff');
    const changed={};
    const edited=dynastyTables(custom).TEAM;
    edited(teamRows.get(53),'TDNA','Custom Campus');
    edited(teamRows.get(32),'TMNA','Custom Mascot');
    edited(teamRows.get(227),'TOID',222);
    align(custom,plan,changed);
    assert.equal(changed.teamLabels,8);
    assert.equal(edited(teamRows.get(53),'TDNA'),'Custom Campus');
    assert.equal(edited(teamRows.get(32),'TMNA'),'Custom Mascot');
    assert.equal(edited(teamRows.get(227),'TDNA'),'Tennessee-Martin');
    assert.equal(changed.coaches,119);
    assert.equal(dynastyRecords(custom,plan,roster).teams.find(t=>t.id===45).coach,'Custom Staff');
    assert.equal(changed.players,8156-plan.players[Math.floor(protect(0,'PGID')/70)].length);
    assert.equal(protect(0,'PF01'),40);
    assert.equal(protect(0,'PJEN'),original(0,'PJEN'));
    assert.equal(staff(index,'CLFN'),'Custom');
    assert.equal(staff(index,'CLLN'),'Staff');
  } else { assert.equal(report.coaches,undefined); assert.equal(report.players,undefined); }
  if (report.year>1) {
    for (const team of snapshot.teams) {
      const [,first,last]=before.find(([id])=>id===team.id);
      assert.equal(team.coach,[first,last].filter(Boolean).join(' '));
    }
  }
  for(const i of assigned) {
    assert.equal(after(i,'TGID'),before[i][0]);
    if(report.year>1 || !plan.membership[before[i][0]])
      assert.deepEqual([after(i,'CLFN'),after(i,'CLLN')],before[i].slice(1));
  }
  const aligned=Array.from({length:TEAM.count},(_,i)=>i).every(i=>{
    const membership=plan.membership[TEAM(i,'TGID')];
    return !membership || (TEAM(i,'CGID')===membership[0] && TEAM(i,'DGID')===membership[1]);
  });
  if (report.year===1 || !aligned) {
    assert.throws(()=>align(input.slice(),plan,{},null,key),/career changed/);
  } else {
    const auto=align(input.slice(),plan,{},null,key);
    assert.ok(Buffer.from(auto).equals(Buffer.from(result)));
    const repeat={};
    align(auto,plan,repeat,null,report.fingerprint);
    assert.ok(repeat.unchanged);
    assert.ok(Buffer.from(auto).equals(Buffer.from(result)));
  }
  assert.ok(!Buffer.from(input).equals(Buffer.from(result)));
  // Alignment cannot touch emulator metadata, video, disc or memory-card bytes.
  assert.ok(Buffer.from(input.subarray(0,0x5b4)).equals(Buffer.from(result.subarray(0,0x5b4))));
  assert.ok(Buffer.from(input.subarray(0x20005b4)).equals(Buffer.from(result.subarray(0x20005b4))));
  assert.throws(()=>align(result.slice(),plan),/original conference|already aligned/);
}
console.log('Dynasty checks passed for',files.length,'private checkpoints.');

const calendars=[
  [76,70,57,58,52,54,55,51,55,54,56,55,53,16,1],
  [45,70,61,58,55,55,55,57,55,56,56,50,48,42,3],
  [45,75,60,57,57,55,54,57,57,56,53,51,51,35,5],
];
for (const [year,sizes] of calendars.entries()) {
  const weeks=dynastyWeeks(plan,year,sizes);
  assert.deepEqual(weeks.map(g=>g.length),sizes);
  const pairs=new Set();
  for (const games of weeks) {
    assert.equal(new Set(games.flat()).size,2*games.length);
    for (const [a,h] of games) {
      const pair=[a,h].sort().join('-');
      assert.ok(!pairs.has(pair));
      pairs.add(pair);
    }
  }
  for (const t of Object.keys(plan.membership).map(Number)) {
    const games=weeks.flat().filter(g=>g.includes(t));
    assert.equal(games.length,12);
    const home=games.filter(g=>g[1]===t).length;
    if (!year && t===51) assert.equal(home,8);
    else assert.ok([6,7].includes(home));
  }
}
assert.throws(()=>dynastyWeeks(plan,2,Array(15).fill(2)));
