// Exercise the native Dynasty table adapter with a synthetic bowl calendar.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';

const load=file=>readFileSync(new URL('../web/'+file,import.meta.url),'utf8');
const {football2026,dynastyPlayoff,bigTenBid,dynastyInvitations,dynastyTeamPath}=Function(load('playoff.js')+'\n'+load('dynasty.js')+
  '\nreturn {football2026,dynastyPlayoff,bigTenBid,dynastyInvitations,dynastyTeamPath}')();
const teams=Array.from({length:120},(_,i)=>({id:i+1,slot:i,name:'Team '+(i+1),level:'FBS'}));
const rules=football2026(teams,'dynasty');
const plan={membership:Object.fromEntries(teams.map(t=>[t.id,[1]]))};
function fixture() {
  const calendar=rules.bracket(rules.create('custom',teams.slice(0,12).map(t=>t.id)));
  const rows=Array.from({length:33},(_,i)=>({
    SEWN:i<4?18:i<8?19:i<10?20:i===10?21:17, SGNM:i,
    BNME:i<11?'P'+String(i+1).padStart(2,'0')+' QF - Example Bowl':'Other Bowl',
    GATG:calendar[i]?.away||8,GHTG:calendar[i]?.home||1,GSTA:0,GASC:0,GHSC:0,
  }));
  const table=entries=>Object.assign((i,k,v)=>{
    assert.equal(v,undefined,'Viewing the playoff must leave the save untouched');
    return entries[i][k];
  },{count:entries.length});
  const tables={TEAM:table(teams.map(t=>({TGID:t.id,CGID:1,TTYP:0}))),
    BOWL:table(rows),SCHD:table(rows),SEAI:table([{SEWN:18,SEYR:2}])};
  const read=()=>{
    const report={};
    dynastyPlayoff(tables,plan,rules,report);
    return report;
  };
  return {rows,read};
}
test('display keeps projected native teams out of unfinished rounds',()=>{
  const {read}=fixture(),r=read();
  assert.equal(r.year,3);
  assert.equal(r.completed,0);
  assert.equal(r.changed,false);
  assert.deepEqual(r.games[4].away,{from:'P01'});
  assert.equal(r.games[4].home.seed,1);
  assert.deepEqual(r.games[10].home,{from:'P10'});
  assert.equal(r.champion,null);
});
test('an upset and a shutout advance only the known winner',()=>{
  const {rows,read}=fixture();
  Object.assign(rows[0],{GSTA:1,GASC:17,GHSC:0});
  const r=read();
  assert.equal(r.completed,1);
  assert.equal(r.games[0].home.points,0);
  assert.equal(r.games[4].away.seed,9);
  assert.equal(r.field.rows[7].reason,"Out · P01");
  assert.equal(r.field.rows[8].reason,"Next · P05");
  assert.equal(r.games[4].away.points,undefined);
  assert.deepEqual(r.games[8].home,{from:'P05'});
});
test('a skipped round, tied final or duplicate label is rejected',()=>{
  const {rows,read}=fixture();
  Object.assign(rows[4],{GSTA:1,GASC:17,GHSC:0});
  assert.throws(read,/matchup and round/);
  rows[4].GSTA=0;
  rows[0].GSTA=1;
  assert.throws(read,/overtime/);
  rows[0].BNME=rows[1].BNME;
  assert.throws(read,/duplicate/);
});
test('the title follows actual results even when every lower seed wins',()=>{
  const {rows,read}=fixture();
  for(let i=0;i<11;i++){
    const {away,home}=read().games[i];
    Object.assign(rows[i],{GATG:away.id,GHTG:home.id,GSTA:1,GASC:away.seed>home.seed?21:7,GHSC:14});
  }
  const r=read();
  assert.equal(r.completed,11);
  assert.equal(r.champion,12);
  assert.equal(r.field.rows[11].reason,"Champion");
  assert.match(r.text,/Champion · Team 12/);
});

