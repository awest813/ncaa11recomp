// US database window at 0x1db0000. Exhibition games renumber the two
// teams to 0 and 1. Dynasty retains school IDs and a separate live roster.
function readStadiumGame(bytes, schools) {
  if (!bytes || bytes.length<0x27000) return null;
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  const u16=p=>view.getUint16(p,true), u32=p=>view.getUint32(p,true);
  const table=(p,key,data,stride,cap,count,fields,hash)=>{
    if (u32(p-8)!==0x1db0000+data || u32(p+4)!==stride || u16(p+38)!==cap ||
        u16(p+40)!==count || bytes[p+46]!==fields ||
        String.fromCharCode(...bytes.subarray(p,p+4))!==key) return false;
    let value=2166136261;
    for (let i=p+48;i<p+48+16*fields;i++) value=Math.imul(value^bytes[i],16777619);
    return (value>>>0)===hash;
  };
  if (bytes.length>=0x1bdf00 && table(0x1e35c,'GINF',0x1e5e0,48,1,1,36,0xee3796f5)) {
    const count=u16(0x1d9ac+40);
    if (count<2 || count>176 || !table(0x1d9ac,'DCGA',0x1da20,4,176,count,3,0xf97a39d6) ||
        !table(0xd6e4c,'TEAM',0x127260,184,446,201,113,0x82b834a0) ||
        !table(0x1bb42c,'PLGA',0x1bb8f0,68,140,136,72,0x622e22d5)) return null;
    return readMatch(0x1e5e0,0x1da20,count,true);
  }
  const count=u16(0xfb9c+40);
  if (!table(0x103dc,'GINF',0x10680,48,1,1,38,0xaad1ff29) ||
      !table(0x1465c,'TEAM',0x14a50,104,446,2,59,0xb3f1f0be) ||
      !table(0x23c9c,'PLGA',0x24120,64,140,136,68,0xc5cfd597) ||
      count<2 || count>176 || !table(0xfb9c,'DCGA',0xfc10,4,176,count,3,0xf97a39d6)) return null;

  return readMatch(0x10680,0xfc10,count,false);

  function readMatch(game,depth,count,dynasty) {
    const away=u16(game+14),home=u16(game+16);
    const quarter=dynasty ? bytes[game+43]>>5 : bytes[game+45]>>4&7;
    if ((dynasty ? away===home : away+home!==1) || quarter<1 || quarter>5 || bytes[game+28]===255 || bytes[game+29]===255) return null;
    const text=(p,n)=>String.fromCharCode(...bytes.subarray(p,p+n)).split('\0')[0].trim();
    function team(side) {
      let id;
      if (dynasty) {
        for (let i=0;i<201;i++) {
          const p=0x127260+i*184;
          if ((u16(p+161)>>2&511)!==side) continue;
          if (id!==undefined || !text(p+31,22)) return null;
          id=u16(p+162)>>3&511;
        }
        if (id!==side) return null;
      } else {
        const p=0x14a50+104*side;
        if ((u16(p+90)&511)!==side || !text(p+15,22)) return null;
        id=u32(p+90)>>>9&511;
      }
      const school=schools.get(id);
      if (!school) return null;
      let qb;
      for (let i=0;i<count;i++) {
        const entry=u32(depth+i*4);
        if ((entry>>>16&255)!==0 || Math.floor((entry&65535)/70)!==side) continue;
        if (qb!==undefined) return null;
        qb=entry&65535;
      }
      if (qb===undefined) return null;
      for (let i=0;i<136;i++) {
        const row=dynasty ? 0x1bb8f0+i*68 : 0x24120+i*64;
        if (u16(row)!==qb) continue;
        const number=dynasty ? u16(row+50)>>2&127 : bytes[row+49]>>1;
        const name=[text(row+10,10),text(row+20,13)].filter(Boolean).join(' ');
        if (number>99 || (dynasty ? u16(row+62)>>7&31 : bytes[row+59]&31)!==0) return null;
        return {id,school:school.name,slot:school.slot,number,
          player:/^[A-Za-z][A-Za-z. '-]*$/.test(name)?(school.fullNames?.['0|'+number+'|'+name] || name):''};
      }
      return null;
    }
    const visitor=team(away),host=team(home);
    if (!visitor || !host || visitor.id===host.id) return null;
    return {...(dynasty ? {dynasty:true} : {}),visitor,host,quarter,awayScore:bytes[game+28],homeScore:bytes[game+29]};
  }
}

// Match the score strip's English down and distance. Do not read clock
// text into the event identity, since it changes throughout a play.
function stadiumDown(text) {
  const match=/^(1st|2nd|3rd|4th)\s*&\s*([1-9]\d?|Goal|Inches)$/i.exec(text);
  if (!match) return null;
  const down=Number(match[1][0]);
  const yards=match[2].toLowerCase();
  return {down,yards,label:match[1].toLowerCase()+' & '+yards,
    speech:['','First','Second','Third','Fourth'][down]+' and '+yards+'.'};
}

// Results can lead the down display by several frames. Only call the
// next down when both the progression and the distance agree with the gain.
function stadiumNextDown(before,after,gain) {
  if (!before || !after || !Number.isInteger(gain)) return false;
  if (after.down===1) {
    return (before.yards==='inches' ? gain>=1 : gain>=Number(before.yards)) &&
      (after.yards==='10' || after.yards==='goal');
  }
  if (after.down!==before.down+1) return false;
  if (before.yards==='goal') return after.yards==='goal';
  if (before.yards==='inches') return gain===0 && after.yards==='inches';
  return Number(before.yards)-gain===Number(after.yards);
}

// Match the actual last-name field, including spaces and suffixes. Never
// infer a player's identity from a jersey number or an opening roster.
function stadiumNames(sides,primary,partner,tackle) {
  const fallback=[primary,partner];
  if (sides.length!==2 || !primary) return fallback;
  const find=last=>sides.flatMap(({players},side)=>players
    .filter(p=>p.surname===last).map(p=>({side,full:p.full})));
  const unique=(players,raw)=>players.length===1 && players[0].full || raw;
  const second=partner && !partner.includes('#') ? find(partner) : [];
  // A reserve can appear beside a named receiver or tackler. Only
  // expand a surname that is unique across both live rosters here.
  if (primary.includes('#')) return [primary,unique(second,partner)];
  const first=find(primary);
  if (!first.length) return fallback;
  if (!second.length) return [unique(first,primary),partner];
  // A receiver plays for the passer's team. A tackler plays against
  // the runner. Keep ambiguous names exactly as the ticker showed them.
  const compatible=(a,b)=>tackle ? a.side!==b.side : a.side===b.side;
  const a=first.filter(p=>second.some(q=>compatible(p,q)));
  const b=second.filter(q=>first.some(p=>compatible(p,q)));
  if (!a.length || (!tackle && primary===partner)) return fallback;
  return [unique(a,primary),unique(b,partner)];
}

// These result pairs can arrive in either ticker row. An interception
// return or recovery is not a gain by the previous offense, so leave
// yards unset for the down-and-distance check on those plays.
function stadiumDefense(lines,liveRosters) {
  if (!lines.some(line=>/Sack |Fumble|Int\. for|Incomplete Pass|Dropped Pass|Pass Deflection/.test(line))) return null;
  const parsed=lines.map(line=>/^([A-Za-z][A-Za-z.' -]{0,22}?|[A-Z]{1,4} #\d{1,2})(?:\s+(Sack))?\s*:\s*(.+)$/.exec(line)).filter(Boolean);
  const result=kind=>parsed.find(m=>!m[2] && m[3]===kind)?.[1];
  let sides;
  function player(raw) {
    if (raw.includes('#')) return 'Number '+raw.split('#')[1];
    sides ??= liveRosters?.() || [];
    return stadiumNames(sides,raw)[0];
  }
  const call=(label,text)=>({label,text,speech:text});
  const distance=n=>n+(n===1?' yard':' yards');
  const forced=result('Forced Fumble');
  for (const [,raw,sack,description] of parsed) {
    if (sack) continue;
    const recovery=/^(-?\d{1,3}) Yd\. Fumble Recovery\.$/.exec(description);
    const pick=/^Int\. for (-?\d{1,3}) Yd\. Return\.$/.exec(description);
    if (!recovery && !pick) continue;
    const yards=Number((recovery || pick)[1]);
    if (yards < -99 || yards>109) return null;
    const run=yards>0?' and returns it for '+distance(yards):
      yards<0?' and loses '+distance(-yards):'';
    const who=player(raw);
    if (pick) return call('Interception',who+' intercepts the pass'+run+'.');
    // The recovery entry does not identify which team last had the ball.
    const text=forced && forced!==raw?player(forced)+' forces a fumble. '+who+' recovers':
      forced && (raw.includes('#') || who!==raw)?who+' forces the fumble and recovers':
      who+' recovers the fumble';
    return call('Fumble recovery',text+run+'.');
  }
  if (forced) return call('Forced fumble',player(forced)+' knocks the ball loose.');
  for (const [,raw,sack,description] of parsed) {
    const loss=sack && /^(-?\d{1,2}) Yds\.$/.exec(description);
    if (!loss) continue;
    const yards=Math.abs(Number(loss[1]));
    const text='Sack by '+player(raw)+(yards?' for a loss of '+distance(yards):'')+'.';
    return {...call('Sack',text),yards:-yards};
  }
  const incomplete=result('Incomplete Pass');
  const dropped=result('Dropped Pass');
  const tip=result('Pass Deflection');
  if (!incomplete && !dropped && !tip) return null;
  const pass=incomplete?player(incomplete)+' throws incomplete.':'';
  const detail=tip?player(tip)+' breaks up the pass.':dropped?player(dropped)+' drops the pass.':'';
  const text=[pass,detail].filter(Boolean).join(' ');
  return {...call(tip?'Pass breakup':dropped?'Dropped pass':'Incomplete pass',text),yards:0};
}

// Locate the US score ticker by its labels. Its base moves with the
// matchup. Never send arbitrary strings from game memory to a voice.
function stadiumPlay(ticker,quarter,game,liveRosters) {
  const text=(p,n)=>{
    const end=ticker.subarray(p,p+n).indexOf(0);
    return end<0?'':String.fromCharCode(...ticker.subarray(p,p+end)).trim();
  };
  for (let p=ticker.indexOf(66);p>=0 && p+0xd0<=ticker.length;p=ticker.indexOf(66,p+1)) {
    if (ticker[p+1]!==97 || text(p,8)!=='Ball on' || text(p+12,5)!=='FLAG' ||
        text(p+32,5)!==['','1st','2nd','3rd','4th','OT'][quarter] ||
        !/^\d{1,2}:[0-5]\d$/.test(text(p+20,8))) continue;
    if (game) game.down=stadiumDown(text(p+280,32));
    const lines=[text(p+72,64),text(p+140,64)];
    const name=value=>value.replace(/^[A-Z]{1,4} #(\d{1,2})$/,'Number $1');
    const result=lines.map(s=>/^([A-Za-z][A-Za-z.' -]{0,22}?|[A-Z]{1,4} #\d{1,2})\s*:\s*(-?\d{1,3}) Yd\. (Run|Pass Completion|Reception)$/.exec(s));
    const play=result.find(m=>m && m[3]!=='Reception') || result.find(Boolean);
    if (!play) return stadiumDefense(lines,liveRosters);
    const [,raw,value,type]=play;
    const yards=Number(value);
    if (Math.abs(yards)>99) return null;
    const rush=type==='Run';
    const gain=yards===0?'no gain':(yards<0?'a loss of ':'')+Math.abs(yards)+(Math.abs(yards)===1?' yard':' yards');
    const receiver=result.find(m=>m && m[3]==='Reception' && m[2]===value);
    const tackle=lines.map(s=>/^([A-Za-z][A-Za-z.' -]{0,22}?|[A-Z]{1,4} #\d{1,2})\s*:\s*Tackle$/.exec(s)).find(Boolean);
    const target=type==='Pass Completion' && receiver ? receiver : tackle;
    const hasName=!raw.includes('#') || (target && !target[1].includes('#'));
    const [who,other]=stadiumNames(liveRosters && hasName ? liveRosters() : [],
      raw,target?.[1],!!tackle);
    const player=name(who);
    const action=rush?player+' runs':type==='Reception'?player+' makes the catch':
      player+' completes '+(receiver?'to '+name(other):'a pass');
    const textLine=action+' for '+gain+'.'+(tackle?' '+name(other)+' on the tackle.':'');
    return {label:rush?'Rushing':'Passing',text:textLine,speech:textLine,yards};
  }
  return null;
}

// Wait for two identical observations before calling an event. A roster
// rebuild or a restored save can change several records between samples.
function stadiumEvents() {
  let pending='', previous=null, confirmedDown='';
  let lastSample=null, lastConfirmed=null, tryFor=null;
  const introduction=team=>team.school+' · #'+team.number+(team.player?' '+team.player:'');
  const voice=team=>team.school+', number '+team.number+(team.player?', '+team.player:'');
  function observe(game,now=Date.now()) {
    // Never pair observations across a suspended tab or a trip to the menu.
    if (lastSample!==null && (now<lastSample || now-lastSample>1250)) {
      observe.pause();
    }
    lastSample=now;
    const key=JSON.stringify(game);
    if (pending!==key) { pending=key; return null; }
    const old=previous;
    const elapsed=lastConfirmed===null?Infinity:now-lastConfirmed;
    lastConfirmed=now;
    previous=game;
    const lastDown=confirmedDown;
    confirmedDown='';
    if (!game) { tryFor=null; return null; }
    const {visitor,host,quarter,awayScore,homeScore}=game;
    const matchup=!old || old.dynasty!==game.dynasty || old.visitor.id!==visitor.id || old.host.id!==host.id;
    const score=visitor.school+' '+awayScore+', '+host.school+' '+homeScore;
    const period=['','First quarter','Second quarter','Third quarter','Fourth quarter','Overtime'][quarter];
    if (matchup || quarter<old.quarter || awayScore<old.awayScore || homeScore<old.homeScore) {
      tryFor=null;
      if (quarter>1 || awayScore || homeScore)
        return {label:period,text:score,speech:period+'. '+score+'.'};
      return {label:'Quarterbacks',text:introduction(visitor)+'   /   '+introduction(host),
        speech:'At quarterback for '+voice(visitor)+'. For '+voice(host)+'.'};
    }
    const away=awayScore-old.awayScore, home=homeScore-old.homeScore;
    if (away || home) {
      const team=away?visitor:host;
      const conversion=tryFor?.id===team.id && now<=tryFor.until;
      tryFor=null;
      // Two confirmed readings within the same period distinguish a
      // single scoring change from an update after a gap in coverage.
      if ((away && home) || quarter!==old.quarter || elapsed<0 || elapsed>2000)
        return {label:'Score update',text:score,speech:'Score update. '+score+'.'};
      const points=away+home;
      if (points===6) tryFor={id:team.id,until:now+45000};
      const call=points===6?'Touchdown':points===3?'Field goal':
        conversion && points===1?'Extra point':conversion && points===2?'Two-point conversion':null;
      const label=call?call+' · '+team.school:team.school+' scores';
      const tied=awayScore===homeScore;
      const ahead=away ? old.awayScore<=old.homeScore && awayScore>homeScore :
        old.homeScore<=old.awayScore && homeScore>awayScore;
      if (call) {
        const margin=Math.max(awayScore,homeScore)+' to '+Math.min(awayScore,homeScore);
        const leader=awayScore>homeScore?visitor:host;
        const update=tied?'That ties it at '+awayScore:
          ahead?'They take the lead, '+margin:
          leader===team?'They extend the lead, '+margin:leader.school+' still leads, '+margin;
        return {label,text:score,speech:call+' for '+team.school+'. '+update+'.'};
      }
      return {label,text:score,speech:label+'. '+score+'.'};
    }
    if (quarter!==old.quarter || game.down?.label!==old.down?.label) tryFor=null;
    if (quarter!==old.quarter) return {label:period,text:score,speech:period+'. '+score+'.'};
    for (const side of ['visitor','host']) {
      const qb=game[side];
      if (qb.number!==old[side].number || qb.player!==old[side].player)
        return {label:'Quarterback change',text:introduction(qb),speech:'Now at quarterback for '+voice(qb)+'.'};
    }
    if (!game.play) return null;
    const changed=game.play.text!==old.play?.text;
    const advanced=stadiumNextDown(old.down,game.down,game.play.yards);
    if (!advanced) {
      if (!changed && old.down?.label===game.down?.label) confirmedDown=lastDown;
      return changed ? game.play : null;
    }
    // The ticker can post a result before updating the down. Consume
    // that first transition silently if the result was already called.
    // A subsequent matching advance can be a second identical play.
    confirmedDown=game.down.label;
    if (!changed && (lastDown!==old.down.label || old.down.label===game.down.label)) return null;
    return {...game.play,label:game.play.label+' · '+game.down.label,
      speech:game.play.speech+' '+game.down.speech};
  }
  observe.pause=()=>{
    pending='';
    tryFor=null;
    lastConfirmed=null;
    confirmedDown='';
  };
  return observe;
}

function installStadiumAnnouncer(roster) {
  const panel=document.getElementById('stadium-options');
  const mode=document.getElementById('stadium-mode');
  const detail=document.getElementById('stadium-detail');
  const mix=document.getElementById('stadium-mix');
  const picker=document.getElementById('stadium-voice');
  const volume=document.getElementById('stadium-volume');
  const preview=document.getElementById('stadium-preview');
  const banner=document.getElementById('stadium-call');
  const schools=new Map(roster.filter(t=>t.id).map(t=>[t.id,t]));
  const synth=window.speechSynthesis;
  const storageKey='campus26-stadium-mode';
  let preferred='', previewing=false;
  const levels=['0.25','0.5','0.75','1'];
  const voiceId=v=>JSON.stringify([v.voiceURI,v.lang,v.name]);
  try {
    preferred=localStorage.getItem('campus26-stadium-voice') || '';
    const saved=localStorage.getItem('campus26-stadium-volume');
    if (levels.includes(saved)) volume.value=saved;
  } catch {}
  let voice=null, speaking=null, timer=0, hide=0, events=stadiumEvents();
  function voices() {
    const local=mode.value==='voice' && synth ?
      synth.getVoices().filter(v=>v.localService && /^en(-|$)/i.test(v.lang)) : [];
    const previous=voice;
    voice=local.find(v=>voiceId(v)===preferred) || local.find(v=>v.lang==='en-US') || local[0];
    if (previous && (!voice || voiceId(previous)!==voiceId(voice))) dismiss();
    mix.hidden=!voice;
    picker.replaceChildren();
    if (voice) {
      picker.add(new Option('Automatic',''));
      for (const v of local) picker.add(new Option(v.name+' · '+v.lang,voiceId(v)));
      picker.value=voiceId(voice)===preferred?preferred:'';
    }
    detail.textContent=mode.value==='voice' ?
      (voice?'Local voice · '+voice.name:'No local English voice available. Captions are on.') :
      'Play Now and Dynasty introductions, offense, defense, downs and scores. Original commentary stays on.';
  }
  function dismiss() {
    clearTimeout(hide);
    banner.hidden=true;
    previewing=false;
    preview.textContent='Preview voice';
    if (speaking) { speaking=null; synth.cancel(); }
  }
  function announce(call) {
    dismiss();
    banner.firstElementChild.textContent=call.label;
    banner.lastElementChild.textContent=call.text;
    banner.hidden=false;
    hide=setTimeout(()=>{ banner.hidden=true; },8500);
    if (mode.value!=='voice' || !voice) return;
    speak(call.speech);
  }
  function speak(text) {
    try {
      const line=new SpeechSynthesisUtterance(text);
      line.voice=voice;
      line.lang=voice.lang;
      line.volume=levels.includes(volume.value)?Number(volume.value):1;
      line.onend=()=>{
        if (speaking!==line) return;
        speaking=null;
        if (previewing) dismiss();
      };
      line.onerror=()=>{
        if (speaking!==line) return;
        speaking=null;
        if (previewing) dismiss();
        detail.textContent='Voice playback failed. Captions are on.';
      };
      speaking=line;
      synth.speak(line);
    } catch {
      speaking=null;
      if (previewing) dismiss();
      detail.textContent='Voice playback failed. Captions are on.';
    }
  }
  picker.onchange=()=>{
    dismiss();
    preferred=picker.value;
    try { localStorage.setItem('campus26-stadium-voice',preferred); } catch {}
    voices();
  };
  volume.onchange=()=>{
    dismiss();
    try { localStorage.setItem('campus26-stadium-volume',volume.value); } catch {}
  };
  preview.onclick=()=>{
    if (previewing) return dismiss();
    voices();
    if (!voice || menu.hidden || document.hidden) return;
    dismiss();
    previewing=true;
    preview.textContent='Stop preview';
    speak('Touchdown! They take the lead, 20 to 17.');
  };
  function suspend() {
    events.pause();
    dismiss();
  }
  function sample() {
    if (previewing && !menu.hidden && !document.hidden) return;
    if (!Module.running || !Module._ps2web_match_database || document.hidden || !menu.hidden || settingsPaused || stateBusy) {
      suspend();
      return;
    }
    const start=Module._ps2web_match_database();
    const bytes=Module.HEAPU8.subarray(start,start+0x1bdf00);
    const game=readStadiumGame(bytes,schools);
    if (game) {
      const ticker=start-0x1db0000+0xd20000;
      game.play=stadiumPlay(Module.HEAPU8.subarray(ticker,ticker+0x10000),game.quarter,game,
        ()=>matchRosters(bytes,schools,true));
    }
    const call=events(game);
    if (call) announce(call);
  }
  function configure() {
    clearInterval(timer);
    dismiss();
    events=stadiumEvents();
    if (mode.value!=='off') timer=setInterval(sample,500);
    voices();
  }
  panel.hidden=false;
  try {
    const saved=localStorage.getItem(storageKey);
    if (saved==='voice' || saved==='captions') mode.value=saved;
  } catch {}
  mode.onchange=()=>{
    try { localStorage.setItem(storageKey,mode.value); } catch {}
    configure();
  };
  synth?.addEventListener?.('voiceschanged',voices);
  document.addEventListener('visibilitychange',suspend);
  window.addEventListener('ps2-state-restored',()=>{
    dismiss();
    events=stadiumEvents();
  });
  window.addEventListener('pagehide',suspend);
  new MutationObserver(()=>{ if (!menu.hidden || previewing) suspend(); }).observe(menu,{attributes:true,attributeFilter:['hidden']});
  configure();
}
