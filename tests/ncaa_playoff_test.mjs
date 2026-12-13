import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import test from 'node:test';

const root = fileURLToPath(new URL('../',import.meta.url));
const guide = JSON.parse(execFileSync('python3',['-c',
  'import sys,json; sys.path.insert(0,"scripts"); from ncaa_conferences import season_guide; print(json.dumps(season_guide()))'
],{cwd:root}));
const source = readFileSync(root+'web/playoff.js','utf8');
const {create,bracket,standings,select,teams,field,fbs} =
  Function(source+'\nreturn football2026')()(guide,'test');
const final = ({away,home},a=14,h=21) => ({away,home,a,h,source:'manual'});

test('blocked storage can retry and a broken latest season leaves earlier saves accessible',async()=>{
  const element=()=>({
    children:[],options:[],hidden:true,classList:{add(){}},
    append(n){this.children.push(n);},add(option){this.options.push(option);},
    replaceChildren(){this.children=[];},setAttribute(){},focus(){},scrollIntoView(){}
  });
  const root=element(),status=element(),launch=element(),toggle=element();
  const nodes={'playoff':root,'playoff-status':status,'launch-playoff':launch,'playoff-toggle':toggle};
  const doc={getElementById:id=>nodes[id],createElement:element};
  const valid={...create('season',[]),id:'intact',revision:1,updated:1};
  const broken={...valid,id:'broken',updated:2,games:[]};
  const records=[broken,valid];
  let request,reads=0,closes=0;
  const storage={open(){return request={};}};
  const db={close(){closes++;},transaction(store,mode){
    assert.equal(store,'seasons');
    assert.equal(mode,undefined,'loading must not write');
    reads++;
    const tx={objectStore:()=>({getAll:()=>({result:structuredClone(records)})})};
    queueMicrotask(()=>tx.oncomplete());
    return tx;
  }};
  const mount=Function('document','indexedDB','Option',source+'\nreturn mountPlayoff')(
    doc,storage,class {constructor(text,id){this.text=text;this.value=id;}});
  mount(guide,'test',()=>{},()=>{});
  const settle=()=>new Promise(resolve=>setImmediate(resolve));
  launch.onclick();
  request.onblocked();
  await settle();
  assert.match(status.textContent,/Close other/);
  request.result=db;
  request.onsuccess();
  assert.equal(closes,1);
  assert.equal(reads,0);
  launch.onclick();
  request.result=db;
  request.onsuccess();
  await settle();
  assert.equal(root.children[1].value,'intact');
  assert.equal(root.children[1].options.length,1);
  assert.match(status.textContent,/Could not open 1 saved season\./);
  db.onversionchange();
  assert.equal(closes,2);
  records.pop();
  launch.onclick();
  request.result=db;
  request.onsuccess();
  await settle();
  assert.ok(root.children.some(child=>child.textContent==='Import season'));
  assert.equal(reads,2);
  assert.deepEqual(records,[broken]);
});
// Published 2026–27 bracket and bowl assignments.
// https://collegefootballplayoff.com/sports/2026/8/9/bracket-place-holder
test('published hosts, dates and bowl winners follow the 2026 bracket',()=>{
  const s = create();
  const expected = [
    ['Dec 18 · Campus','Indiana','BYU'],
    ['Dec 19 · Campus','Boise State','Texas'],
    ['Dec 19 · Campus','Texas Tech','Miami'],
    ['Dec 19 · Campus','Iowa','Tennessee'],
    ['Jan 1 · Peach','Indiana','Georgia'],
    ['Jan 1 · Rose','Texas','Wake Forest'],
    ['Dec 30 · Fiesta','Texas Tech','Utah'],
    ['Jan 1 · Cotton','Tennessee','Notre Dame'],
    ['Jan 14 · Orange','Texas','Georgia'],
    ['Jan 15 · Sugar','Tennessee','Utah'],
    ['Jan 25 · Las Vegas','Texas','Utah'],
  ];
  // A mixture of synthetic upsets and home wins identifies both feeders.
  for (const [i,row] of expected.entries()) {
    const g=bracket(s)[i];
    assert.deepEqual([g.site,teams.get(g.away).name,teams.get(g.home).name],row);
    s.games[i]=final(g,[0,2,5,7,8].includes(i)?28:14,21);
  }
  assert.equal(teams.get(bracket(s)[10].winner).name,'Utah');
});
test('published field, fixed paths, byes and champion after reloading each final',()=>{
  assert.equal(fbs.length,129);
  assert.deepEqual(field.map(id=>teams.get(id).name),[
    'Georgia','Utah','Notre Dame','Wake Forest','Texas','Tennessee','Miami','BYU',
    'Indiana','Texas Tech','Iowa','Boise State']);
  for(const upset of [false,true]){
    let s=create();
    for(let i=0;i<11;i++){
      const games=bracket(s);
      assert.equal(games[i].ready,true);
      if(i===4) assert.deepEqual(games.slice(4,8).map(g=>g.away),upset?[36,12,94,37]:[16,92,49,91]);
      const {away,home}=games[i];
      const awayWins=(field.indexOf(away)<field.indexOf(home))!==upset;
      s.games[i]=final(games[i],awayWins?24:17,21);
      s=JSON.parse(JSON.stringify(s));
    }
    assert.equal(bracket(s)[10].winner,upset?12:30);
    assert.equal(bracket(s).filter(g=>g.ready).length,0);
  }
});
test('2026 automatic bids, Notre Dame guarantee and champions outside top 12',()=>{
  const champs={ACC:109,'Big Ten':36,'Big 12':103,SEC:30};
  const ranks=[...field.slice(0,11),102,12];
  assert.deepEqual(select(ranks,champs),field);
  const nd=[...ranks]; [nd[2],nd[11]]=[nd[11],nd[2]];
  const selected=select(nd,{...champs,'Big Ten':36});
  assert.ok(selected.includes(68)&&selected.includes(12)&&!selected.includes(37));
  const outside=select([...ranks,28,3],{...champs,ACC:28,SEC:3});
  assert.deepEqual(outside.slice(-3),[12,28,3]);
  assert.throws(()=>select(ranks.slice(0,12),champs));
  assert.throws(()=>select(ranks,{...champs,ACC:30}));
  assert.throws(()=>select([...ranks,12],champs));
});
test('reject damaged or incompatible saves and premature results',()=>{
  const s=create(), g=bracket(s)[0];
  for(const patch of [{disc:'other'},{rules:'old'},{games:[]},{seeds:[...field.slice(1),12]},
    {seeds:field.slice().reverse()},{mode:'custom',seeds:[...field.slice(1),null]},
    {pending:{...g,index:1}}]) assert.throws(()=>bracket({...s,...patch}));
  for(const score of [final(g,0,0),final(g,-1),final(g,1.1),final(g,256),{...final(g),source:'engine'}]){
    const copy=create(); copy.games[0]=score;
    assert.throws(()=>bracket(copy));
  }
  s.games[10]=final(g);
  assert.throws(()=>bracket(s));
  s.games[10]=null;
  s.pending={index:0,away:g.away,home:g.home,venue:'campus'};
  bracket(s);
  s.games[0]=final(g);
  assert.throws(()=>bracket(s));
});
test('Army–Navy affects only overall records after reload in either direction',()=>{
  for(const rivalry of [final({away:8,home:57},24,21),final({away:57,home:8},21,24)]){
    const s=create('season',[]);
    s.schedule=[rivalry,final({away:8,home:96},7,28),final({away:57,home:90},31,20)];
    const saved=JSON.stringify(s);
    const restored=JSON.parse(saved);
    bracket(restored);
    const rows=standings(restored,'American');
    const record=id=>{
      const {w,l,overallWins,overallLosses}=rows.find(t=>t.id===id);
      return [w,l,overallWins,overallLosses];
    };
    assert.deepEqual(record(8),[0,1,1,1]);
    assert.deepEqual(record(57),[1,0,1,1]);
    assert.equal(rows[0].id,57);
    assert.equal(JSON.stringify(restored),saved);
  }
});

test('standings include only legitimate league results',()=>{
  const s=create('season',[]);
  s.schedule.push(final({away:30,home:92}));
  bracket(s);
  assert.equal(standings(s,'SEC')[0].id,92);
  assert.equal(standings(s,'SEC').find(t=>t.id===30).l,1);
  for(const home of [30,68,103]) assert.throws(()=>bracket({...s,schedule:[final({away:30,home})]}));
});