test('bowl labels follow the bracket when the native calendar moves',()=>{
  const draw=Function(load('dynasty.js')+';return dynastyDraw')();
  for (const moved of [false,true]) {
    const rows=Array.from({length:33},(_,i)=>({BIDX:i===32?37:i,SGNM:i,
      SEWN:i===32?21:[17,27,28].includes(i)?20:i<4 || (moved && i===12)?18:19}));
    const field=(i,k,v)=>v===undefined?rows[i][k]:rows[i][k]=v;
    const games=draw(rows.map(({SEWN},i)=>({i,b:i,week:SEWN})).reverse(),field,field,rules);
    assert.deepEqual(games.map(g=>g.week),[18,18,18,18,19,19,19,19,20,20,21]);
    assert.deepEqual(games.slice(4).map(g=>rows[g.b].BNME),[
      'P05 QF - Peach Bowl','P06 QF - Rose Bowl','P07 QF - Fiesta Bowl','P08 QF - Cotton Bowl',
      'P09 SF - Orange Bowl','P10 SF - Sugar Bowl','P11 NC - National Championship']);
    assert.equal(new Set(rows.map(r=>r.BNME.replace(/^P\d+ (QF|SF) - /,''))).size,33);
    assert.ok(rows.every(r=>r.BNME.length<46));
  }
});

test('other bowl scores use native results and preserve shutouts',()=>{
  const {rows,read}=fixture();
  assert.equal(read().bowls.length,22);
  assert.equal(read().bowls[0].sides[0].points,undefined);
  Object.assign(rows[11],{GSTA:1,GASC:0,GHSC:31});
  const game=read().bowls[0];
  assert.deepEqual(game.sides.map(s=>s.points),[0,31]);
  assert.equal(game.winner,rows[11].GHTG);
});

for (const tied of [false,true]) test(tied?'head-to-head puts the lower poll rank in the playoff':
  'selection explains the last bid and displaced invitations before committing',()=>{
  const roster=teams.map(t=>({...t,league:['ACC','ACC','SEC','SEC','Big 12','Big 12','MAC','MAC',
    'CUSA','CUSA'][t.id-1] || ((tied?[20,21,22,23]:[20,21]).includes(t.id)?'Big Ten':'SEC')}));
  const membership=Object.fromEntries(roster.map(t=>[t.id,[t.league==='Big Ten'?1:2]]));
  const bowls=Array.from({length:33},(_,i)=>({BIDX:i===32?37:i,SGNM:i,BNME:'Bowl',
    SEWN:i===32?21:[17,27,28].includes(i)?20:i<4?18:19}));
  const schedule=bowls.map((g,i)=>({...g,GATG:i*2+1,GHTG:i*2+2,GSTA:0}));
  for (const id of [1,3,5,7,9]) schedule.push({SEWN:15,GATG:id,GHTG:id+1,GASC:14,GHSC:0,GSTA:2});
  // Twelve distinct opponents per team. At the start of each week,
  // swap the designated Big Ten pairings in for two crossover games.
  const meetings=tied ? [[[21,20],[22,23]],[[20,22],[23,21]],[[20,23],[21,22]]] : [[[20,21]]];
  for (let week=0;week<12;week++) {
    const regular=(a,h)=>schedule.push({SEWN:week,GATG:a,GHTG:h,GASC:14,GHSC:0,GSTA:2});
    const paired=new Set();
    const opponent=id=>61+(id-1+week*5)%60;
    for (const [winner,loser] of meetings[week]||[]) {
      paired.add(winner);paired.add(loser);
      regular(winner,loser);
      regular(opponent(winner),opponent(loser));
    }
    for (let id=1;id<=60;id++) if (!paired.has(id)) regular(id,opponent(id));
  }
  const table=rows=>Object.assign((i,k,v)=>v===undefined?rows[i][k]:rows[i][k]=v,{count:rows.length});
  const tables={TEAM:table(roster.map(t=>({TGID:t.id,CGID:membership[t.id][0],TBRK:t.id,TTYP:0}))),
    SCHD:table(schedule),BOWL:table(bowls),SEAI:table([{SEWN:17,SEYR:0}])};
  const read=()=>{
    const report={};
    dynastyPlayoff(tables,{membership},football2026(roster,'dynasty'),report);
    return report.field;
  };
  function reject(row,patch,pattern) {
    const saved={...row};
    Object.assign(row,patch);
    const before=structuredClone({schedule,bowls});
    assert.throws(read,pattern);
    assert.deepEqual({schedule,bowls},before,'a rejected draw must not touch any invitations');
    for (const key of Object.keys(patch)) delete row[key];
    Object.assign(row,saved);
  }
  reject(schedule[33],{GHTG:3},/championship matchups/);
  reject(schedule[37],{GSTA:0},/Week 16.*final score/);
  reject(schedule[40],{GSTA:0},/Week 1.*final score/);
  reject(schedule[40],{GHSC:14},/Week 1.*final score/);
  reject(schedule[40],{GSTA:3},/Week 1.*final score/);
  reject(schedule[40],{GATG:511},/Week 1 schedule/);
  reject(schedule[40],{SEWN:1},/two games in Week 2/);
  reject(schedule[98],{GATG:schedule[38].GHTG,GHTG:schedule[38].GATG},/Duplicate regular-season/);
  reject(schedule[0],{GHSC:7},/before any bowls/);
  const poll=tables.TEAM;
  tables.TEAM=Object.assign((i,k)=>i===33 && k==='TBRK'?0:poll(i,k),{count:poll.count});
  assert.throws(read,/Incomplete Dynasty rankings/);
  tables.TEAM=poll;
  const field=read();
  assert.equal(field.rows[0].reason,'ACC champion');
  assert.equal(field.rows[6].reason,'Top of six leagues');
  assert.equal(field.rows[11].rank,tied?21:20);
  assert.equal(field.rows[11].reason,tied?'Big Ten 2–1 · head-to-head':'Big Ten 1–0');
  assert.deepEqual(field.outside.map(t=>t.rank),[12,13]);
  assert.equal(field.displaced.length,10);
  assert.equal(read().rows[11].rank,undefined);
});

