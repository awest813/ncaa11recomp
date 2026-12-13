// Opening names are a reference. A live row is never inferred from the
// jersey alone, since both sides of the ball can share a number.
const rosterPositions=['QB','HB','FB','WR','TE','LT','LG','C','RG','RT','LE','RE','DT','LOLB','MLB','ROLB','CB','FS','SS','K','P'];
function rosterPlayer(school,pos,number,short) {
  const full=school.fullNames?.[pos+'|'+number+'|'+short] || short;
  return {pos,number,short,full};
}

function matchRosters(bytes,schools,includeSurname=false) {
  const game=readStadiumGame(bytes,schools);
  if (!game) return [];
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  const away=game.dynasty ? game.visitor.id : view.getUint16(0x10680+14,true);
  const home=game.dynasty ? game.host.id : 1-away;
  const sides=[game.visitor,game.host].map(t=>({school:schools.get(t.id),players:[]}));
  const seen=new Set();
  const text=(p,n)=>String.fromCharCode(...bytes.subarray(p,p+n)).split('\0')[0].trim();
  for (let i=0;i<136;i++) {
    const row=game.dynasty ? 0x1bb8f0+i*68 : 0x24120+i*64;
    const id=view.getUint16(row,true);
    const team=Math.floor(id/70);
    const pos=game.dynasty ? view.getUint16(row+62,true)>>7&31 : bytes[row+59]&31;
    const number=game.dynasty ? view.getUint16(row+50,true)>>2&127 : bytes[row+49]>>1;
    if ((team!==away && team!==home) || seen.has(id) || pos>=rosterPositions.length || number>99) return [];
    seen.add(id);
    const side=sides[team===away?0:1];
    const surname=text(row+20,13);
    const name=[text(row+10,10),surname].filter(Boolean).join(' ');
    const short=/^[A-Za-z][A-Za-z. '-]*$/.test(name)?name:'';
    const player=rosterPlayer(side.school,pos,number,short);
    if (includeSurname) player.surname=surname;
    side.players.push(player);
  }
  if (game.dynasty) for (const side of sides) side.dynasty=true;
  return sides.every(s=>s.players.length===68)?sides:[];
}

function rosterKey(s) {
  return s.normalize('NFD').toLowerCase().replace(/[\u0300-\u036f. ’'#-]/g,'');
}

function openingLineup(team,players) {
  const rows=players.map(([pos,num,first,last])=>rosterPlayer(team,pos,num,first+' '+last));
  for (const [pos,number] of team.reserves || []) rows.push({pos,number,full:'',short:'',reserve:true});
  return rows;
}

const rosterSchoolKeys=new WeakMap();
function rosterIndex(schools,players) {
  const entries=[];
  for (const school of schools.values()) {
    if (players[school.id]) entries.push({school,players:openingLineup(school,players[school.id])});
  }
  return lineupIndex(entries);
}

// A loaded game gets a separate index. Keep the actual player object so
// two recruits with identical labels still link to the right roster row.
function lineupIndex(entries) {
  const rows=[];
  const keys=new Map();
  rosterSchoolKeys.set(rows,keys);
  for (const {school:team,players} of entries) {
    const schoolKey=rosterKey(team.name);
    keys.set(schoolKey,schoolKey);
    for (const alias of team.aliases || []) keys.set(rosterKey(alias),schoolKey);
    for (const p of players) {
      rows.push({...p,player:p,team,schoolKey,keys:[p.full,p.short].map(rosterKey)});
    }
  }
  return rows;
}

function filterRoster(players,unit,query) {
  // Accept the anonymous position/number labels shown by older saves.
  // In national search the preceding words can identify a school.
  const term=rosterKey(query.trim());
  const words=query.trim().replace(/#\s*(?=\d)/g,' #').trim().split(/\s+/);
  const jersey=/^#?\d{1,2}$/.test(words.at(-1)) ? Number(words.pop().replace('#','')) : null;
  const role=rosterPositions.indexOf(words.at(-1)?.toUpperCase());
  const head=role>=0 ? words.slice(0,-1) : words;
  const schoolKey=rosterKey(head.join(' '));
  const schools=rosterSchoolKeys.get(players);
  if ((jersey!==null || role>=0) && (!schoolKey || schools?.has(schoolKey))) {
    return sortedRoster(players.filter(p=>inUnit(p,unit) &&
      (!schoolKey || p.schoolKey===schools.get(schoolKey)) && (jersey===null || p.number===jersey) &&
      (role<0 || p.pos===role)));
  }
  // Keep ordinary names intact, including a first name like Cal and a
  // final initial like K. A trailing jersey number can narrow any search.
  const pool=jersey===null ? players : players.filter(p=>p.number===jersey);
  const name=words.join(' ');
  const direct=filterRosterByName(pool,unit,name,jersey===null?term:rosterKey(name));
  if (!schools) return direct;
  // A school abbreviation can also straddle a first and last name.
  // Keep exact surnames (e.g. Washington) reachable in national search.
  if (direct.length && (!schools.has(term) || direct.some(p=>
      [p.full,p.short].some(s=>s.split(/\s+/).some(part=>rosterKey(part)===term))))) return direct;
  // Longest school first so Florida State never falls back to Florida,
  // even when no player has the requested jersey or position.
  const longest=Math.max(...Array.from(schools.keys(),k=>k.length));
  for (let n=Math.min(words.length,longest); n>0; n--) {
    const key=rosterKey(words.slice(0,n).join(' '));
    if (!schools.has(key)) continue;
    const team=pool.filter(p=>p.schoolKey===schools.get(key));
    const rest=words.slice(n);
    const position=rosterPositions.indexOf(rest[0]?.toUpperCase());
    if (position>=0 && rest.length>1) {
      const label=rest.slice(1).join(' ');
      const hits=filterRosterByName(team.filter(p=>p.pos===position),unit,label,rosterKey(label));
      if (hits.length || rest[0].length>1) return hits;
    }
    const label=rest.join(' ');
    return filterRosterByName(team,unit,label,rosterKey(label));
  }
  return [];
}

function inUnit(p,unit) {
  if (unit==='offense') return p.pos<=9;
  if (unit==='defense') return p.pos>=10 && p.pos<=18;
  if (unit==='special') return p.pos>=19;
  if (unit==='unnamed') return !p.full;
  if (unit==='short') return p.full!==p.short;
  return true;
}

function filterRosterByName(players,unit,query,term) {
  // A printed initial starts the label. C. Johnson should never match
  // the last letter of Eric followed by Johnson.
  if (/^[a-z]\.\s+\S/i.test(query.trim())) {
    return sortedRoster(players.filter(p=>inUnit(p,unit) &&
      [p.full,p.short].some(name=>name[1]==='.' && rosterKey(name).startsWith(term))));
  }
  // An explicit surname separator distinguishes C-Williams from McWilliams.
  const hyphenated=query.includes('-')?query.split('-').map(rosterKey).join('-'):null;
  return sortedRoster(players.filter(p=>{
    if (!inUnit(p,unit)) return false;
    if (hyphenated) return [p.full,p.short].some(s=>s.split('-').map(rosterKey).join('-').includes(hyphenated));
    return !term || (p.keys || [p.full,p.short].map(rosterKey)).some(s=>s.includes(term));
  }));
}

function sortedRoster(players) {
  return players.sort((a,b)=>a.pos-b.pos || a.number-b.number || a.full.localeCompare(b.full) ||
    (a.team?.name || '').localeCompare(b.team?.name || ''));
}

function installLineups(plan,roster) {
  const byId=id=>document.getElementById(id);
  const schools=new Map(roster.filter(s=>s.id).map(s=>[s.id,s]));
  for (const [id,names] of Object.entries(plan.fullNames || {})) {
    schools.get(+id).fullNames={...plan.legacyNames?.[id],...names};
  }
  for (const [id,slots] of Object.entries(plan.reserves || {})) schools.get(+id).reserves=slots;
  const panel=byId('lineup'),open=byId('lineup-open'),back=byId('lineup-back');
  const school=byId('lineup-school'),unit=byId('lineup-unit'),search=byId('lineup-search');
  const list=byId('lineup-list'),pages=byId('lineup-page'),mark=byId('lineup-mark');
  const source=byId('lineup-source'),status=byId('lineup-count');
  const results=byId('lineup-results');
  const pageSize=12;
  let current=[],live=[],index=null,pairIndex=null;
  const add=(parent,tag,text)=>{
    const el=document.createElement(tag);
    el.textContent=text;
    parent.append(el);
    return el;
  };
  function render() {
    list.replaceChildren();
    const start=Number(pages.value)*pageSize;
    const pageRows=current.slice(start,start+pageSize);
    list.style.setProperty('--roster-rows',String(Math.max(1,Math.ceil(pageRows.length/2))));
    for (const p of pageRows) {
      const row=add(list,'li','');
      add(row,'b','#'+p.number);
      add(row,'span',rosterPositions[p.pos]);
      const label=rosterPositions[p.pos]+' #'+p.number;
      const name=add(row,'div',p.full || (p.reserve?'Unnamed reserve':'Unnamed player'));
      if (p.reserve) add(name,'small','Original game slot');
      else if (!p.full) add(name,'small','In game · '+label);
      if (p.team) {
        const link=add(name,'button',p.team.name);
        link.type='button';
        link.setAttribute('aria-label','Open '+p.team.name+' roster at '+(p.full || label));
        if (byId('guide-marks')?.content && Number.isInteger(p.team.slot)) {
          const icon=document.createElement('i');
          icon.setAttribute('aria-hidden','true');
          icon.style.backgroundPosition=-(p.team.slot%16)*18+'px '+(-Math.floor(p.team.slot/16)*18)+'px';
          link.prepend(icon);
        }
        link.onclick=()=>{
          const query=search.value,filter=unit.value,page=pages.value,offset=current.indexOf(p)-start;
          const origin=school.value;
          const paired=origin==='both';
          school.value=paired?'live-'+live.findIndex(s=>s.school===p.team):String(p.team.id);
          reset();
          results.hidden=false;
          results.onclick=()=>{
            results.hidden=true;
            results.onclick=null;
            school.value=origin;
            search.value=query;
            unit.value=filter;
            update();
            pages.value=page;
            render();
            list.children[offset]?.querySelector('button')?.focus();
          };
          const i=paired?current.indexOf(p.player):current.findIndex(q=>q.pos===p.pos && q.number===p.number && q.short===p.short);
          if (i<0) return;
          pages.value=String(Math.floor(i/pageSize));
          render();
          const selected=list.children[i%pageSize];
          selected.tabIndex=-1;
          selected.focus();
        };
      }
      if (p.short!==p.full) add(name,'small','In game · '+p.short);
      if (!p.full) name.className='unnamed';
    }
    status.textContent=current.length ? (start+1)+'–'+Math.min(current.length,start+pageSize)+' of '+current.length+(current.length===1?' player':' players') : 'No matching players';
    if (!current.length) {
      const prompt=school.value==='all' && !rosterKey(search.value.trim()) && unit.value==='all';
      if (prompt) status.textContent='All 120 schools';
      add(list,'li',prompt?'Search all opening rosters by name, number or position. Try LSU #2 or USF Van Buren.':'Try another name, number or group.').className='empty';
    }
    menu.scrollTop=0;
  }
  function update() {
    const all=school.value==='all',both=school.value==='both';
    const match=school.value.startsWith('live-');
    const side=match && live[Number(school.value.slice(5))];
    const team=match?side.school:schools.get(+school.value);
    if (both) {
      pairIndex ??= lineupIndex(live);
      current=filterRoster(pairIndex,unit.value,search.value);
    } else if (all) {
      const browse=unit.value!=='all' || rosterKey(search.value.trim());
      if (browse && !index) index=rosterIndex(schools,plan.players);
      current=browse?filterRoster(index,unit.value,search.value):[];
    } else {
      const rows=match?side.players:openingLineup(team,plan.players[team.id]);
      current=filterRoster(rows,unit.value,search.value);
    }
    const active=both?live[0]:side;
    source.textContent=active?(active.dynasty?'Dynasty · Loaded game':'Play Now · Loaded game'):all?'2026 · All opening rosters':'2026 · Opening roster';
    mark.hidden=all || both || !byId('guide-marks')?.content || !Number.isInteger(team.slot);
    if (!mark.hidden) mark.style.backgroundPosition=-(team.slot%16)*48+'px '+(-Math.floor(team.slot/16)*48)+'px';
    search.placeholder=both?'School, name, number or QB':all?'Name, LSU #2, USF Van Buren':'Name, number or QB #10';
    const count=Math.ceil(current.length/pageSize);
    pages.replaceChildren();
    for (let i=0;i<count;i++) pages.add(new Option('Page '+(i+1)+' of '+count,i));
    pages.hidden=count<=1;
    render();
  }
  function reset() {
    results.hidden=true;
    results.onclick=null;
    search.value='';
    unit.value='all';
    update();
  }
  open.hidden=false;
  open.onclick=()=>{
    live=[];
    pairIndex=null;
    if (Module.running && settingsPaused && !stateBusy && Module._ps2web_match_database) {
      const p=Module._ps2web_match_database();
      if (p) live=matchRosters(Module.HEAPU8.subarray(p,p+0x1bdf00),schools);
    }
    school.replaceChildren();
    const group=label=>{
      const node=document.createElement('optgroup');
      node.label=label;
      school.append(node);
      return node;
    };
    if (live.length) {
      const games=group('Loaded game');
      live.forEach((s,i)=>games.append(new Option(s.school.name+(i?' · Home':' · Away'),'live-'+i)));
      games.append(new Option('Both teams · Loaded game','both'));
    }
    const reference=group('2026 opening rosters');
    reference.append(new Option('All schools','all'));
    for (const team of schools.values()) if (plan.players[team.id]) reference.append(new Option(team.name,team.id));
    const guide=roster[Number(byId('season-school').value)];
    if (!live.length && plan.players[guide?.id]) school.value=String(guide.id);
    reset();
    panel.hidden=false;
    school.focus({preventScroll:true});
  };
  back.onclick=()=>{
    panel.hidden=true;
    results.onclick=null;
    live=[];
    pairIndex=null;
    index=null;
    current=[];
    list.replaceChildren();
    open.focus();
  };
  school.onchange=reset;
  unit.onchange=search.oninput=update;
  pages.onchange=render;
}
