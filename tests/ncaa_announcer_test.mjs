import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';
import {gunzipSync} from 'node:zlib';

const built=process.env.NCAA_PLAYER_HTML;
const shell=readFileSync(built || new URL('../web/shell.html',import.meta.url),'utf8');
const source=built?shell.slice(shell.indexOf('function readStadiumGame('),shell.indexOf('installStadiumAnnouncer(roster);')):
  readFileSync(new URL('../web/announcer.js',import.meta.url),'utf8');
const {readStadiumGame,stadiumEvents}=Function(source+';return {readStadiumGame,stadiumEvents}')();
const visitor={id:74,school:'Oregon',number:7,player:"D'Andre Smith"};
const host={id:45,school:'LSU',number:9,player:''};
const start={visitor,host,quarter:1,awayScore:0,homeScore:0};
const mixNodes=()=>({
  'stadium-mix':{},'stadium-volume':{value:'1'},'stadium-preview':{},
  'stadium-voice':{replaceChildren(){this.options=[];},add(option){this.options.push(option);}}
});

test('even a brief menu visit invalidates pending score and conversion evidence',()=>{
  const next=stadiumEvents();
  next(start,0); next(start,500);
  const td={...start,homeScore:6};
  next(td,1000);
  next.pause();
  assert.equal(next(td,1500),null);
  assert.equal(next(td,2000).label,'Score update');
  next.pause();
  assert.equal(next(td,2100),null);
  assert.equal(next(td,2600),null);
  const score={...td,homeScore:12};
  next(score,3100);
  assert.equal(next(score,3600).label,'Touchdown · LSU');
  next.pause();
  const extra={...score,homeScore:13};
  next(extra,3700);
  assert.equal(next(extra,4200).label,'Score update');
});