test('Big Ten bid compares results before falling back to poll order',()=>{
  function choose(order,games) {
    const rows=new Map(order.map(id=>[id,new Map()]));
    for (const [winner,loser] of games) {
      rows.get(winner).set(loser,true);
      rows.get(loser).set(winner,false);
    }
    return bigTenBid(order,rows);
  }
  assert.deepEqual(choose([4,2,1,3],[[2,1],[4,1],[3,2],[2,4],[4,3]]),
    {id:2,step:'head-to-head'});
  assert.deepEqual(choose([6,5,1,2,3,4],[[3,1],[1,5],[2,4],[5,2],[6,2],[6,3],[5,4],[4,6]]),
    {id:5,step:'common opponents'});
  assert.deepEqual(choose([2,4,3,5,1],[[2,1],[1,4],[5,1],[3,2],[2,5],[4,3],[4,5]]),
    {id:4,step:'highest common opponents'});
  assert.deepEqual(choose([5,2,3,4,1],[[2,1],[1,3],[2,4],[5,3],[5,4]]),
    {id:2,step:'opponent win %'});
  const equal=[[2,1],[4,1],[2,3],[4,3]];
  for (const order of [[4,2,3,1],[2,4,1,3]])
    assert.deepEqual(choose(order,equal),{id:order[0],step:'poll tiebreak'});
  // Three unbeaten contenders against the same field cannot be separated.
  assert.deepEqual(choose([3,2,1,4,5],[[1,4],[2,4],[3,4],[1,5],[2,5],[3,5]]),
    {id:3,step:'poll tiebreak'});
});

test('new bowl invitations use the published conference pairs and retain eligible schools',()=>{
  const teams=new Map(['SEC','SEC','Big Ten','ACC','Big 12','American'].map((league,i)=>[i+1,{league}]));
  const events=[
    {title:'Citrus Bowl',original:[1,2]},
    {title:'Military Bowl',original:[3,4]},
    {title:'Texas Bowl',original:[5,9]}
  ];
  const original=structuredClone(events);
  const eligible=[1,2,3,4,5,6];
  const draw=()=>dynastyInvitations(events,eligible,teams,[]);
  const pairs=draw();
  assert.deepEqual(pairs.map(pair=>pair.map(id=>teams.get(id).league).sort()),[
    ['Big Ten','SEC'],['ACC','American'],['Big 12','SEC']]);
  assert.deepEqual(pairs.flat().sort(),eligible);
  assert.deepEqual(draw(),pairs);
  assert.deepEqual(events,original);
  assert.throws(()=>dynastyInvitations(events,[1,2,3,4,5,5],teams,[]),/invitations/);
});

test('a prior matchup outweighs conference preferences, even with reversed home and road',()=>{
  const teams=new Map(['SEC','Big Ten','SEC','Big Ten'].map((league,i)=>[i+1,{league}]));
  const events=[{title:'Citrus Bowl',original:[1,2]},{title:'Music City Bowl',original:[3,4]}];
  const draw=results=>dynastyInvitations(events,[1,2,3,4],teams,results);
  assert.deepEqual(draw([]),[[1,2],[3,4]]);
  for (const opponents of [[1,2],[2,1]]) {
    const pairs=draw([[9,...opponents,2,30,7]]);
    assert.deepEqual(pairs.map(pair=>pair.sort().join()).sort(),['1,4','2,3']);
  }
});

test('team view follows unresolved feeders, byes, shutouts and elimination',()=>{
  const {read,rows}=fixture();
  const initial=read();
  assert.deepEqual(dynastyTeamPath(initial,9).games.map(g=>[g.tag,g.result,g.opponent.id||g.opponent.from]),[
    ['P01','Next',8],['P05','If advanced',1],['P09','If advanced','P06'],['P11','If advanced','P10']]);
  assert.deepEqual(dynastyTeamPath(initial,1).games.map(g=>g.tag),['P05','P09','P11']);
  Object.assign(rows[0],{GSTA:1,GASC:17,GHSC:0});
  const live=read();
  const loss=dynastyTeamPath(live,8).games;
  assert.equal(loss.length,1);
  assert.deepEqual([loss[0].result,loss[0].points,loss[0].opponent.points],['Loss',0,17]);
  assert.deepEqual(dynastyTeamPath(live,9).games.map(g=>g.result),['Win','Next','If advanced','If advanced']);
  live.bowls=[{title:'Example',week:17,sides:[{id:13,points:0},{id:14,points:21}],winner:14}];
  assert.equal(dynastyTeamPath(live,13).games[0].points,0);
  assert.equal(dynastyTeamPath(live,14).games[0].result,'Win');
  assert.equal(dynastyTeamPath(live,15),null);
});

test('waiting teams see real contenders until both sides of their game are confirmed',()=>{
  const {rows,read}=fixture();
  const path=id=>dynastyTeamPath(read(),id).games;
  const finish=(i,a,h)=>{
    const {away,home}=read().games[i];
    Object.assign(rows[i],{GATG:away.id,GHTG:home.id,GSTA:1,GASC:a,GHSC:h});
  };
  const bye=path(1)[0];
  assert.equal(bye.result,'Waiting');
  assert.deepEqual(bye.contenders.map(t=>t.seed),[9,8]);
  assert.equal(read().field.rows[0].reason,'Bye · P05');
  finish(0,17,0);
  assert.equal(path(1)[0].result,'Next');
  assert.equal(path(1)[0].opponent.seed,9);
  assert.equal(path(1)[0].contenders,undefined);
  for(const i of [1,2,3]) finish(i,24,14);
  finish(4,0,7);
  const semi=path(1)[1];
  assert.equal(semi.result,'Waiting');
  assert.equal(semi.opponent.from,'P06');
  assert.deepEqual(semi.contenders.map(t=>t.seed),[12,4]);
  assert.equal(read().field.rows[0].reason,'Awaiting P06');
  finish(5,31,21);
  assert.equal(path(1)[1].opponent.seed,12);
  assert.equal(path(1)[1].result,'Next');
  assert.equal(path(4).at(-1).result,'Loss');
  for(const i of [6,7,8]) finish(i,0,7);
  assert.equal(path(1)[2].result,'Waiting');
  assert.deepEqual(path(1)[2].contenders.map(t=>t.seed),[3,2]);
  finish(9,14,7);
  assert.equal(path(1)[2].opponent.seed,3);
  assert.equal(path(1)[2].result,'Next');
  assert.equal(read().games[10].away.seed,1);
  finish(10,3,0);
  assert.equal(read().champion,1);
  assert.ok(path(1).every(game=>game.result==='Win' && !game.contenders));
});