test('calls the active players once, retains jersey numbers for unnamed saves',()=>{
  const next=stadiumEvents();
  assert.equal(next(start),null);
  const call=next(structuredClone(start));
  assert.match(call.speech,/Oregon, number 7, D'Andre Smith/);
  assert.match(call.text,/LSU · #9$/);
  assert.equal(next(start),null);
  const change={...start,host:{...host,number:10,player:'John Adams'}};
  assert.equal(next(change),null);
  assert.match(next(change).speech,/LSU, number 10, John Adams/);
  assert.equal(next(change),null);
});

test('ignores transient scores and reports the confirmed score or period',()=>{
  const next=stadiumEvents();
  next(start); next(start);
  assert.equal(next({...start,homeScore:255}),null);
  assert.equal(next(start),null);
  assert.equal(next(start),null);
  const td={...start,awayScore:6};
  assert.equal(next(td),null);
  assert.equal(next(td).speech,'Touchdown for Oregon. They take the lead, 6 to 0.');
  const q2={...td,quarter:2};
  next(q2);
  assert.equal(next(q2).speech,'Second quarter. Oregon 6, LSU 0.');
  next(start);
  assert.equal(next(start).label,'Quarterbacks');
  next(null); next(null);
  next(start);
  assert.equal(next(start).label,'Quarterbacks');
});

test('score calls distinguish tying, leading and ambiguous updates',()=>{
  const next=stadiumEvents();
  let now=0;
  function confirm(awayScore,homeScore,quarter=1) {
    const game={...start,awayScore,homeScore,quarter};
    assert.equal(next(game,now+=500),null);
    return next(game,now+=500);
  }
  confirm(0,0);
  assert.equal(confirm(0,6).label,'Touchdown · LSU');
  assert.equal(confirm(3,6).speech,'Field goal for Oregon. LSU still leads, 6 to 3.');
  assert.equal(confirm(6,6).speech,'Field goal for Oregon. That ties it at 6.');
  assert.equal(confirm(12,6).text,'Oregon 12, LSU 6');
  assert.equal(confirm(13,6).label,'Extra point · Oregon');
  assert.equal(confirm(16,6).speech,'Field goal for Oregon. They extend the lead, 16 to 6.');
  assert.equal(confirm(16,8).label,'LSU scores');
  assert.equal(confirm(19,11).label,'Score update');
  assert.equal(confirm(19,17,2).label,'Score update');
  now+=6000;
  assert.equal(confirm(19,23,2).label,'Score update');
  const delayed={...start,quarter:2,awayScore:25,homeScore:23};
  assert.equal(next(delayed,now+=500),null);
  assert.equal(next(delayed,now+=4000),null);
  assert.equal(next(delayed,now+=500).label,'Score update');
});

test('two points require a recent touchdown for the same team and uninterrupted coverage',()=>{
  for (const scenario of ['try','gap','expired','opponent','new down']) {
    const next=stadiumEvents();
    let now=0;
    const confirm=g=>{ next(g,now+=500);return next(g,now+=500); };
    const touchdown={...start,homeScore:6};
    confirm(start);confirm(touchdown);
    if (scenario==='expired') for (let n=0;n<46;n++) confirm(touchdown);
    if (scenario==='gap') { now+=5000;confirm(touchdown); }
    if (scenario==='new down') confirm({...touchdown,down:{label:'1st & 10'}});
    const call=confirm(scenario==='opponent'?{...touchdown,awayScore:2}:{...touchdown,homeScore:8});
    assert.equal(call.label==='Two-point conversion · LSU',scenario==='try',scenario);
  }
});

test('rejects missing and unknown game layouts',()=>{
  for (const input of [null,new Uint8Array(16),new Uint8Array(0x27000)])
    assert.equal(readStadiumGame(input,new Map()),null);
});

test('off mode is idle, voice mode stays local, pausing cancels a call',()=>{
  const nodes={
    ...mixNodes(),
    'stadium-mode':{value:'off'},'stadium-options':{},'stadium-detail':{},
    'stadium-call':{firstElementChild:{},lastElementChild:{}},
  };
  let tick, pause, cancelled=0;
  const spoken=[];
  const voices=[{lang:'en-US',localService:false,name:'Remote'}];
  let refresh;
  const synth={getVoices:()=>voices,speak:line=>spoken.push(line),cancel:()=>++cancelled,
    addEventListener(type,fn){if(type==='voiceschanged') refresh=fn;}};
  const prefs=new Map();
  const listeners=new Map();
  const context=vm.createContext({
    Option:class {constructor(text,value){Object.assign(this,{text,value});}},
    localStorage:{getItem:key=>prefs.get(key),setItem:(key,value)=>prefs.set(key,value)},
    window:{speechSynthesis:synth,addEventListener:(type,fn)=>listeners.set(type,fn),
      dispatchEvent:event=>listeners.get(event.type)?.()},Event,
    document:{getElementById:id=>nodes[id],addEventListener(){}},
    setInterval:fn=>{ tick=fn; }, clearInterval:()=>{tick=null;},
    clearTimeout(){},setTimeout(){},
    MutationObserver:class { constructor(fn){pause=fn;} observe(){} },
    SpeechSynthesisUtterance:class {constructor(text){this.text=text;}},
    Module:{running:true,_ps2web_match_database:()=>1,HEAPU8:new Uint8Array(100)},
    menu:{hidden:true},settingsPaused:false,stateBusy:false,start:structuredClone(start),
  });
  vm.runInContext(source+';readStadiumGame=()=>start;installStadiumAnnouncer([])',context);
  assert.equal(tick,null);
  const mode=nodes['stadium-mode'];
  mode.value='voice'; mode.onchange(); tick(); tick();
  assert.equal(spoken.length,0);
  assert.equal(nodes['stadium-mix'].hidden,true);
  assert.equal(nodes['stadium-call'].hidden,false);
  voices.push({lang:'en-US',localService:true,name:'Local'});
  mode.onchange(); tick(); tick(); tick();
  assert.equal(spoken.length,1);
  assert.equal(spoken[0].voice.name,'Local');
  const callback=shell.slice(shell.indexOf('  onQuickState:'),shell.indexOf('  refreshVideoControls:'));
  const complete=vm.runInContext('({'+callback+'}).onQuickState',context);
  for (const [loading,success] of [[false,true],[true,false]]) {
    context.statePending={loading,resolve(){},reject(){}};
    complete(loading,success);
    assert.equal(cancelled,0,'saving or failing a load leaves the game unchanged');
  }
  context.statePending={loading:true,resolve(){},reject(){}};
  complete(true,true);
  assert.equal(cancelled,1);
  assert.equal(nodes['stadium-call'].hidden,true);
  context.start.homeScore=6;
  tick();tick();
  assert.equal(spoken.length,2);
  assert.equal(spoken[1].text,'First quarter. Oregon 0, LSU 6.','do not call an old touchdown on reload');
  context.menu.hidden=false; pause();
  assert.equal(cancelled,2);
  assert.equal(nodes['stadium-call'].hidden,true);
  const picker=nodes['stadium-voice'],volume=nodes['stadium-volume'],preview=nodes['stadium-preview'];
  voices.push({lang:'en-GB',name:'Other',localService:true},{lang:'fr',name:'French',localService:true});
  refresh();
  assert.deepEqual(picker.options.map(o=>o.text),['Automatic','Local · en-US','Other · en-GB']);
  picker.value=picker.options[2].value;
  picker.onchange();
  volume.value='0.5';
  volume.onchange();
  preview.onclick();
  tick();tick();
  assert.equal(preview.textContent,'Stop preview');
  assert.equal(spoken.at(-1).voice.name,'Other');
  assert.equal(spoken.at(-1).volume,0.5);
  assert.equal(prefs.get('campus26-stadium-volume'),'0.5');
  assert.equal(prefs.get('campus26-stadium-voice'),picker.value);
  preview.onclick();
  assert.equal(cancelled,3);
  preview.onclick();
  spoken.at(-2).onend();
  assert.equal(preview.textContent,'Stop preview','ignore late callbacks');
  context.menu.hidden=true;pause();
  assert.equal(cancelled,4);
  assert.equal(preview.textContent,'Preview voice');
  voices.splice(2,1);refresh();
  assert.equal(picker.value,'');
  const count=spoken.length;
  tick();tick();
  assert.equal(spoken.length,count,'changing voices does not replay a score');
  context.start={...context.start,quarter:2};
  tick();tick();
  assert.equal(spoken.at(-1).voice.name,'Local');
  assert.equal(spoken.at(-1).volume,0.5);
  spoken.at(-1).onend();
  mode.value='off'; mode.onchange();
  assert.equal(tick,null);
});

test('score ticker validates game context before reading player results',()=>{
  const parse=Function(source+';return stadiumPlay')();
  const bytes=new Uint8Array(2048);
  const write=(p,value)=>bytes.set(new TextEncoder().encode(value+'\0'),500+p);
  write(0,'Ball on'); write(12,'FLAG'); write(20,'0:39'); write(32,'1st');
  write(72,'Jones  : 1 Yd. Run'); write(140,'Agu  : Tackle');
  const play=parse(bytes,1);
  assert.equal(play.text,'Jones runs for 1 yard. Agu on the tackle.');
  assert.equal(parse(bytes,2),null);
  const events=stadiumEvents();
  events(start); events(start);
  const snap={...start,play};
  assert.equal(events(snap),null);
  assert.equal(events(snap),play);
  assert.equal(events(snap),null);
  write(72,'Smith : 11 Yd. Pass Completion'); write(140,"O'Neil : 11 Yd. Reception");
  assert.equal(parse(bytes,1).speech,"Smith completes to O'Neil for 11 yards.");
  write(72,'Smith : -4 Yd. Run'); write(140,'');
  assert.equal(parse(bytes,1).text,'Smith runs for a loss of 4 yards.');
  write(72,'HB #34  : -3 Yd. Run'); write(140,'DT #95  : Tackle');
  assert.equal(parse(bytes,1).speech,'Number 34 runs for a loss of 3 yards. Number 95 on the tackle.');
  write(72,'HB #134  : -3 Yd. Run');
  assert.equal(parse(bytes,1),null);
  write(72,'Unknown : 100 Yd. Run');
  assert.equal(parse(bytes,1),null);
  write(72,'arbitrary unrecognized message');
  assert.equal(parse(bytes,1),null);
});

test('defensive ticker pairs preserve names, possession uncertainty and down evidence',()=>{
  const parse=Function(source+';return stadiumPlay')();
  const rosters=[
    {players:[{surname:'Smith',full:'Aaron Smith'},{surname:'Jones',full:'Ty Jones'}]},
    {players:[{surname:'Rice',full:'Cam Rice'},{surname:'Jones',full:'Ian Jones'}]}
  ];
  function read(a,b='',down='3rd & 13'){
    const bytes=new Uint8Array(512);
    for (const [p,v] of [[0,'Ball on'],[12,'FLAG'],[20,'3:10'],[32,'1st'],[72,a],[140,b],[280,down]])
      bytes.set(new TextEncoder().encode(v),p);
    const previous=bytes.slice();
    const game={...start};
    game.play=parse(bytes,1,game,()=>rosters);
    assert.deepEqual(bytes,previous);
    return game;
  }
  const sack=read('LE #87 Sack : -6 Yds.');
  assert.equal(sack.play.text,'Sack by Number 87 for a loss of 6 yards.');
  assert.equal(sack.play.yards,-6);
  assert.equal(read('Rice Sack : -1 Yds.').play.speech,'Sack by Cam Rice for a loss of 1 yard.');
  const fumble=read('DT #95  :  0 Yd. Fumble Recovery.','DT #95  : Forced Fumble');
  assert.equal(fumble.play.text,'Number 95 forces the fumble and recovers.');
  assert.equal(fumble.play.yards,undefined);
  assert.equal(read('Rice : Forced Fumble','Jones : 5 Yd. Fumble Recovery.').play.text,
    'Cam Rice forces a fumble. Jones recovers and returns it for 5 yards.');
  assert.equal(read('Rice : Forced Fumble','Rice : 0 Yd. Fumble Recovery.').play.text,
    'Cam Rice forces the fumble and recovers.');
  assert.equal(read('Rice : Int. for -1 Yd. Return.').play.text,'Cam Rice intercepts the pass and loses 1 yard.');
  assert.equal(read('Rice : Forced Fumble').play.text,'Cam Rice knocks the ball loose.');
  assert.equal(read('Rice : Int. for 0 Yd. Return.').play.speech,'Cam Rice intercepts the pass.');
  assert.equal(read('Smith : Incomplete Pass','Rice : Int. for 19 Yd. Return.').play.text,
    'Cam Rice intercepts the pass and returns it for 19 yards.');
  assert.equal(read('Rice : Pass Deflection','Smith : Incomplete Pass').play.text,
    'Aaron Smith throws incomplete. Cam Rice breaks up the pass.');
  assert.equal(read('Smith : Incomplete Pass','WR #12 : Dropped Pass').play.text,
    'Aaron Smith throws incomplete. Number 12 drops the pass.');
  assert.equal(read('Smith : Incomplete Pass').play.yards,0);
  for (const bad of ['Rice : Int. for 110 Yd. Return.','Rice Sack : -100 Yds.','LB #110 Sack : -6 Yds.',
      'Smith : Fumble','Rice : Forced Fumble!','<b>Rice : Pass Deflection','Smith : Incomplete Pass plus junk'])
    assert.equal(read(bad).play,null,bad);
  const events=stadiumEvents();
  const previous=read('','','2nd & 7');
  events(previous,0);events(previous,500);
  assert.equal(events(sack,1000),null);
  assert.equal(events(sack,1500).speech,sack.play.text+' Third and 13.');
  assert.equal(events(sack,2000),null);
  assert.equal(events(fumble,2500),null);
  assert.equal(events(fumble,3000).speech,fumble.play.speech);
});

test('live calls resolve paired surnames without guessing a jersey or teammate',()=>{
  const play=Function(source+';return stadiumPlay')();
  const player=(surname,full)=>({surname,full});
  const teams=[
    {players:[player('Jones','Dilin Jones'),player('Williams','Lavonte Williams'),
      player('De La Cruz','Sam De La Cruz'),player('T-Smith','Noah Taylor-Smith')]},
    {players:[player('Agu','Dickson Agu'),player('Williams','Makai Williams')]}
  ];
  const ticker=new Uint8Array(512);
  function sample(primary,other='',sides=teams) {
    ticker.fill(0);
    for(const [i,s] of [[0,'Ball on'],[12,'FLAG'],[20,'0:39'],[32,'1st'],[72,primary],[140,other]])
      ticker.set(new TextEncoder().encode(s),i);
    return play(ticker,1,{},()=>sides).speech;
  }
  const rush='Jones : 6 Yd. Run', stop='Williams : Tackle';
  assert.equal(sample(rush,stop),'Dilin Jones runs for 6 yards. Makai Williams on the tackle.');
  assert.equal(sample('De La Cruz : 12 Yd. Pass Completion','Williams : 12 Yd. Reception'),
    'Sam De La Cruz completes to Lavonte Williams for 12 yards.');
  assert.equal(sample('T-Smith : 2 Yd. Reception','Agu : Tackle'),
    'Noah Taylor-Smith makes the catch for 2 yards. Dickson Agu on the tackle.');
  assert.equal(sample('HB #13 : 6 Yd. Run',stop),'Number 13 runs for 6 yards. Williams on the tackle.');
  assert.equal(sample('HB #13 : 6 Yd. Run','Agu : Tackle'),
    'Number 13 runs for 6 yards. Dickson Agu on the tackle.');
  assert.equal(sample('QB #11 : 7 Yd. Pass Completion','De La Cruz : 7 Yd. Reception'),
    'Number 11 completes to Sam De La Cruz for 7 yards.');
  assert.equal(sample('QB #11 : 7 Yd. Pass Completion','Williams : 7 Yd. Reception'),
    'Number 11 completes to Williams for 7 yards.');
  assert.equal(sample('QB #11 : 7 Yd. Pass Completion','WR #5 : 7 Yd. Reception'),
    'Number 11 completes to Number 5 for 7 yards.');
  assert.equal(sample('HB #13 : 6 Yd. Run','Agu : Tackle',[]),
    'Number 13 runs for 6 yards. Agu on the tackle.');
  assert.equal(sample(rush,stop,[]),'Jones runs for 6 yards. Williams on the tackle.');
  assert.equal(sample('Williams : 6 Yd. Run'),'Williams runs for 6 yards.');
  assert.equal(sample(rush,'De La Cruz : Tackle'),'Jones runs for 6 yards. De La Cruz on the tackle.');
  teams[1].players.push(player('Williams','Sam Williams'));
  assert.equal(sample(rush,stop),'Dilin Jones runs for 6 yards. Williams on the tackle.');
  teams[0].players.push(player('Jones','Avery Jones'));
  assert.equal(sample(rush,stop),'Jones runs for 6 yards. Williams on the tackle.');
});

// Optional private US Oregon at LSU checkpoint. Keep it out of releases.
test('the active game is read-only and independent of the season roster',
    {skip:!process.env.NCAA_MATCH_STATE},()=>{
  const file=readFileSync(process.env.NCAA_MATCH_STATE);
  assert.equal(file.toString('ascii',0,4),'PS2S');
  const start=0x5b4+0x1db0000;
  const bytes=new Uint8Array(file.subarray(start,start+0x27000));
  const original=bytes.slice();
  const schools=new Map([[45,{name:'LSU'}],[74,{name:'Oregon'}]]);
  const read=()=>readStadiumGame(bytes,schools);
  const snapshot=read();
  assert.equal(snapshot.host.school,'LSU');
  assert.equal(snapshot.host.number,9);
  assert.equal(snapshot.visitor.school,'Oregon');
  assert.equal(snapshot.visitor.number,7);
  assert.equal(snapshot.visitor.player,'');
  assert.equal(snapshot.quarter,1);
  assert.deepEqual(bytes,original);
  for (const offset of [0x103dc,0x1465c,0x23c9c,0xfb9c]) {
    for (const field of [-8,0,4,38,46,48]) {
      bytes[offset+field]^=1;
      assert.equal(read(),null);
      bytes[offset+field]^=1;
    }
  }
  bytes[0x10680+28]=6;
  assert.equal(read().awayScore,6);
  bytes[0x10680+45]=32;
  assert.equal(read().quarter,2);
  bytes[0x10680+45]=112;
  assert.equal(read(),null);
});

test('sampled score changes reach captions without editing the checkpoint',
    {skip:!process.env.NCAA_MATCH_STATE},()=>{
  const sourceBytes=readFileSync(process.env.NCAA_MATCH_STATE);
  const database=0x1db0000, game=database+0x10680;
  // Feed the real parser a separate copy. The adjacent ticker stays empty.
  const heap=new Uint8Array(database+0x27000);
  heap.set(sourceBytes.subarray(0x5b4+database,0x5b4+heap.length),database);
  const initial=heap.slice(game,game+48);
  assert.deepEqual([...initial.slice(28,30)],[0,0]);
  const banner={firstElementChild:{},lastElementChild:{}};
  const nodes={...mixNodes(),'stadium-call':banner,'stadium-mode':{value:'captions'},
    'stadium-options':{},'stadium-detail':{}};
  let sample,reset;
  const context=vm.createContext({
    document:{getElementById:key=>nodes[key],addEventListener(){}},
    window:{addEventListener(type,fn){if(type==='ps2-state-restored') reset=fn;}},
    Module:{running:true,HEAPU8:heap,_ps2web_match_database:()=>database},
    menu:{hidden:true},settingsPaused:false,stateBusy:false,
    MutationObserver:class {observe(){}},setInterval(fn,ms){assert.equal(ms,500);sample=fn;},
    setTimeout(){},clearTimeout(){},clearInterval(){},
    teams:[{id:74,name:'Oregon'},{id:45,name:'LSU'}]
  });
  vm.runInContext(source+';installStadiumAnnouncer(teams)',context);
  function score(away,home,label,text) {
    const previous=banner.firstElementChild.textContent;
    heap[game+28]=away;
    heap[game+29]=home;
    sample();
    assert.equal(banner.firstElementChild.textContent,previous);
    sample();
    assert.equal(banner.hidden,false);
    assert.equal(banner.firstElementChild.textContent,label);
    assert.equal(banner.lastElementChild.textContent,text);
  }
  score(0,0,'Quarterbacks','Oregon · #7   /   LSU · #9');
  // Replay only the ticker windows over a disposable Play Now heap. The
  // original saves remain untouched. A restored preexisting play should
  // never be announced again as a new result.
  const ticker=0xd20000;
  function tickerCall(window,label,text) {
    const previous=banner.firstElementChild.textContent;
    heap.set(window,ticker);
    sample();
    assert.equal(banner.firstElementChild.textContent,previous);
    sample();
    assert.equal(banner.firstElementChild.textContent,label);
    assert.equal(banner.lastElementChild.textContent,text);
    banner.hidden=true;
    sample();
    assert.equal(banner.hidden,true,'same ticker should not fire again');
  }
  if (process.env.NCAA_SACK_STATE && process.env.NCAA_RECOVERY_STATE) {
    const windowOf=path=>{
      const file=readFileSync(path);
      const bytes=path.endsWith('.gz')?gunzipSync(file):file;
      assert.equal(bytes.toString('ascii',0,4),'PS2S');
      return bytes.subarray(0x5b4+ticker,0x5b4+ticker+0x10000);
    };
    tickerCall(windowOf(process.env.NCAA_SACK_STATE),'Sack','Sack by Number 87 for a loss of 6 yards.');
    tickerCall(windowOf(process.env.NCAA_RECOVERY_STATE),'Fumble recovery','Number 95 forces the fumble and recovers.');
    reset();
    score(0,0,'Quarterbacks','Oregon · #7   /   LSU · #9');
    sample();
    assert.equal(banner.firstElementChild.textContent,'Quarterbacks');
  }
  score(0,3,'Field goal · LSU','Oregon 0, LSU 3');
  score(6,3,'Touchdown · Oregon','Oregon 6, LSU 3');
  score(7,3,'Extra point · Oregon','Oregon 7, LSU 3');
  reset();
  assert.equal(banner.hidden,true);
  score(7,9,'First quarter','Oregon 7, LSU 9');
  assert.deepEqual(sourceBytes.subarray(0x5b4+game,0x5b4+game+48),Buffer.from(initial));
});

test('a result can appear one sample before the next down',()=>{
  const parse=Function(source+';return stadiumPlay')();
  const bytes=new Uint8Array(512);
  const write=(p,s)=>bytes.set(new TextEncoder().encode(s+'\0'),p);
  write(0,'Ball on'); write(12,'FLAG'); write(20,'0:40'); write(32,'1st');
  write(280,'2nd & 4');
  const events=stadiumEvents();
  function sample() {
    const game={...start};
    game.play=parse(bytes,1,game);
    return events(game);
  }
  sample(); sample();
  write(72,'Jones  : 1 Yd. Run');
  assert.equal(sample(),null);
  write(280,'3rd & 3');
  assert.equal(sample(),null);
  const call=sample();
  assert.equal(call.label,'Rushing · 3rd & 3');
  assert.equal(call.speech,'Jones runs for 1 yard. Third and 3.');
  write(20,'0:39');
  assert.equal(sample(),null);
  write(72,'Jones  : 0 Yd. Run');
  assert.equal(sample(),null);
  assert.equal(sample().label,'Rushing');
  write(280,'4th & 3');
  assert.equal(sample(),null);
  assert.equal(sample(),null);
});

test('down calls require a valid progression and matching distance',()=>{
  const [down,next]=Function(source+';return [stadiumDown,stadiumNextDown]')();
  const valid=(a,b,n)=>next(down(a),down(b),n);
  assert.ok(valid('1st & 10','2nd & 13',-3));
  assert.ok(valid('3rd & 1','1st & Goal',2));
  assert.ok(valid('3rd & Goal','4th & Goal',0));
  assert.ok(valid('3rd & Inches','1st & 10',1));
  assert.ok(!valid('2nd & 4','3rd & 4',1));
  assert.ok(!valid('2nd & 4','4th & 3',1));
  assert.ok(!valid('2nd & 4','1st & 10',3));
  assert.ok(!valid('4th & 3','1st & 10',0));
  assert.ok(!valid('2nd & 4','3rd & 3 extra',1));
  assert.ok(!valid('','2nd & 4',6));
});

test('identical rushes need a new confirmed down, even when the ticker leads',()=>{
  const down=Function(source+';return stadiumDown')();
  const play={text:'Jones runs for 2 yards.',speech:'Jones runs for 2 yards.',label:'Rushing',yards:2};
  for (const delayed of [false,true]) {
    const events=stadiumEvents();
    function settle(label,result) {
      const state={...start,down:down(label),play:result};
      const first=events(state);
      assert.equal(first,null);
      return events(state);
    }
    settle('1st & 10');
    if (delayed) assert.equal(settle('1st & 10',play),play);
    const initial=settle('2nd & 8',play);
    if (delayed) assert.equal(initial,null);
    else assert.equal(initial.label,'Rushing · 2nd & 8');
    assert.equal(settle('2nd & 8',play),null);
    assert.equal(settle('3rd & 6',play).speech,'Jones runs for 2 yards. Third and 6.');
    assert.equal(settle('3rd & 6',play),null);
    assert.equal(settle('4th & 5',play),null);
  }
});

test('first downs that keep the same distance do not repeat a stale reception',()=>{
  const down=Function(source+';return stadiumDown')();
  const events=stadiumEvents();
  const base={...start,down:down('1st & 10')};
  const play={label:'Passing',yards:12,text:'Jones makes the catch for 12 yards.',speech:'Jones makes the catch for 12 yards.'};
  const snap={...base,play};
  events(base);events(base);
  events(snap);
  assert.equal(events(snap).label,'Passing · 1st & 10');
  for (let i=0;i<12;i++) assert.equal(events(snap),null);
  const changed={...snap,down:down('2nd & 8')};
  assert.equal(events(changed),null);
  assert.equal(events(snap),null);
  assert.equal(events(snap),null);
});