test('postseason paths restore the selected matchup, page, round and focus',()=>{
  let focus, exits=0;
  class Node {
    constructor(tag) {this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.style={};}
    append(child) {this.children.push(child);}
    add(option) {this.append(option);}
    replaceChildren() {this.children=[];}
    setAttribute() {}
    focus() {focus=this;}
    querySelectorAll(selector) {
      assert.equal(selector,'button.bracket-side');
      return this.children.flatMap(c=>c.tagName==='BUTTON' && c.className.startsWith('bracket-side')?
        [c]:c.querySelectorAll(selector));
    }
  }
  const nodes=new Map();
  const get=id=>{
    if (!nodes.has(id)) nodes.set(id,new Node('div'));
    return nodes.get(id);
  };
  get('bracket-progress').firstElementChild=new Node('span');
  const menu={scrollTop:0};
  const render=Function('document','menu','Option',load('dynasty.js')+'\nreturn renderDynastyBracket')(
    {getElementById:get,createElement:tag=>new Node(tag)},menu,Node);
  const {read,rows}=fixture();
  Object.assign(rows[0],{GSTA:1,GASC:17,GHSC:0});
  const report=read();
  report.bowls=Array.from({length:22},(_,i)=>({title:'Bowl '+i,week:17,sides:teams.slice(12+2*i,14+2*i)}));
  const original=JSON.stringify(report);
  render(report,false,()=>exits++);
  const page=get('bowl-page'),back=get('bracket-back'),picker=get('postseason-school');
  const buttons=id=>get(id).querySelectorAll('button.bracket-side');
  assert.equal(buttons('bracket-rounds').length,13);
  const bracket=buttons('bracket-rounds');
  const cards=get('bracket-rounds').children.flatMap(round=>round.children[1].children)
    .filter(card=>card.dataset.game);
  const trace=()=>cards.filter(card=>card.dataset.path).map(card=>card.dataset.game);
  bracket[0].onfocus();
  assert.deepEqual(trace(),['P01','P05','P09','P11']);
  assert.deepEqual(cards.filter(c=>c.dataset.path).map(c=>
    c.children.slice(1).filter(r=>r.dataset.path).map(r=>r.dataset.path)),
    [['known'],['known'],['possible'],['possible']]);
  bracket[1].onpointerenter({pointerType:'mouse'});
  assert.deepEqual(trace(),['P01'],'the route stops at elimination');
  bracket[1].onpointerleave();
  assert.deepEqual(trace(),['P01','P05','P09','P11']);
  bracket[0].onblur();
  bracket[9].onpointerenter({pointerType:'touch'});
  assert.deepEqual(trace(),[]);
  bracket[9].onpointerenter({pointerType:'mouse'});
  assert.deepEqual(trace(),['P05','P09','P11'],'bye skips the first round');
  bracket[9].onpointercancel();
  assert.deepEqual(trace(),[]);

  for (const [value,list,index,id] of [['0','bracket-rounds',8,9],['3','bowl-games',11,56]]) {
    page.value=value;
    page.onchange();
    get('bracket-jump').value='1';
    menu.scrollTop=181;
    buttons(list)[index].onclick();
    assert.equal(page.value,'team');
    assert.equal(picker.value,String(id));
    assert.equal(focus,picker);
    picker.value='1';
    picker.onchange();
    back.onclick();
    assert.equal(page.value,value);
    assert.equal(get('bracket-jump').value,'1');
    assert.equal(focus,buttons(list)[index]);
    assert.equal(menu.scrollTop,181);
    assert.equal(exits,0);
  }
  back.onclick();
  assert.equal(exits,1);
  assert.equal(JSON.stringify(report),original);
});
