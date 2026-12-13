// Preserve native week and game numbers. These are also indexed outside SCHD.
// Start with twelve perfect matchings. Split crossovers to supply the native
// number of FCS visits, then trade alternating paths to fill shorter weeks.
function dynastyWeeks(plan, year, counts) {
  const fail=()=>{ throw Error('This season’s game counts do not fit the Dynasty schedule.'); };
  if (counts.length!==15 || counts.some(n=>n<0 || n>90)) fail();
  if (!year && plan.openingWeeks?.length===counts.length &&
      plan.openingWeeks.every((games,i)=>games.length===counts[i])) {
    return plan.openingWeeks.map(games=>games.map(([away,home])=>[away,home]));
  }
  const total=counts.reduce((a,b)=>a+b,0);
  const byLeague=new Map();
  for (const [id,[league]] of Object.entries(plan.membership)) {
    if (!byLeague.has(league)) byLeague.set(league,[]);
    byLeague.get(league).push(+id);
  }
  // Rotate the teams within each league without changing its size or the
  // original number of home dates. Reverse host and visitor every other year.
  const rotate={};
  for (const group of byLeague.values()) {
    group.forEach((id,i)=>rotate[id]=group[(i+year)%group.length]);
  }
  const rounds=plan.rounds.map(pairs=>pairs.map(([a,h])=>
    year%2 ? [rotate[h],rotate[a]] : [rotate[a],rotate[h]]));
  const weeks=counts.map(()=>[]);
  const hosts=new Set();
  const extra=total-720;
  if (extra<0 || extra>55) fail();
  const order=counts.map((_,i)=>i);
  const biggest=order.slice().sort((a,b)=>counts[b]-counts[a] || a-b).slice(0,2);
  order.splice(0,15,...biggest,...order.filter(i=>!biggest.includes(i)));
  const first=Math.max(counts[order[0]]-60,Math.ceil(extra/2));
  const split=[first,extra-first];
  if (first>extra || counts[order[1]]>60+split[1]) fail();
  for (let side=0;side<2;side++) {
    const ordered=plan.openingOrder[side].map(i=>rounds[side][i]);
    rounds[side]=side ? ordered.reverse() : ordered;
  }
  for (const [w,pairs] of rounds.entries()) {
    const week=weeks[order[w]];
    for (const [a,h] of pairs) {
      if (split[w]>0 && !hosts.has(a) && !hosts.has(h)) {
        for (const home of [a,h]) {
          week.push([plan.visitors[(hosts.size+year)%plan.visitors.length],home]);
          hosts.add(home);
        }
        split[w]--;
      } else week.push([a,h]);
    }
  }
  if (hosts.size!==2*extra) fail();
  for (const [target,size] of counts.entries()) {
    while (weeks[target].length<size) {
      const source=weeks.findIndex((games,i)=>games.length>counts[i] && games.length>weeks[target].length);
      if (source<0) fail();
      const lists=[weeks[source],weeks[target]];
      const maps=lists.map(games=>new Map(games.flatMap(g=>[[g[0],g],[g[1],g]])));
      let moved=false;
      for (const start of [...maps[0].keys()].sort((a,b)=>a-b)) {
        if (maps[1].has(start)) continue;
        const path=[];
        let team=start, side=0;
        while (maps[side].has(team)) {
          const pair=maps[side].get(team);
          path.push(pair);
          team=pair[0]===team ? pair[1] : pair[0];
          side^=1;
        }
        if (side===1) {
          path.forEach((pair,i)=>{
            const from=lists[i%2];
            from.splice(from.indexOf(pair),1);
            lists[1-i%2].push(pair);
          });
          moved=true;
          break;
        }
      }
      if (!moved) fail();
    }
  }
  return weeks;
}

// US SLUS_219.32. Edit a detached, paused PS2STATE snapshot, never the live heap.
// Locate the live database by schema. The disc also leaves stale templates in RAM.
function dynastyTables(bytes, stock=false) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const word = p => view.getUint32(p,true);
  const short = p => view.getUint16(p,true);
  const tag = p => String.fromCharCode(...bytes.subarray(p,p+4));
  const ram = stock ? -0x1f8a940 : 0x5b4, limit = ram + 0x2000000;
  function requireLayout(ok, reason = 'Unsupported Dynasty layout. No changes applied.') {
    if (!ok) throw Error(reason);
  }
  if (stock) requireLayout(bytes.length===limit);
  else requireLayout(bytes.length > limit && tag(0) === 'PS2S' && tag(12) === 'ee\x00\x00');
  const schema = stock ? {PLAY:[52,8400,8160],DCHT:[4,10560,8092]} : {PLAY:[56,8470,8160],DCHT:[4,10736,8092],COCH:[108,227,211],TEAM:[184,446,201],STTM:[12,217,201],CONF:[28,25,25],
    SCHD:[16,813,801],BOWL:[60,40,38],SEAI:[20,1,1]};
  const tables = {};
  for (let p=ram+(stock ? 0x1ff53bc : 0x1000000); p<limit-48; p+=4) {
    if (stock && p!==ram+0x1ff53bc && p!==ram+0x1fffeac) continue;
    const first = bytes[p];
    if (first!==80 && first!==68 && first!==84 && first!==83 && first!==67 && first!==66) continue;
    const key = tag(p);
    if (!Object.hasOwn(schema,key)) continue;
    const [stride,cap,initial] = schema[key];
    const n=short(p+40), deleted=short(p+42);
    if (key==='SCHD' ? n<758 || n>cap : n!==initial+deleted) continue;
    if (word(p+4)!==stride || short(p+38)!==cap || deleted>16 || (!deleted && short(p+44)!==65535)) continue;
    const start = ram + word(p-8);
    if (key==='CONF' && tag(start+4)!=='ACC\x00') continue;
    requireLayout(start>=Math.max(0,ram) && start+stride*cap<=limit && !tables[key]);
    const fields = {};
    for (let j=0;j<bytes[p+46];j++) {
      const q=p+48+16*j;
      fields[tag(q+8)] = [word(q),word(q+4),word(q+12)];
    }
    function field(i,name,value) {
      const [type,offset,bits]=fields[name] || [];
      requireLayout(i>=0 && i<n && offset+bits<=stride*8);
      const pos=start+stride*i+(offset>>3);
      if (type===0) {
        const allowed = key==='CONF' && name==='CNAM' && bits===160 ||
          key==='BOWL' && name==='BNME' && bits===368 ||
          key==='TEAM' && name==='TDNA' && bits===176 ||
          key==='TEAM' && name==='TMNA' && bits===144 ||
          key==='TEAM' && name==='TSNA' && bits===56 && value===undefined ||
          key==='COCH' && (name==='CLFN' && bits===80 || name==='CLLN' && bits===104);
        requireLayout(allowed && !(offset%8));
        const length=bits/8;
        if (value!==undefined) {
          requireLayout(value.length<length && [...value].every(ch=>ch.charCodeAt(0)<=255));
          bytes.fill(0,pos,pos+length);
          bytes.set(Uint8Array.from(value,ch=>ch.charCodeAt(0)),pos);
        }
        return String.fromCharCode(...bytes.subarray(pos,pos+length)).split('\x00')[0];
      }
      requireLayout(type===3 && bits>0 && bits<=16);
      const mask=(1<<bits)-1, shift=offset%8;
      const previous=word(pos);
      if (value!==undefined) {
        requireLayout(Number.isInteger(value) && value>=0 && value<=mask);
        view.setUint32(pos,(previous & ~(mask<<shift)) | (value<<shift),true);
      }
      return (previous>>>shift)&mask;
    }
    field.count=n;
    tables[key]=field;
  }
  requireLayout(Object.keys(schema).every(key=>['COCH','PLAY','DCHT'].includes(key) || tables[key]),'Open a standard Dynasty after preseason.');
  return {...tables,requireLayout};
}

function scheduleFingerprint({SEAI,SCHD}) {
  let key=2166136261 ^ SEAI(0,'SEYR');
  for (let i=0;i<SCHD.count;i++) {
    const pair=SCHD(i,'GATG') | SCHD(i,'GHTG')<<9 | SCHD(i,'SEWN')<<18;
    key=Math.imul(key^pair,16777619);
  }
  return (key|1)>>>0;
}

// BIDX stays stable when the native calendar changes dates across seasons.
// Slots 32–36 belong to conference championships.
const dynastyBowlNames=[
  '68 Ventures Bowl','Las Vegas Bowl','Armed Forces Bowl','Arizona Bowl',
  'Pinstripe Bowl','Texas Bowl','Famous Idaho Potato Bowl','Cactus Bowl',
  'Pop-Tarts Bowl','Music City Bowl','Liberty Bowl','Sun Bowl','Peach Bowl',
  'Holiday Bowl','Alamo Bowl','Poinsettia Bowl','Independence Bowl','Cotton Bowl',
  'ReliaQuest Bowl','Gator Bowl','Citrus Bowl','Birmingham Bowl','New Mexico Bowl',
  'Gasparilla Bowl','Military Bowl','Rose Bowl','Fiesta Bowl','Sugar Bowl',
  'Orange Bowl','New Orleans Bowl',"Hawai'i Bowl","Duke's Mayo Bowl"
];
dynastyBowlNames[37]='National Championship';

// The frontend loads trophy names separately from Dynasty's BOWL rows.
// The trophy case is shared across seasons. Use permanent event identities,
// never a temporary seed, playoff game number or a team's current record.
const bowlAwardIds=[19,25,34,33,26,21,22,24,38,27,14,37,31,20,13,35,
  23,15,30,18,17,112,113,115,116,32,16,36,29,28,79,80];
const dynastyAwardOffset=0x80275fa8;
const dynastyAwardSize=0x8027e8f0-dynastyAwardOffset;

function awardChecksum(data) {
  // The table uses the non-reflected CRC-32 with no final inversion.
  let crc=0xffffffff;
  for (const byte of data) {
    crc^=byte<<24;
    for (let i=0;i<8;i++) crc=(crc<<1)^((crc>>>31)*0x04c11db7);
  }
  return crc>>>0;
}

async function dynastyAwards(source,digest) {
  if (source.length!==dynastyAwardSize ||
      await digest(source)!=='0cf9634f283856310bc4c724777560aa3ad6710ef7c3837a69a71316865988ed') return null;
  const data=new Uint8Array(source);
  const view=new DataView(data.buffer);
  const end=data.length-4;
  const events=new Map(bowlAwardIds.map((id,i)=>[id,dynastyBowlNames[i]]));
  events.set(1,dynastyBowlNames[37]);
  const leagues=['ACC','Big Ten','Big 12','American','CUSA','MAC','Mountain West','Pac-12','SEC','Sun Belt'];
  for (const [i,name] of leagues.entries()) events.set(i+2,name+' Championship');
  function write(pos,width,text) {
    if (text.length>=width || /[^ -~]/.test(text)) throw Error('Invalid award text');
    data.fill(0,pos,pos+width);
    for (let i=0;i<text.length;i++) data[pos+i]=text.charCodeAt(i);
  }
  for (let pos=196;pos<end;pos+=312) {
    const id=(view.getUint16(pos+306,true)>>>6)&127;
    const name=events.get(id);
    if (!name) continue;
    events.delete(id);
    write(pos,50,name);
    const description=id===1?'Awarded to the national champion.':
      id<=11?'Awarded to the '+leagues[id-2]+' football champion.':
      'Awarded to the winner of the '+name+'.';
    write(pos+50,255,description);
  }
  if (events.size) return null;
  view.setUint32(end,awardChecksum(data.subarray(36,end)),true);
  return data;
}

// Install before read-ahead, so both the worker and asynchronous paths
// see the same data even on a partial sector read. Keep the ISO immutable.
async function prepareDynastyAwards(mod,read,digest) {
  if (mod.discBoot?.id!=='SLUS_219.32') return;
  const at=dynastyAwardOffset,end=at+dynastyAwardSize;
  const file=mod.discFile,url=mod.discUrl;
  const data=await dynastyAwards(await read(file,url,at,dynastyAwardSize),digest);
  if (!data) return;
  if (file) {
    mod.discFile=new Blob([file.slice(0,at),data,file.slice(end)]);
  } else {
    mod.discReadAhead=async (offset,size)=>{
      const bytes=await read(null,url,offset,size);
      const lo=Math.max(at,offset),hi=Math.min(end,offset+bytes.length);
      if (lo>=hi) return bytes;
      const result=new Uint8Array(bytes);
      result.set(data.subarray(lo-at,hi-at),lo-offset);
      return result;
    };
  }
}

// Conference pairings in the published 2026–27 NCAA bowl schedule.
// These are preferences, not contractual bids. Use the displayed event
// name because reserving playoff dates can move it to another native slot.
const dynastyBowlLeagues=new Map([
  ['68 Ventures','Sun Belt','MAC'], ['Las Vegas','Big Ten','SEC'],
  ['Armed Forces','American','Mountain West'], ['Arizona','MAC','Mountain West'],
  ['Pinstripe','ACC','Big Ten'], ['Texas','Big 12','SEC'],
  ['Famous Idaho Potato','MAC','Pac-12'], ['Cactus','Big Ten','Big 12'],
  ['Pop-Tarts','ACC','Big 12'], ['Music City','Big Ten','SEC'],
  ['Liberty','Big 12','SEC'], ['Sun','ACC','Big Ten'],
  ['Holiday','ACC','Big 12'], ['Alamo','Big 12','Big Ten'],
  ['Poinsettia','ACC','Pac-12'], ['Independence','Big 12','Big Ten'],
  ['ReliaQuest','SEC','Big Ten'], ['Gator','ACC','SEC'],
  ['Citrus','SEC','Big Ten'], ['Birmingham','American','SEC'],
  ['New Mexico','Mountain West','American'], ['Gasparilla','SEC','Big 12'],
  ['Military','ACC','American'], ['New Orleans','CUSA','Sun Belt'],
  ["Hawai'i",'Mountain West','Pac-12'], ["Duke's Mayo",'ACC','Big Ten']
].map(([name,a,b])=>[name+' Bowl',[a,b]]));

function dynastyInvitations(events,eligible,teams,results) {
  // Keep the same 44 invitees regardless of which playoff sites are chosen.
  const retained=new Set(events.flatMap(e=>e.original).filter(id=>eligible.includes(id)));
  const available=eligible.filter(id=>!retained.has(id));
  const slots=events.flatMap(e=>e.original.map(id=>retained.has(id)?id:available.shift()));
  if (eligible.length!==slots.length || new Set(eligible).size!==eligible.length ||
      new Set(slots).size!==slots.length || slots.some(id=>!teams.has(id)) || available.length)
    throw Error('Invalid non-playoff invitations.');
  const played=new Set();
  for (const [,a,h,final] of results) if (final) {
    played.add(a*512+h);
    played.add(h*512+a);
  }
  const preferred=events.map(e=>dynastyBowlLeagues.get(e.title) || []);
  // A repeat costs more than all conference conflicts. Each conference
  // conflict outweighs all missed preferences, then preserve native bids.
  function cost(i,a,h) {
    const x=teams.get(a).league,y=teams.get(h).league;
    const [left,right]=preferred[i];
    const matches=Math.max(Number(x===left)+Number(y===right),Number(x===right)+Number(y===left));
    const old=events[i].original;
    return 65536*Number(played.has(a*512+h)) + 2048*Number(x===y && x!=='Independent') +
      45*(2-matches) + Number(!old.includes(a)) + Number(!old.includes(h));
  }
  // Compare exchanges in fixed schedule order. Only strict improvements
  // are applied, so even an impossible conference mix terminates.
  for (;;) {
    let gain=0, first, second;
    const costs=events.map((_,i)=>cost(i,slots[2*i],slots[2*i+1]));
    for (let i=0;i<slots.length;i++) for (let j=(i|1)+1;j<slots.length;j++) {
      const a=i>>1,b=j>>1;
      const delta=costs[a]+costs[b]-cost(a,slots[j],slots[i^1])-cost(b,slots[i],slots[j^1]);
      if (delta>gain) { gain=delta; first=i; second=j; }
    }
    if (!gain) return events.map((_,i)=>slots.slice(2*i,2*i+2));
    [slots[first],slots[second]]=[slots[second],slots[first]];
  }
}

// Seed order for the quarterfinals, then the two semifinal paths.
// Native game numbers follow bracket order (1,4,2,3), not selection order.
const dynastySiteGames=[4,6,7,5,8,9];
const dynastySites=['Peach','Fiesta','Cotton','Rose','Orange','Sugar'];
function dynastySiteOrder(sites) {
  if (!Array.isArray(sites) || sites.length!==6) return null;
  const order=Array.from(sites,site=>dynastySites.indexOf(site));
  return new Set(order).size===6 && order.every((k,i)=>k>=0 && (i<4)===(k<4)) ? order : null;
}

function dynastyPickSite(sites,pick,site) {
  const other=sites.indexOf(site);
  if (!dynastySiteOrder(sites) || ![0,1,2,4].includes(pick) || other<pick || (pick<4)!==(other<4))
    throw Error('Choose an available playoff bowl.');
  const next=sites.slice();
  [next[pick],next[other]]=[next[other],next[pick]];
  return next;
}

// Original stadium IDs by BIDX for the US 32-bowl calendar. Conference
// titles and the rotating national championship have separate venue rules.
const dynastyBowlStadiums=[
  163,159,167,145,164,152,156,158,162,165,160,177,170,180,144,175,
  157,148,169,153,147,245,246,250,251,173,248,176,168,166,185,186
];

// Native BLGO values are relative to UIS_TMLO slot 348. The retired
// International Bowl slot is free on this calendar.
const dynastyBowlLogos=[
  19,16,23,5,20,9,13,15,18,21,17,31,26,12,4,29,
  14,7,25,10,6,35,36,38,39,28,8,30,24,22,11,32
];
const dynastyFirstRoundLogo=37;
// BMFD indexes the field artwork independently of the venue and UI crest.
const dynastyBowlMidfields=[
  164,160,168,148,165,153,157,159,163,166,161,178,171,156,147,176,
  158,151,170,154,150,237,238,242,241,174,152,177,169,167,155,173
];

function assignPostseasonVenues(scheduled,games,BOWL,SCHD,TEAM,ids) {
  // Do not partially move a customized set of stadiums. All 32 bowl
  // identities must still match their unmodified venue assignments.
  const rows=scheduled.filter(g=>BOWL(g.b,'BIDX')!==37);
  if (rows.length!==32 || rows.some(({b})=>BOWL(b,'SGID')!==dynastyBowlStadiums[BOWL(b,'BIDX')])) return;
  const stockLogos=rows.every(({b})=>BOWL(b,'BLGO')===dynastyBowlLogos[BOWL(b,'BIDX')]);
  let stockFields=rows.every(({b})=>BOWL(b,'BMFD')===dynastyBowlMidfields[BOWL(b,'BIDX')]);
  const venues=[];
  for (const g of rows) {
    const i=games.indexOf(g);
    let stadium,midfield,logo=dynastyFirstRoundLogo;
    if (i>=0 && i<4) {
      const host=SCHD(g.i,'GHTG');
      const row=ids.get(host);
      if (row===undefined || TEAM(row,'TOID')!==host) return;
      stadium=TEAM(row,'SGID');
      midfield=TEAM(row,'TMFL');
      if (!Number.isInteger(midfield) || midfield<0 || midfield>242) stockFields=false;
      if (!Number.isInteger(stadium) || stadium<0 || stadium>=255) return;
    } else {
      // Follow the actual post-draw label, including any displaced
      // non-playoff bowl. The week and game keys must never move.
      const label=BOWL(g.b,'BNME').replace(/^P\d{2} (?:QF|SF) - /,'');
      const site=dynastyBowlNames.indexOf(label);
      stadium=dynastyBowlStadiums[site];
      logo=dynastyBowlLogos[site];
      midfield=dynastyBowlMidfields[site];
      if (stadium===undefined) return;
    }
    venues.push([g.b,stadium,logo,midfield]);
  }
  for (const [b,stadium,logo,midfield] of venues) {
    BOWL(b,'SGID',stadium);
    if (stockLogos) BOWL(b,'BLGO',logo);
    if (stockFields) BOWL(b,'BMFD',midfield);
  }
}

function restorePostseasonVenues(BOWL,TEAM,ids) {
  const campuses=new Set(Array.from(ids.values(),i=>TEAM(i,'SGID')));
  const matches=[];
  for (let b=0;b<BOWL.count;b++) {
    const original=dynastyBowlStadiums[BOWL(b,'BIDX')];
    if (original===undefined) continue;
    const title=BOWL(b,'BNME'),current=BOWL(b,'SGID');
    const campus=/^P0[1-4] R1 - First Round$/.test(title);
    const label=title.replace(/^P\d{2} (?:QF|SF) - /,'');
    const site=dynastyBowlNames.indexOf(label);
    const venueMatches=campus ? campuses.has(current) : dynastyBowlStadiums[site]===current;
    const logoMatches=BOWL(b,'BLGO')===(campus ? dynastyFirstRoundLogo : dynastyBowlLogos[site]);
    const field=BOWL(b,'BMFD');
    const fieldMatches=campus ?
      Array.from(ids.values()).some(i=>TEAM(i,'SGID')===current && TEAM(i,'TMFL')===field) :
      dynastyBowlMidfields[site]===field;
    matches.push({b,original,campus,venueMatches,logoMatches,fieldMatches});
  }
  // A legacy playoff only changed the labels. Never infer a venue edit
  // from a single name or an isolated custom stadium.
  if (matches.length!==32 || matches.filter(row=>row.campus).length!==4) return;
  if (matches.every(row=>row.venueMatches))
    for (const {b,original} of matches) BOWL(b,'SGID',original);
  if (matches.every(row=>row.fieldMatches))
    for (const {b} of matches) BOWL(b,'BMFD',dynastyBowlMidfields[BOWL(b,'BIDX')]);
  if (matches.every(row=>row.logoMatches))
    for (const {b} of matches) BOWL(b,'BLGO',dynastyBowlLogos[BOWL(b,'BIDX')]);
}

function dynastyDraw(scheduled,BOWL,SCHD,rules) {
  const order=dynastySiteOrder(rules.sites ?? dynastySites);
  rules.check(order,'Invalid playoff bowl choices.');
  const names=new Map(scheduled.map(g=>[g,dynastyBowlNames[BOWL(g.b,'BIDX')]]));
  rules.check(![...names.values()].includes(undefined) && new Set(names.values()).size===33,
    'Unsupported bowl identities.');
  const games=[];
  // Reserve matching native slots first. Some years the Cotton Bowl falls
  // a week late. Exchange labels only, keeping all native schedule keys.
  const targets=rules.paths.map(([, ,site],i)=>i<4?null:i===10?dynastyBowlNames[37]:site.split(' · ')[1]+' Bowl');
  for (const [date,n] of [[18,4],[19,4],[20,2],[21,1]]) {
    const rows=scheduled.filter(g=>g.week===date).sort((a,b)=>SCHD(a.i,'SGNM')-SCHD(b.i,'SGNM'));
    rules.check(rows.length>=n,'Insufficient bowl slots for this calendar.');
    const picks=targets.slice(games.length,games.length+n).map(name=>rows.find(g=>names.get(g)===name));
    const spare=rows.filter(g=>!picks.includes(g)).sort((a,b)=>
      Number(targets.includes(names.get(a)))-Number(targets.includes(names.get(b))));
    games.push(...picks.map(g=>g || spare.shift()));
  }
  for (const [i,name] of targets.entries()) if (name) {
    const donor=scheduled.find(g=>names.get(g)===name);
    rules.check(donor,'Missing playoff bowl.');
    names.set(donor,names.get(games[i]));
    names.set(games[i],name);
  }
  // Permute only the reserved games within each round. Keep every
  // other invitation and each native date key in place.
  const reserved=dynastySiteGames.map(i=>games[i]);
  dynastySiteGames.forEach((i,k)=>{ games[i]=reserved[order[k]]; });
  for (const [g,name] of names) {
    const i=games.indexOf(g);
    const round=i<4?'R1':i<8?'QF':i<10?'SF':'NC';
    const label=i<0?name:'P'+String(i+1).padStart(2,'0')+' '+round+' - '+(i<4?'First Round':name);
    BOWL(g.b,'BNME',label);
  }
  return games;
}

// Only the 120 active assignments have team IDs. The remaining rows
// include vacant positions and deleted records. Never rename those slots.
function coachPlaceholder(TEAM,index,id) {
  const short={64:'UNT',72:'Ok St'}[id] || TEAM(index,'TSNA');
  return short+' Coach';
}

function openingCoaches({COCH,TEAM,requireLayout},ids,plan) {
  requireLayout(COCH,'Unrecognized opening staff. The season was left unchanged.');
  const assigned=new Set(), edits=[];
  for (let i=0;i<COCH.count;i++) {
    const id=COCH(i,'TGID');
    if (!ids.has(id) || !plan.membership[id]) continue;
    requireLayout(!assigned.has(id),'Duplicate coach assignment. The season was left unchanged.');
    assigned.add(id);
    if (COCH(i,'CLFN') || COCH(i,'CLLN')!==coachPlaceholder(TEAM,ids.get(id),id)) continue;
    const names=plan.coaches[id];
    requireLayout(names?.length===2 && names.every((name,k)=>typeof name==='string' &&
      /^[ -~]+$/.test(name) && name.length<=(k?12:9)));
    edits.push([i,...names]);
  }
  requireLayout(assigned.size===120,'The opening staff is incomplete. The season was left unchanged.');
  for (const [i,first,last] of edits) {
    COCH(i,'CLFN',first);
    COCH(i,'CLLN',last);
  }
  return edits.length;
}

// In the US roster database each letter occupies six bits. Name fields are
// interleaved with one another and gameplay flags, so write individual fields.
const dynastyLetters="\0abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-'. ";
const playerFields=Array.from({length:23},(_,i)=>(i<10?'PF':'PL')+String(i<10?i+1:i-9).padStart(2,'0'));
function openingPlayers({PLAY,DCHT,requireLayout},plan) {
  requireLayout(PLAY && DCHT && PLAY.count===8160,'Expected an original Year 1 roster.');
  const depth=new Map();
  for (let i=0;i<DCHT.count;i++)
    depth.set(DCHT(i,'PGID')*32+DCHT(i,'PPOS'),DCHT(i,'ddep'));
  const groups=new Map(),seen=new Set(),custom=new Set();
  for (let i=0;i<PLAY.count;i++) {
    const id=PLAY(i,'PGID'),team=Math.floor(id/70),pos=PLAY(i,'PPOS');
    requireLayout(plan.membership[team] && !seen.has(id) && pos<=20,'Unsupported player assignments.');
    seen.add(id);
    // Leave an entire customized team alone so another player's number or
    // depth role cannot collide with a protected name.
    if (PLAY(i,'PF01') || PLAY(i,'PL01')) custom.add(team);
    const key=team*32+pos;
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push({i,id,rank:depth.get(id*32+pos)??9,overall:PLAY(i,'POVR')});
  }
  for (const rows of groups.values())
    rows.sort((a,b)=>b.rank-a.rank || a.overall-b.overall || b.id-a.id);
  let count=0;
  for (const [team,players] of Object.entries(plan.players)) {
    if (custom.has(+team)) continue;
    for (const [pos,number,first,last] of players) {
      const row=groups.get(team*32+pos)?.pop();
      requireLayout(row && Number.isInteger(number) && number>=0 && number<=99 &&
        /^[A-Za-z. '-]{1,9}$/.test(first) && /^[A-Za-z. '-]{1,12}$/.test(last),'Invalid opening depth chart.');
      const name=first.padEnd(10,'\0')+last.padEnd(13,'\0');
      for (let j=0;j<name.length;j++) PLAY(row.i,playerFields[j],dynastyLetters.indexOf(name[j]));
      PLAY(row.i,'PJEN',number);
      count++;
    }
  }
  return count;
}

// Play Now can request the entire roster during one browser refresh. Pack
// the US 52-byte layout before boot, then match the live depth chart only
// after both table fingerprints have passed. Dynasty uses a different layout.
function prepareOpeningRoster(plan) {
  const offsets=[36,54,72,90,102,114,126,138,150,24,42,60,78,96,108,120,132,144,156,30,48,66,84];
  const names=new Uint8Array(8156*19);
  const positions=new Uint16Array(8156);
  let count=0;
  for (const [team,players] of Object.entries(plan.players)) {
    for (const [pos,number,first,last] of players) {
      if (!plan.membership[team] || !Number.isInteger(pos) || pos<0 || pos>20 ||
          !Number.isInteger(number) || number<0 || number>99 ||
          !/^[A-Za-z. '-]{1,9}$/.test(first) || !/^[A-Za-z. '-]{1,12}$/.test(last))
        throw Error('Invalid opening depth chart.');
      const base=count*19;
      const name=first.padEnd(10,'\0')+last.padEnd(13,'\0');
      for (let i=0;i<offsets.length;i++) {
        const bit=offsets[i]-24;
        const at=base+(bit>>3), code=dynastyLetters.indexOf(name[i])<<(bit&7);
        names[at]|=code;
        names[at+1]|=code>>8;
      }
      names[base+18]=number;
      positions[count++]=team*32+pos;
    }
  }
  if (count!==positions.length) throw Error('Incomplete Play Now roster.');
  return {names,positions};
}

function writeOpeningRoster(bytes,view,{names,positions}) {
  // Depth uses 0..7, with unlisted players ranked after every starter.
  const depth=new Uint8Array(65536*32);
  for (let i=0;i<8092;i++) {
    const row=view.getUint32(0x1ff5970-0x1f8a940+4*i,true);
    depth[(row&65535)*32+((row>>>16)&31)]=8-((row>>>21)&7);
  }
  // Each team and position has a short list. Insert by depth, overall,
  // then lower player ID, matching openingPlayers without object sorting.
  const heads=new Uint16Array(512*32), next=new Uint16Array(8161);
  const scores=new Uint32Array(8161);
  for (let i=1,p=0;i<=8160;i++,p+=52) {
    const id=view.getUint16(p,true), pos=(view.getUint16(p+46,true)>>>7)&31;
    const key=Math.floor(id/70)*32+pos;
    const overall=(bytes[p+45]>>>1)&31;
    const score=((depth[id*32+pos]*32+overall)<<16)+(65535-id);
    scores[i]=score;
    let prev=0, at=heads[key];
    while (at && scores[at]>score) { prev=at; at=next[at]; }
    next[i]=at;
    if (prev) next[prev]=i;
    else heads[key]=i;
  }
  for (let i=0;i<positions.length;i++) {
    const key=positions[i], row=heads[key];
    if (!row) return 0;
    heads[key]=next[row];
    const p=(row-1)*52, base=i*19;
    for (let j=0;j<17;j++) bytes[p+3+j]=names[base+j];
    bytes[p+20]=(bytes[p+20]&0xfc)|names[base+17];
    bytes[p+37]=(bytes[p+37]&0x80)|names[base+18];
  }
  return positions.length;
}

// The exhibition database uses 52-byte records. Only the exact US release
// with untouched player and depth data qualifies. Reject stale Dynasty
// fragments, including tables with correct counts but different pointers.
function applyOpeningRoster(live,plan,prepared) {
  const bytes=live.slice();
  const base=0x1f8a940;
  const view=new DataView(bytes.buffer);
  for (const [header,data,size,count,fields,layout,contents] of [
    [0x1ff53bc,base,52,8160,86,0xf6ed451f,0x338fee1c],
    [0x1fffeac,0x1ff5970,4,8092,3,0xf97a39d6,0x88648599]
  ]) {
    const p=header-base;
    if (view.getUint32(p-8,true)!==data || bytes[p+46]!==fields) return 0;
    for (const [offset,length,expected] of [[p+48,16*fields,layout],[data-base,size*count,contents]]) {
      let hash=2166136261;
      for (let i=offset;i<offset+length;i++) hash=Math.imul(hash^bytes[i],16777619);
      if ((hash>>>0)!==expected) return 0;
    }
  }
  const {PLAY,DCHT}=dynastyTables(bytes,true);
  if (PLAY?.count!==8160 || DCHT?.count!==8092) return 0;
  const count=writeOpeningRoster(bytes,view,prepared || prepareOpeningRoster(plan));
  if (count!==8156) return 0;
  live.set(bytes.subarray(0,8160*52));
  return count;
}

// Compare exact original labels before writing any fixed-width field.
// Keep IDs, abbreviations, custom teams and user-edited nicknames intact.
function alignTeamNames(TEAM,ids,schools) {
  let changed=0;
  function rename(id,field,original,label) {
    const i=ids.get(id);
    if (i===undefined || TEAM(i,'TOID')!==id || TEAM(i,field)!==original) return;
    TEAM(i,field,label);
    changed++;
  }
  for (const [id,old,name] of schools) rename(id,'TDNA',old,name);
  rename(32,'TMNA','Warriors','Rainbow Warriors');
  rename(230,'TMNA','Golden Panthers','Panthers');
  return changed;
}

function alignDynasty(bytes, plan, report={}, playoff=null, expected=0) {
  const tables=dynastyTables(bytes);
  const {TEAM,STTM,CONF,SCHD,BOWL,SEAI,requireLayout}=tables;
  if (playoff) {
    dynastyPlayoff(tables,plan,playoff,report);
    return bytes;
  }
  requireLayout(SEAI(0,'SEWN')===0 && SEAI(0,'SEST')===0,'Only available before Week 1 games.');
  requireLayout(TEAM.count===STTM.count);
  const ids = new Map(), slots = new Map();
  for(let i=0;i<TEAM.count;i++) {
    ids.set(TEAM(i,'TGID'),i);
    slots.set(STTM(i,'TGID'),i);
  }
  const members=Object.entries(plan.membership);
  requireLayout(members.length===120 && plan.rounds.length===12);
  for(const [id] of members) {
    const i=ids.get(+id), j=slots.get(+id);
    requireLayout(i!==undefined && j!==undefined && TEAM(i,'TTYP')===0 && TEAM(i,'TOID')===+id &&
      STTM(j,'TOID')===+id && TEAM(i,'CGID')===STTM(j,'CGID') && TEAM(i,'DGID')===STTM(j,'DGID'),
      'Use the standard Dynasty roster without team substitutions.');
  }
  const year=SEAI(0,'SEYR');
  if (expected) {
    requireLayout(year>0 && expected===scheduleFingerprint(tables) &&
      members.every(([id,[league,division]])=>TEAM(ids.get(+id),'CGID')===league &&
        TEAM(ids.get(+id),'DGID')===division),
      'The career changed. Review your teams and apply manually at Week 1.');
  }
  requireLayout(year>0 || TEAM(ids.get(92),'CGID')===2 && TEAM(ids.get(74),'CGID')===10 &&
    TEAM(ids.get(12),'CGID')===14,'Expected the original conference alignment.');
  const regular=[];
  for(let i=0;i<SCHD.count;i++) {
    requireLayout(!SCHD(i,'GSTA') && !SCHD(i,'GASC') && !SCHD(i,'GHSC'),'A game already started. Start with an unplayed Week 1.');
    if (SCHD(i,'SEWN')<15) regular.push(i);
  }
  requireLayout(regular.length===SCHD.count-38);
  const sizes=Array(15).fill(0);
  for (const i of regular) sizes[SCHD(i,'SEWN')]++;
  const weeks=dynastyWeeks(plan,year,sizes);
  const checkCounts=new Uint8Array(15);
  const unchanged=regular.every(i=>{
    const w=SCHD(i,'SEWN'), [a,h]=weeks[w][checkCounts[w]++];
    return SCHD(i,'GATG')===a && SCHD(i,'GHTG')===h;
  });
  if (expected && unchanged) {
    report.unchanged=true;
    return bytes;
  }
  requireLayout(!unchanged,'This season is already aligned.');
  if (!year && plan.players) report.players=openingPlayers(tables,plan);
  if (!year && plan.coaches) report.coaches=openingCoaches(tables,ids,plan);
  report.teamLabels=alignTeamNames(TEAM,ids,plan.schoolNames || []);
  report.games=regular.length;
  report.year=year+1;
  for(const [id,[conference,division]] of members) {
    for(const [table,i] of [[TEAM,ids.get(+id)],[STTM,slots.get(+id)]]) {
      table(i,'CGID',conference);
      table(i,'DGID',division);
    }
  }
  for(let i=0;i<25;i++) {
    const label = {3:'American',4:'CUSA',10:'Pac-12'}[CONF(i,'CGID')];
    if(label) CONF(i,'CNAM',label);
  }
  if (year) restorePostseasonVenues(BOWL,TEAM,ids);
  for (let i=0;i<BOWL.count;i++) {
    const name=dynastyBowlNames[BOWL(i,'BIDX')];
    if (name) BOWL(i,'BNME',name);
  }
  // Replace the defunct WAC's automatic bowl tie-ins with at-large bids.
  for(let i=0;i<38;i++) for(const side of [1,2]) {
    if (BOWL(i,'BCI'+side)===14) {
      BOWL(i,'BCI'+side,17);
      BOWL(i,'BCR'+side,0);
    }
  }
  const counts=new Uint8Array(15);
  for (const i of regular) {
    const week=SCHD(i,'SEWN');
    const [away,home]=weeks[week][counts[week]++] || [];
    requireLayout(ids.has(away) && ids.has(home) && away!==home);
    SCHD(i,'GATG',away);
    SCHD(i,'GHTG',home);
  }
  report.fingerprint=scheduleFingerprint(tables);
  return bytes;
}

// No native Big Ten title slot. Use 2026 conference criteria to award
// one bid. Poll order stands in for the external rating and random draw.
function bigTenBid(ranked,results) {
  const pct=id=>{
    const row=results.get(id);
    return [...row.values()].filter(Boolean).length/row.size;
  };
  const wins=(id,opponents)=>opponents.filter(o=>results.get(id).get(o)).length;
  const best=(ids,score)=>{
    const scores=ids.map(score), high=Math.max(...scores);
    return ids.filter((id,i)=>scores[i]===high);
  };
  function resolve(ids,step) {
    if (ids.length===1) return {id:ids[0],step};
    // A partial round robin only resolves a tie if one school beat
    // every other contender. Otherwise skip the head-to-head comparison.
    const complete=ids.every(id=>ids.every(o=>o===id || results.get(id).has(o)));
    const leaders=best(ids,id=>wins(id,ids));
    if (leaders.length<ids.length && (complete || wins(leaders[0],ids)===ids.length-1))
      return resolve(leaders,'head-to-head');
    const common=ranked.filter(o=>ids.every(id=>results.get(id).has(o)));
    const shared=best(ids,id=>wins(id,common));
    if (shared.length<ids.length) return resolve(shared,'common opponents');
    // Compare equally placed opponents together to avoid poll-order bias.
    for (const rate of [...new Set(common.map(pct))].sort((a,b)=>b-a)) {
      const group=common.filter(o=>pct(o)===rate);
      const top=best(ids,id=>wins(id,group));
      if (top.length<ids.length) return resolve(top,'highest common opponents');
    }
    const strength=best(ids,id=>{
      let won=0, played=0;
      for (const opponent of results.get(id).keys()) {
        const row=results.get(opponent);
        won+=[...row.values()].filter(Boolean).length;
        played+=row.size;
      }
      return won/played;
    });
    if (strength.length<ids.length) return resolve(strength,'opponent win %');
    return {id:ids[0],step:'poll tiebreak'};
  }
  return resolve(best(ranked,pct),'');
}

// Check the complete season before assigning any bowl slots. A title
// rematch is legal, so only regular-season opponents belong in this ledger.
function checkDynastySeason(SCHD,ids,plan,rules) {
  const {check,teams}=rules;
  const visitors=new Set(plan.visitors);
  const weeks=new Map([...ids.keys()].map(id=>[id,new Set()]));
  const pairs=new Set();
  const titles=new Set(['ACC','Big 12','SEC','CUSA','MAC']);
  for (let i=0;i<SCHD.count;i++) {
    const week=SCHD(i,'SEWN');
    if (week>=17) continue;
    const a=SCHD(i,'GATG'), h=SCHD(i,'GHTG');
    check(week<=15 && ids.has(h) && (ids.has(a) || visitors.has(a)) && a!==h,
      'Check the Week '+(week+1)+' schedule before starting the playoff.');
    const game='Week '+(week+1)+' · '+(teams.get(a)?.name || 'FCS opponent')+' vs '+teams.get(h).name;
    check([1,2].includes(SCHD(i,'GSTA')) && SCHD(i,'GASC')!==SCHD(i,'GHSC'),
      game+' needs a final score. Finish the game before starting the playoff.');
    if (week===15) {
      const league=teams.get(h).league;
      check(ids.has(a) && teams.get(a).league===league && titles.delete(league),
        'Check the conference championship matchups. '+game+' is invalid or repeated.');
      continue;
    }
    const pair=Math.min(a,h)+':'+Math.max(a,h);
    check(!pairs.has(pair),'Duplicate regular-season matchup. Check '+game+'.');
    pairs.add(pair);
    for (const id of [a,h]) {
      const played=weeks.get(id);
      if (!played) continue;
      check(!played.has(week),teams.get(id).name+' has two games in Week '+(week+1)+'. Check the schedule.');
      played.add(week);
    }
  }
  check(!titles.size,'Missing championship game for '+[...titles].join(', ')+'.');
  for (const [id,played] of weeks)
    check(played.size===12,teams.get(id).name+' has '+played.size+' regular-season games. Check the 12-game schedule.');
}

// Keep the game's own bowl slots, dates, title game and scoring. Early rounds
// use four bowls on each of the first two common dates, then two semifinals.
// Later games show the higher seed until the previous round is complete.
function dynastyPlayoff(tables,plan,rules,report,recordsOnly=false) {
  const {TEAM,SCHD,BOWL,SEAI}=tables;
  const check=rules.check;
  const week=SEAI(0,'SEWN');
  check(week>=17 && week<=22,'Open the bowl schedule after the title games, before simulating bowls.');
  const ids=new Map();
  for (let i=0;i<TEAM.count;i++) if (TEAM(i,'TTYP')===0) ids.set(TEAM(i,'TGID'),i);
  check(ids.size===120 && [...ids].every(([id,i])=>plan.membership[id]?.[0]===TEAM(i,'CGID')),
    'Apply 2026 conferences during Week 1 first.');
  const all=Array.from({length:SCHD.count},(_,i)=>i);
  const bowlGames=all.filter(i=>SCHD(i,'SEWN')>=17);
  const scheduled=bowlGames.map(i=>{
    const b=Array.from({length:BOWL.count},(_,j)=>j).find(j=>
      BOWL(j,'SEWN')===SCHD(i,'SEWN') && BOWL(j,'SGNM')===SCHD(i,'SGNM'));
    check(b!==undefined,'Unrecognized postseason schedule.');
    return {i,b,week:SCHD(i,'SEWN'),title:BOWL(b,'BNME')};
  });
  check(scheduled.length===33 && new Set(scheduled.map(g=>g.b)).size===33,'Unsupported bowl calendar.');
  const tagged=scheduled.filter(g=>/^P(0[1-9]|1[01]) /.test(g.title));
  // Reading standings must never draw a field or replace native bowl slots.
  if (recordsOnly && !tagged.length) return;
  check(!tagged.length || tagged.length===11,'Incomplete playoff field.');
  const who=i=>[SCHD(i,'GATG'),SCHD(i,'GHTG')];
  function winner(i) {
    const [a,h]=who(i), av=SCHD(i,'GASC'), hv=SCHD(i,'GHSC');
    check(SCHD(i,'GSTA') && av!==hv,'Complete the prior round, including overtime, first.');
    return av>hv?a:h;
  }
  const set=(i,a,h)=>{
    check(!SCHD(i,'GSTA') && ids.has(a) && ids.has(h) && a!==h,'Cannot replace a completed or invalid matchup.');
    SCHD(i,'GATG',a);
    SCHD(i,'GHTG',h);
  };
  if (!tagged.length) checkDynastySeason(SCHD,ids,plan,rules);
  const seasonResults=[];
  // Freeze records at selection day, even if the poll has since changed.
  const records=new Map([...ids.keys()].map(id=>[id,{w:0,l:0}]));
  const tenResults=new Map([...ids.keys()].filter(id=>plan.membership[id][0]===1).map(id=>[id,new Map()]));
  for (const i of all) {
    const week=SCHD(i,'SEWN');
    if (week>15) continue;
    const pair=who(i);
    seasonResults.push([week,...pair,SCHD(i,'GSTA'),SCHD(i,'GASC'),SCHD(i,'GHSC')]);
    const ten=week<15 && pair.every(t=>plan.membership[t]?.[0]===1);
    if (!SCHD(i,'GSTA') || SCHD(i,'GASC')===SCHD(i,'GHSC')) continue;
    const win=winner(i);
    for (const id of pair) {
      const r=records.get(id);
      if (!r) continue;
      r[id===win?'w':'l']++;
      if (ten && !tagged.length) {
        const other=pair[0]===id?pair[1]:pair[0];
        const row=tenResults.get(id);
        check(other!==id && !row.has(other),'Check duplicate Big Ten matchups.');
        row.set(other,id===win);
      }
    }
  }
  const field={rows:[],outside:[],displaced:[]};
  const reasons=new Map();
  let games, seeds;
  if (!tagged.length) {
    check(week<22,'No Dynasty playoff was started for this season.');
    check(week<=18 && bowlGames.every(i=>!SCHD(i,'GSTA') && !SCHD(i,'GASC') && !SCHD(i,'GHSC')),'Start before any bowls have been played.');
    const ranked=[...ids.keys()].filter(id=>id!==34).sort((a,b)=>TEAM(ids.get(a),'TBRK')-TEAM(ids.get(b),'TBRK'));
    const poll=[...ids.values()].map(i=>TEAM(i,'TBRK'));
    check(new Set(poll).size===120 && poll.every(rank=>rank>=1 && rank<=120),'Incomplete Dynasty rankings.');
    const champs={};
    for (const i of all.filter(i=>SCHD(i,'SEWN')===15)) {
      const id=winner(i);
      const league=rules.teams.get(id)?.league;
      champs[league]=id;
    }
    const ten=ranked.filter(id=>tenResults.has(id));
    check(ten.length && ten.every(id=>tenResults.get(id).size),'Missing Big Ten results.');
    const bid=bigTenBid(ten,tenResults);
    champs['Big Ten']=bid.id;
    seeds=rules.select(ranked,champs);
    for (const league of rules.major) reasons.set(champs[league],league+' champion');
    const results=tenResults.get(bid.id);
    const wins=[...results.values()].filter(Boolean).length;
    reasons.set(bid.id,'Big Ten '+wins+'–'+(results.size-wins)+(bid.step?' · '+bid.step:''));
    reasons.set(rules.otherBid(ranked),'Top of six leagues');
    if (ranked.slice(0,12).includes(68)) reasons.set(68,'Notre Dame top 12');
    field.outside=ranked.filter(id=>!seeds.includes(id)).slice(0,2)
      .map(id=>({name:rules.teams.get(id).name,rank:TEAM(ids.get(id),'TBRK')}));
    const original=bowlGames.flatMap(who);
    check(new Set(original).size===66 && original.every(id=>ids.has(id)),'Wait for the full bowl draw.');
    games=dynastyDraw(scheduled,BOWL,SCHD,rules);
    const others=scheduled.filter(g=>!games.includes(g));
    const eligible=original.filter(t=>!seeds.includes(t)).sort((a,b)=>TEAM(ids.get(a),'TBRK')-TEAM(ids.get(b),'TBRK')).slice(0,44);
    field.displaced=original.filter(id=>!seeds.includes(id) && !eligible.includes(id)).map(id=>rules.teams.get(id).name).sort();
    others.sort((a,b)=>a.week-b.week || SCHD(a.i,'SGNM')-SCHD(b.i,'SGNM'));
    const invitations=dynastyInvitations(others.map(g=>({
      title:BOWL(g.b,'BNME'),original:who(g.i)
    })),eligible,rules.teams,seasonResults);
    others.forEach((g,i)=>set(g.i,...invitations[i]));
  } else {
    games=tagged.sort((a,b)=>a.title.localeCompare(b.title));
    check(games.every((g,i)=>Number(g.title.slice(1,3))===i+1 &&
      g.week===(i<4?18:i<8?19:i<10?20:21)), 'Invalid playoff round or duplicate game number.');
    const [a,b,c,d,e,f,g,h]=games.map(g=>who(g.i));
    seeds=[e[1],g[1],h[1],f[1],b[1],d[1],c[1],a[1],a[0],c[0],d[0],b[0]];
    check(new Set(seeds).size===12 && seeds.every(id=>ids.has(id)),'Invalid playoff seeds.');
  }
  const bracket=rules.create('custom',seeds);
  // The game needs provisional teams in unplayed bowl slots. Keep a
  // separate bracket with only real results for presentation and validation.
  const actual=rules.create('custom',seeds);
  let completed=0;
  const lines=[];
  games.forEach(({i,week:date},index)=>{
    const {away,home}=rules.bracket(bracket)[index];
    const [a,h]=who(i);
    const final=SCHD(i,'GSTA')!==0;
    check(final || date>=week,'Missing result from a previous bowl week.');
    if (final) {
      check(a===away && h===home,'A round was skipped. Restore the last playoff backup.');
      winner(i);
      actual.games[index]={away:a,home:h,source:'manual',a:SCHD(i,'GASC'),h:SCHD(i,'GHSC')};
      completed++;
    } else if (!tagged.length) {
      set(i,away,home);
    }
    const favorite=seeds.indexOf(away)<seeds.indexOf(home)?away:home;
    // Projected scores exist only in this temporary bracket, never in SCHD.
    bracket.games[index]={away,home,source:'manual',a:final?SCHD(i,'GASC'):Number(away===favorite),
      h:final?SCHD(i,'GHSC'):Number(home===favorite)};
  });
  if (!tagged.length) assignPostseasonVenues(scheduled,games,BOWL,SCHD,TEAM,ids);
  const tag=i=>'P'+String(i+1).padStart(2,'0');
  report.changed=!tagged.length;
  report.year=SEAI(0,'SEYR')+1;
  report.completed=completed;
  report.games=rules.bracket(actual).map(({away,home,score,winner,site},i)=>{
    const side=(id,path,points)=>id ? {id,seed:seeds.indexOf(id)+1,name:rules.teams.get(id).name,
      slot:rules.teams.get(id).slot,points} : {from:tag(-path-1)};
    const game={tag:tag(i),site:site.split(' · ')[1],winner,
      nativeTitle:BOWL(games[i].b,'BNME').replace(/^P\d{2} ((R1|QF|SF|NC) - )?/, '').replace(/[^ -~]+$/,''),
      away:side(away,rules.paths[i][0],score?.a),home:side(home,rules.paths[i][1],score?.h)};
    if (i<4 && home && Number.isInteger(BOWL(games[i].b,'SGID')) &&
        BOWL(games[i].b,'SGID')===TEAM(ids.get(home),'SGID')) game.host=home;
    const label=t=>t.id ? '#'+t.seed+' '+t.name : 'Winner of '+t.from;
    lines.push(game.tag+' · '+label(game.away)+(score?' '+score.a+'–'+score.h+' ':' vs ')+label(game.home));
    return game;
  });
  // Older playoffs used unrelated native bowl labels. Trust the saved
  // choices only when all six round labels form a valid selection.
  const saved=dynastySiteGames.map(i=>report.games[i].nativeTitle.replace(/ Bowl$/,''));
  if (dynastySiteOrder(saved)) dynastySiteGames.forEach((i,k)=>{ report.games[i].site=saved[k]; });
  report.bowls=scheduled.filter(g=>!games.includes(g))
    .sort((a,b)=>a.week-b.week || SCHD(a.i,'SGNM')-SCHD(b.i,'SGNM'))
    .map(({i,b,week})=>{
      const final=!!SCHD(i,'GSTA');
      const sides=who(i).map((id,k)=>{
        const {name,slot,league}=rules.teams.get(id);
        const {w,l}=records.get(id);
        return {id,name,slot,league,record:w+l?w+'–'+l:'',points:final?SCHD(i,k?'GHSC':'GASC'):undefined};
      });
      return {title:BOWL(b,'BNME'),week,sides,winner:final?winner(i):null};
    });
  report.champion=report.games[10].winner;
  field.rows=seeds.map((id,index)=>{
    const {name,slot,league}=rules.teams.get(id);
    const {w,l}=records.get(id);
    return {id,name,slot,league,seed:index+1,record:w+l?w+'–'+l:'',
      rank:report.changed?TEAM(ids.get(id),'TBRK'):undefined,
      reason:report.changed?reasons.get(id) || 'At-large':dynastySeedStatus(report,id,index)};
  });
  report.field=field;
  // Match the played season even after the poll changes or the game
  // reorders rows. Later bowl scores and projected teams are excluded.
  report.selectionIdentity=JSON.stringify([report.year,seeds,seasonResults.sort(),
    report.bowls.map(g=>g.sides.map(t=>t.id)).sort()]);
  report.text=(report.champion ? 'Champion · '+rules.teams.get(report.champion).name : completed+' of 11 finals')+
    '\n'+lines.join('\n');
}

function dynastySeedStatus(report,id,index) {
  const last=report.games.filter(g=>g.home.id===id || g.away.id===id).pop();
  if (report.champion===id) return 'Champion';
  if (last.winner) return 'Out · '+last.tag;
  const pending=last.away.from || last.home.from;
  if (pending) return index<4 && last.tag>='P05' && last.tag<='P08'
    ? 'Bye · '+last.tag : 'Awaiting '+pending;
  return 'Next · '+last.tag;
}

// This small browser-only record never changes the card, the schedule
// or the rollback slot. A missing or damaged record leaves live play intact.
async function dynastySelection(report,save,scope,slot,digest) {
  const hash=value=>digest(new TextEncoder().encode(value));
  const identity=await hash(report.selectionIdentity);
  if (!identity) return null;
  const key=scope+'|selection-v1|'+identity;
  if (save) {
    const field=report.field;
    const checksum=await hash(JSON.stringify([identity,field]));
    await slot({field,checksum},key);
    return field;
  }
  const record=await slot(undefined,key);
  if (!record?.checksum || record.checksum!==await hash(JSON.stringify([identity,record.field]))) return null;
  const {rows,outside,displaced}=record.field;
  if (!Array.isArray(rows) || rows.length!==12 || !Array.isArray(outside) || outside.length!==2 ||
      !Array.isArray(displaced) || !rows.every((t,i)=>t.id===report.field.rows[i].id &&
        t.seed===i+1 && t.record===report.field.rows[i].record && Number.isInteger(t.rank))) return null;
  return record.field;
}

// Only regular-season results may decide the two conference title slots.
// A reduced tie starts over in the SEC, and at two teams in the Big 12.
// Keep the native matchup if the remaining step would need an outside
// rating or a draw. Never use poll order or name order as a substitute.
function titleFinalists(group,league) {
  const sec=league==='SEC';
  const rate=t=>t.cw/(t.cw+t.cl);
  const games=new Map();
  const reasons=new Set(), details=[];
  for (const t of group) {
    const ledger=new Map();
    for (const g of t.games) if (g.conference) {
      if (ledger.has(g.slot) || !/^[WL] /.test(g.score)) return null;
      ledger.set(g.slot,g);
    }
    games.set(t,ledger);
  }
  const has=(t,o)=>games.get(t).has(o.slot);
  const won=(t,o)=>games.get(t).get(o.slot)?.score.startsWith('W');
  const wins=(t,others)=>others.filter(o=>won(t,o)).length;
  const best=(teams,score)=>{
    const values=teams.map(score);
    if (values.some(v=>!Number.isFinite(v))) return teams;
    const top=Math.max(...values);
    return teams.filter((t,i)=>values[i]===top);
  };
  function head(teams) {
    if (teams.length===2) {
      const [a,b]=teams;
      if (has(a,b)) return won(a,b)?[a]:[b];
      if (has(b,a)) return won(b,a)?[b]:[a];
      return teams;
    }
    const complete=teams.every(t=>teams.every(o=>o===t || has(t,o)));
    if (complete) return best(teams,t=>wins(t,teams));
    const sweep=teams.find(t=>wins(t,teams)===teams.length-1);
    if (sweep) return [sweep];
    if (sec) {
      const lost=teams.find(t=>teams.every(o=>t===o || won(o,t)));
      if (lost) return teams.filter(t=>t!==lost);
    }
    return teams;
  }
  if (league==='ACC') {
    // July 2026 ACC policy. Start from the best percentage each time.
    // Equal wins/losses across 8 and 9 games are not a transitive tie.
    const count=t=>t.cw+t.cl;
    if (!group.every(t=>[8,9].includes(count(t)))) return null;
    const tiedAtTop=pool=>{
      const top=best(pool,rate);
      return pool.filter(t=>top.includes(t) || top.some(o=>count(o)!==count(t) &&
        (o.cw===t.cw || o.cl===t.cl)));
    };
    const record=t=>t.name+' '+t.cw+'–'+t.cl;
    const pool=group.slice(), pair=[];
    let ordered=true;
    while (pair.length<2) {
      const tied=tiedAtTop(pool);
      if (!tied.length) return null;
      if (tied.length===2 && !pair.length &&
          tied.every(t=>tiedAtTop(pool.filter(o=>o!==t)).length===1)) {
        // Both qualify regardless of who wins the first tiebreak.
        pair.push(...tied);
        ordered=rate(tied[0])!==rate(tied[1]);
        if (rate(pair[0])<rate(pair[1])) pair.reverse();
        break;
      }
      const remove=t=>pool.splice(pool.indexOf(t),1);
      if (tied.length===1) {
        pair.push(tied[0]);
        remove(tied[0]);
        continue;
      }
      const complete=tied.every(t=>tied.every(o=>t===o || has(t,o)));
      const winners=head(tied);
      const loser=!complete && tied.length>2 && tied.find(t=>tied.every(o=>t===o || won(o,t)));
      // An unavailable SportSource ranking or draw cannot be replaced
      // by Dynasty poll order. Keep the native matchup in that case.
      if (winners.length!==1 && !loser) return null;
      reasons.add('head-to-head');
      if (tied.some(t=>count(t)!==count(tied[0])))
        details.push('Tied by wins or losses · '+tied.map(record).join(' / '));
      if (winners.length===1) {
        const winner=winners[0];
        if (tied.length===2) {
          const other=tied.find(t=>t!==winner);
          const game=games.get(winner).get(other.slot);
          details.push(winner.name+' beat '+other.name+(game?' '+game.score.slice(2):'')+'.');
        } else if (complete) {
          details.push('Among tied teams · '+tied.map(t=>{
            const w=wins(t,tied);
            return t.name+' '+w+'–'+(tied.length-1-w);
          }).join(' / '));
        } else details.push(winner.name+' beat every other tied team.');
        if (pair.length) {
          // With one place left, a winner from the shorter schedule
          // may now be tied on wins with the next group (8–1, 7–1, 7–2).
          for (const team of tied) if (team!==winner) remove(team);
          continue;
        }
        pair.push(winner);
        remove(winner);
      }
      if (loser) {
        details.push(loser.name+' lost to every other tied team.');
        remove(loser);
      }
    }
    return {pair,ordered,details,reason:reasons.size?'head-to-head':'conference record'};
  }
  function opponentRate(t) {
    const opponents=group.filter(o=>has(t,o));
    const sum=key=>opponents.reduce((n,o)=>n+o[key],0);
    const w=sum('cw');
    return w/(w+sum('cl'));
  }
  function relativeMargin(t) {
    let total=0;
    for (const o of group.filter(o=>has(t,o))) {
      const g=games.get(t).get(o.slot);
      const sum=key=>o.games.reduce((n,m)=>n+m[key],0);
      const scored=sum('scored'), allowed=sum('conceded');
      if (!scored || !allowed || o.games.length!==12) return NaN;
      total+=Math.min(2,12*g.scored/allowed)-12*g.conceded/scored;
    }
    return Math.round(1e10*total/games.get(t).size);
  }
  function seasonWins(t) {
    const lower=t.games.filter(g=>g.lowerDivision && g.score.startsWith('W')).length;
    return t.w-Math.max(0,lower-1);
  }
  // When common opponents share a place, the Big 12 groups them.
  // The SEC first tries their direct results, then groups unresolved ties.
  function tiers(common) {
    const list=[];
    for (const pct of [...new Set(common.map(rate))].sort((a,b)=>b-a)) {
      let same=common.filter(o=>rate(o)===pct);
      while (same.length) {
        const top=sec ? head(same) : same;
        list.push(top);
        same=same.filter(t=>!top.includes(t));
      }
    }
    return list;
  }
  function resolve(teams,spots) {
    if (teams.length===1) return teams;
    const a=head(teams);
    if (a.length<teams.length) {
      if (teams.length===2) {
        const [first]=a, other=teams.find(t=>t!==first);
        const result=games.get(first).get(other.slot);
        details.push(first.name+' beat '+other.name+(result?' '+result.score.slice(2):'')+'.');
      }
      return narrow(teams,a,spots,'head-to-head');
    }
    // Missing opponents or duplicate games must not inflate schedule strength.
    if (teams.some(t=>games.get(t).size!==t.cw+t.cl ||
        group.filter(o=>has(t,o)).length!==games.get(t).size)) return null;
    const common=group.filter(o=>teams.every(t=>has(t,o)));
    const steps=[
      ['common opponents',t=>wins(t,common),common],
      ...tiers(common).map(tier=>['highest common opponents',t=>wins(t,tier),tier]),
      ['opponent win %',opponentRate],
      sec ? ['relative scoring margin',relativeMargin] : ['season wins',seasonWins]
    ];
    let tied=teams;
    for (const [step,score,tier] of steps) {
      const leaders=best(tied,score);
      if (leaders.length===tied.length) continue;
      const format=v=>step==='opponent win %' ? (100*v).toFixed(2)+'%' :
        step==='relative scoring margin' ? (v/1e8).toFixed(2)+'%' :
        tier ? v+'–'+(tier.length-v) : v;
      const label=step==='highest common opponents' ? 'Against '+tier.map(t=>t.name).join(', ') :
        step[0].toUpperCase()+step.slice(1);
      details.push(label+' · '+tied.map(t=>t.name+' '+format(score(t))).join(' / '));
      if (sec || leaders.length<=2) return narrow(tied,leaders,spots,step);
      reasons.add(step);
      tied=leaders;
    }
    return null;
  }
  let seeded=false;
  function narrow(tied,leaders,spots,step) {
    reasons.add(step);
    if (leaders.length>spots) return resolve(leaders,spots);
    if (leaders.length===spots) return leaders;
    seeded=true;
    const next=resolve(tied.filter(t=>!leaders.includes(t)),1);
    return next ? [...leaders,...next] : null;
  }
  const top=best(group,rate);
  let pair;
  if (top.length===1) {
    const second=best(group.filter(t=>t!==top[0]),rate);
    const pick=resolve(second,1);
    if (pick) pair=[top[0],pick[0]];
  } else pair=top.length===2 ? top : resolve(top,2);
  if (!pair) return null;
  // Seed tied finalists separately only if the earlier step did not
  // identify a unique winner. A tied seed never disqualifies either.
  let ordered=seeded || rate(pair[0])!==rate(pair[1]);
  if (!ordered) {
    const home=resolve(pair,1);
    if (home) {
      ordered=true;
      if (home[0]===pair[1]) pair=[pair[1],pair[0]];
    }
  }
  return {pair,ordered,details,reason:[...reasons].join(' → ') || 'conference record'};
}

// Keep postseason games separate from the regular-season ledger. Do not retain a full console snapshot
// after the player returns to the game or count postseason games twice.
// Keep native slots, dates and results. Offer a change only when the
// completed league records identify two finalists without a poll fallback.
function dynastyTitleChanges(tables,teams,championships,notes=new Map()) {
  const {SEAI,SCHD}=tables;
  if (SEAI(0,'SEWN')!==15 || SEAI(0,'SEST')!==0 || championships.size!==5) return [];
  const changes=[];
  const rate=t=>t.cw/(t.cw+t.cl);
  for (const league of ['ACC','Big 12','SEC','MAC','CUSA']) {
    const game=championships.get(league);
    if (!game) return [];
    if (game.completed || game.awayScore || game.homeScore) continue;
    const group=teams.filter(t=>t.league===league);
    if (group.length<3 || group.some(t=>t.w+t.l!==12 || !t.cw && !t.cl)) continue;
    group.sort((a,b)=>rate(b)-rate(a));
    const detailed=league==='SEC' || league==='Big 12' || league==='ACC';
    const picked=detailed ? titleFinalists(group,league) : null;
    if (detailed ? !picked : rate(group[1])===rate(group[2])) {
      notes.set(league,'Tiebreak unresolved. Scheduled teams retained.');
      continue;
    }
    let [first,second]=picked?.pair || group;
    const reason=picked?.reason || 'conference record';
    const prior=[game.away,game.home];
    if (!group.some(t=>t.id===game.home) || !group.some(t=>t.id===game.away)) continue;
    if (picked && !picked.ordered && !prior.includes(first.id) && !prior.includes(second.id)) continue;
    if (rate(first)===rate(second) && !picked?.ordered &&
        (second.id===game.home || first.id===game.away)) [first,second]=[second,first];
    const same=prior.includes(first.id) && prior.includes(second.id);
    if (same && (!picked?.ordered || game.home===first.id || rate(first)!==rate(second))) continue;
    const index=Array.from({length:SCHD.count},(_,i)=>i).find(i=>SCHD(i,'SEWN')===15 &&
      SCHD(i,'GATG')===game.away && SCHD(i,'GHTG')===game.home);
    if (index===undefined || SCHD(index,'GSTA')) continue;
    const label=t=>t.name+' ('+t.cw+'–'+t.cl+')';
    notes.set(league,'New matchup available. Select Review title games to compare.');
    changes.push({index,league,prior,away:second.id,home:first.id,reason,details:picked?.details || [],
      text:league+' · '+reason+'\n'+prior.map(id=>group.find(t=>t.id===id).name).join(' vs ')+
        ' → '+label(second)+' vs '+label(first)});
  }
  return changes;
}

function applyDynastyTitles(bytes,plan,roster,review) {
  const snapshot=dynastyRecords(bytes,plan,roster);
  if (!snapshot.titleChanges?.length || review.year!==snapshot.year ||
      JSON.stringify(review.changes)!==JSON.stringify(snapshot.titleChanges))
    throw Error('The matchups changed. Reopen standings to review them.');
  const {SCHD}=dynastyTables(bytes);
  for (const {index,away,home} of snapshot.titleChanges) {
    SCHD(index,'GATG',away);
    SCHD(index,'GHTG',home);
  }
  return bytes;
}

function dynastyRecords(bytes,plan,roster,rules) {
  const tables=dynastyTables(bytes);
  const {TEAM,SCHD,SEAI,COCH,requireLayout}=tables;
  const tenResults=new Map();
  const coaches=new Map();
  for (let i=0;COCH && i<COCH.count;i++) {
    const id=COCH(i,'TGID');
    if (plan.membership[id]) coaches.set(id,[COCH(i,'CLFN'),COCH(i,'CLLN')]);
  }
  const names=new Map(roster.map(t=>[t.id,t]));
  const rows=new Map();
  for (let i=0;i<TEAM.count;i++) {
    const id=TEAM(i,'TGID'), membership=plan.membership[id];
    if (!membership) continue;
    requireLayout(TEAM(i,'CGID')===membership[0],'Apply 2026 conferences before viewing records.');
    const league=membership[0]===5 ? 'Independent' : names.get(id).league;
    const staff=coaches.get(id);
    const coach=staff?.filter(Boolean).join(' ');
    const openingCoach=staff && !staff[0] && staff[1]===coachPlaceholder(TEAM,i,id)
      ? plan.coaches?.[id]?.join(' ') : undefined;
    if (league==='Big Ten') tenResults.set(id,new Map());
    rows.set(id,{id,league,slot:names.get(id).slot,colors:names.get(id).colors,coach,openingCoach,name:names.get(id).name,w:0,l:0,cw:0,cl:0,games:[]});
  }
  requireLayout(rows.size===120);
  // Only annotate a complete calendar match. Earlier saves can have
  // the same conference alignment and a different Year 1 schedule.
  const opening=SEAI(0,'SEYR')===0 && plan.openingWeeks;
  const remaining=new Map();
  if (opening) opening.forEach((games,i)=>{
    for (const [a,h,published,neutral] of games) remaining.set([i+1,a,h].join(':'),{published,neutral});
  });
  const annotations=[];
  const championships=new Map();
  for (let i=0;i<SCHD.count;i++) {
    const week=SCHD(i,'SEWN')+1;
    if (week>16) continue;
    const a=SCHD(i,'GATG'), h=SCHD(i,'GHTG');
    const av=SCHD(i,'GASC'), hv=SCHD(i,'GHSC');
    const completed=!!SCHD(i,'GSTA') && av!==hv;
    // The regular Army–Navy rivalry counts only toward overall records.
    const rivalry=(a===8 && h===57) || (a===57 && h===8);
    const conference=(!rivalry || week===16) && rows.get(a)?.league===rows.get(h)?.league && rows.get(h)?.league!=='Independent';
    if (week===16) {
      // Unassigned title games have two placeholder team IDs. Do not
      // credit these games to either team's regular-season ledger.
      if (a===h || !rows.has(a) || !rows.has(h) || !conference) continue;
      const league=rows.get(a).league;
      if (championships.has(league)) {
        championships.set(league,null);
        continue;
      }
      championships.set(league,{away:a,home:h,awayScore:av,homeScore:hv,completed});
      continue;
    }
    const key=[week,a,h].join(':');
    const fixture=remaining.get(key);
    remaining.delete(key);
    for (const id of [a,h]) {
      const team=rows.get(id);
      if (!team) continue;
      const home=id===h, opponent=home?a:h;
      const scored=home?hv:av, conceded=home?av:hv;
      const won=scored>conceded;
      if (completed) {
        team[won?'w':'l']++;
        if (conference) {
          team[won?'cw':'cl']++;
          tenResults.get(id)?.set(opponent,won);
        }
      }
      team.games.push({week,home,rivalry,scored,conceded,
        lowerDivision:names.get(opponent)?.level!=='FBS',slot:names.get(opponent)?.slot,opponent:names.get(opponent)?.name || 'FCS opponent',conference,
        score:completed ? (won?'W ':'L ')+scored+'–'+conceded : ''});
      if (fixture) annotations.push([team.games.at(-1),fixture]);
    }
  }
  if (!remaining.size) {
    for (const [game,fixture] of annotations) Object.assign(game,fixture);
  }
  for (const row of rows.values()) {
    row.games.sort((a,b)=>a.week-b.week);
    requireLayout(row.games.length===12 && new Set(row.games.map(g=>g.week)).size===12,
      'Schedule is incomplete. Refresh at the Week 1 hub.');
  }
  const pct=(w,l)=>w/(w+l || 1);
  const teams=[...rows.values()].sort((a,b)=>pct(b.cw,b.cl)-pct(a.cw,a.cl) ||
    pct(b.w,b.l)-pct(a.w,a.l) || a.name.localeCompare(b.name));
  const snapshot={teams,year:SEAI(0,'SEYR')+1,championships};
  snapshot.titleNotes=new Map();
  snapshot.titleChanges=dynastyTitleChanges(tables,teams,championships,snapshot.titleNotes);
  const ten=teams.filter(t=>tenResults.has(t.id));
  if (ten.length && ten.every(t=>t.w+t.l===12 && t.cw+t.cl && tenResults.get(t.id).size===t.cw+t.cl)) {
    const bid=bigTenBid(ten.map(t=>t.id),tenResults);
    // A later poll cannot reconstruct a selection-day poll tiebreak.
    if (bid.step!=='poll tiebreak') snapshot.tenBid=bid;
  }
  const week=SEAI(0,'SEWN');
  if (week===15 && championships.size===5) snapshot.stage='Week 16 · Title games';
  if (week>=17 && week<=22) snapshot.stage='Postseason';
  if (rules && week>=17 && week<=22) {
    const report={};
    try {
      dynastyPlayoff(tables,plan,rules,report,true);
      if (report.field) snapshot.postseason=report;
    } catch {
      snapshot.postseasonError='Postseason unavailable. Check the Dynasty playoff bracket.';
    }
  }
  return snapshot;
}

function renderCoachCard(card,slot,label,name,detail='',colors) {
  card.replaceChildren();
  card.hidden=!name;
  if (!name) return;
  card.style.setProperty('--cap',colors?.length?'#'+colors[0]:'#304966');
  card.style.setProperty('--trim',colors?.length?'#'+colors[1]:'#9eb0c6');
  const gear=document.getElementById('coach-gear').content.cloneNode(true);
  // Both the guide and Dynasty can have a mounted card.
  for (const gradient of gear.querySelectorAll('[data-tone]'))
    gradient.id=card.id+'-'+gradient.dataset.tone;
  for (const part of gear.querySelectorAll('[data-paint]'))
    part.setAttribute('fill','url(#'+card.id+'-'+part.dataset.paint+')');
  if (Number.isInteger(slot) && document.getElementById('guide-marks')?.content) {
    const ns='http://www.w3.org/2000/svg';
    const sheet=document.createElementNS(ns,'image');
    sheet.setAttribute('href','school-guide.png');
    sheet.setAttribute('width','512');
    sheet.setAttribute('height','416');
    sheet.setAttribute('x',44-slot%16*32);
    sheet.setAttribute('y',15-Math.floor(slot/16)*32);
    const crest=gear.querySelector('.cap-crest');
    crest.style.clipPath='inset(15px 44px 53px 44px) view-box';
    crest.append(sheet);
  }
  const text=document.createElement('div');
  for (const [tag,value] of [['small',label],['b',name],['span',detail]]) {
    if (value) text.appendChild(document.createElement(tag)).textContent=value;
  }
  card.append(gear,text);
}

// Use the schedule on the card. Bowl and championship results have
// their own ledgers, and a game with no final is not a 0–0 draw.
function seasonForm(team) {
  const finals=team.games.filter(g=>g.score).sort((a,b)=>a.week-b.week);
  const record=games=>{
    const wins=games.filter(g=>g.scored>g.conceded).length;
    return wins+'–'+(games.length-wins);
  };
  const split=predicate=>record(finals.filter(predicate));
  const total=key=>finals.reduce((sum,g)=>sum+g[key],0);
  const average=key=>finals.length?(total(key)/finals.length).toFixed(1):'—';
  const margin=total('scored')-total('conceded');
  const trend=finals.map(g=>g.scored>g.conceded?'W':'L');
  let streak=0;
  while (streak<trend.length && trend.at(-1-streak)===trend.at(-1)) streak++;
  return {
    overall:record(finals),home:split(g=>g.home),away:split(g=>!g.home),
    close:split(g=>Math.abs(g.scored-g.conceded)<=8),
    points:average('scored'),allowed:average('conceded'),
    margin:!finals.length?'—':(margin>0?'+':'')+margin,
    streak:streak?trend.at(-1)+streak:'',recent:trend.slice(-5),finals
  };
}

function renderSeasonForm(card,team,form) {
  const panel=document.getElementById('team-form');
  const add=(parent,tag,value)=>{
    const node=document.createElement(tag);
    if (value!==undefined) node.textContent=value;
    parent.append(node);
    return node;
  };
  const toggle=add(card,'button');
  toggle.type='button';
  toggle.id='form-toggle';
  toggle.setAttribute('aria-controls',panel.id);
  const sync=()=>{
    toggle.setAttribute('aria-expanded',String(!panel.hidden));
    toggle.textContent=panel.hidden?'Team stats':'Hide stats';
  };
  toggle.onclick=()=>{panel.hidden=!panel.hidden;sync();};
  sync();
  panel.replaceChildren();
  const header=add(panel,'div');
  header.className='form-head';
  add(header,'strong','Regular season');
  add(header,'span',form.finals.length+' of '+team.games.length+' played');
  const grid=add(panel,'dl');
  for (const [label,value] of [['Home',form.home],['Away',form.away],['Within 8 pts',form.close],
    ['Pts / game',form.points],['Allowed / game',form.allowed],['Point diff.',form.margin]]) {
    const stat=add(grid,'div');
    add(stat,'dt',label);
    add(stat,'dd',value);
  }
  if (!form.finals.length) {
    add(panel,'p','Scoring averages appear after the first final.');
    return;
  }
  const legend=add(panel,'div');
  legend.className='form-legend';
  add(legend,'strong','Point margin by week');
  const winning=form.streak.startsWith('W');
  add(legend,'span',form.streak.slice(1)==='1'?'Last game · '+(winning?'Win':'Loss'):
    (winning?'Won ':'Lost ')+form.streak.slice(1)+' straight');
  const chart=add(panel,'ol');
  chart.setAttribute('aria-label','Results in schedule order');
  const max=Math.max(...form.finals.map(g=>Math.abs(g.scored-g.conceded)));
  for (const g of form.finals) {
    const row=add(chart,'li');
    const diff=g.scored-g.conceded;
    row.className=diff>0?'win':'loss';
    row.title='Week '+g.week+' · '+(g.home?'vs ':'at ')+g.opponent+' · '+g.score;
    row.setAttribute('aria-label',row.title);
    const bar=add(row,'i');
    bar.style.height=Math.max(3,Math.round(22*Math.abs(diff)/max))+'px';
    add(row,'b',(diff>0?'+':'')+diff);
    add(row,'small',g.week);
  }
}

// Preview detached schedule data. The normal backup and recheck path
// still runs after the final confirmation, never while browsing.
function setupTitleReview(snapshot,commit) {
  const panel=document.getElementById('title-review');
  const league=document.getElementById('dynasty-league');
  const action=document.getElementById('dynasty-titles');
  const back=document.getElementById('records-back');
  const heading=document.getElementById('records-title');
  const season=document.getElementById('dynasty-year');
  const original=season.textContent;
  const teams=new Map(snapshot.teams.map(t=>[t.id,t]));
  const changes=snapshot.titleChanges;
  function add(parent,tag,text,cls) {
    const node=document.createElement(tag);
    if (cls) node.className=cls;
    if (text) node.textContent=text;
    parent.append(node);
    return node;
  }
  function showPair(parent,pair,prior) {
    const box=add(parent,'div','',prior?'title-current':'title-proposed');
    add(box,'small',prior?'Scheduled':'Proposed');
    for (const [i,id] of pair.entries()) {
      const team=teams.get(id);
      const row=add(box,'div','','title-side');
      const icon=add(row,'i','','team-icon');
      icon.style.backgroundPosition=-(team.slot%16)*24+'px '+(-Math.floor(team.slot/16)*24)+'px';
      icon.setAttribute('aria-hidden','true');
      add(row,'span',team.name);
      add(row,'b',team.cw+'–'+team.cl);
      row.setAttribute('aria-label',(i?'Home':'Away')+' · '+team.name+' · '+team.cw+' wins and '+team.cl+' losses');
    }
  }
  function draw() {
    panel.replaceChildren();
    add(panel,'p','Away team first · Conference records shown. Finished games stay unchanged.');
    for (const c of changes) {
      const card=add(panel,'article');
      const bar=add(card,'div','','title-bar');
      add(bar,'strong',c.league);
      add(bar,'span',c.reason);
      showPair(card,c.prior,true);
      showPair(card,[c.away,c.home],false);
      for (const detail of c.details) {
        const line=add(card,'p');
        detail.split(' / ').forEach((part,i)=>{
          if (i) line.append(' / ');
          add(line,'span',part);
        });
      }
    }
    const footer=add(panel,'footer');
    add(footer,'span','Applying these changes replaces the last Dynasty backup.');
    const button=add(footer,'button','Apply '+changes.length+(changes.length===1?' matchup':' matchups'));
    button.type='button';
    button.onclick=commit;
  }
  function toggle(open) {
    panel.hidden=!open;
    league.hidden=open;
    action.hidden=open || !changes.length;
    heading.textContent=open?'Conference title games':'Standings & schedules';
    season.textContent=open?'Year '+snapshot.year+' · Week 16':original;
    back.textContent=open?'Back to standings':'Back to menu';
    if (open) draw();
    menu.scrollTop=0;
  }
  toggle(false);
  action.onclick=()=>{
    toggle(true);
    back.focus({preventScroll:true});
  };
  back.onclick=()=>{
    if (!panel.hidden) {
      toggle(false);
      action.focus({preventScroll:true});
      return;
    }
    document.getElementById('dynasty-records').hidden=true;
    document.getElementById('dynasty-refresh').focus();
  };
}

function renderDynastyRecords({teams,year,championships,tenBid,postseason,postseasonError,titleNotes,stage}) {
  const panel=document.getElementById('dynasty-records');
  const league=document.getElementById('dynasty-league');
  const school=document.getElementById('dynasty-school');
  const table=document.getElementById('dynasty-table');
  const fixtures=document.getElementById('dynasty-fixtures');
  document.getElementById('team-form').hidden=true;
  const previous=league.value || 'SEC';
  league.replaceChildren();
  for (const label of [...new Set(teams.map(t=>t.league))].sort())
    league.add(new Option(label,label,false,label===previous));
  function line(parent,...labels) {
    const tr=parent.insertRow();
    for (const label of labels) tr.insertCell().textContent=label;
    return tr;
  }
  function addMark(cell,slot) {
    if (!Number.isInteger(slot) || !document.getElementById('guide-marks')?.content) return;
    const icon=document.createElement('span');
    icon.className='team-icon';
    icon.style.backgroundPosition=-(slot%16)*24+'px '+(-Math.floor(slot/16)*24)+'px';
    icon.setAttribute('aria-hidden','true');
    cell.prepend(icon);
  }
  function showSchool() {
    const team=teams.find(t=>t.id===+school.value);
    const coach=document.getElementById('dynasty-coach');
    const form=seasonForm(team);
    const name=team.openingCoach || team.coach;
    const label=team.openingCoach?(year===1?'2026 opening coach':'2026 opening coach · Reference'):
      name?'Dynasty head coach':'School';
    renderCoachCard(coach,team.slot,label,name || team.name,form.overall+' overall',team.colors);
    const detail=coach.querySelector('span');
    if (form.recent.length) {
      const recent=document.createElement('span');
      recent.className='coach-recent';
      recent.setAttribute('role','img');
      recent.title='Recent results, oldest first · '+form.recent.map(v=>v==='W'?'Win':'Loss').join(', ');
      recent.setAttribute('aria-label',recent.title);
      for (const result of form.recent) {
        const chip=document.createElement('i');
        chip.className=result==='W'?'win':'loss';
        chip.textContent=result;
        recent.append(chip);
      }
      detail.append(recent);
    }
    renderSeasonForm(coach,team,form);
    const extra=document.getElementById('dynasty-postseason');
    extra.replaceChildren();
    const path=postseason && dynastyTeamPath(postseason,team.id);
    extra.hidden=!path && !postseasonError;
    if (path || postseasonError) {
      const header=extra.insertRow().insertCell();
      header.colSpan=3;
      header.textContent=postseasonError || (path.team.seed
        ? 'Playoff · Seed '+path.team.seed+(postseason.champion===team.id?' · National champion':
          path.team.seed<=4?' · First-round bye':'') : 'Bowl game');
    }
    for (const g of path?.games || []) {
      const opponent=g.opponent;
      const final=g.result==='Win' || g.result==='Loss';
      const result=final?g.result[0]+' '+g.points+'–'+opponent.points:g.result;
      const tr=line(extra,g.tag || g.round.replace('Week ',''),
        opponent.name || 'Winner of '+opponent.from,result);
      addMark(tr.cells[1],opponent.slot);
      const note=document.createElement('small');
      note.textContent=g.title;
      if (g.contenders) {
        const names=document.createElement('small');
        names.textContent=g.contenders.map(t=>t.name || 'Winner of '+t.from).join(' vs ');
        tr.cells[1].append(names);
      }
      tr.cells[1].append(note);
      if (final) tr.cells[2].className=g.result.toLowerCase();
      if (g.result==='If advanced') tr.className='conditional';
    }
    fixtures.replaceChildren();
    if (path) {
      const label=fixtures.insertRow().insertCell();
      label.colSpan=3;
      label.className='regular-label';
      label.textContent='Regular season · '+team.w+'–'+team.l;
    }
    for (const g of team.games) {
      const tr=line(fixtures,g.week,(g.home?'vs ':'at ')+g.opponent,g.score || '—');
      addMark(tr.cells[1],g.slot);
      const notes=[];
      if (g.rivalry) notes.push('Nonconference');
      if (g.published===0) notes.push('Substitute');
      else if (g.published && g.published!==g.week) notes.push('From Wk '+g.published);
      if (g.neutral) notes.push('Neutral in 2026');
      if (notes.length) {
        const note=document.createElement('small');
        note.textContent=notes.join(' · ');
        tr.cells[1].append(note);
      }
      if (g.score) tr.cells[2].className=g.score.startsWith('W')?'win':'loss';
    }
    for (const tr of table.rows) tr.classList.toggle('selected',tr.dataset.id===school.value);
  }
  function showLeague() {
    const old=school.value;
    school.replaceChildren();
    table.replaceChildren();
    const title=document.getElementById('dynasty-title-game');
    const game=championships?.get(league.value);
    title.replaceChildren();
    const bid=league.value==='Big Ten' && tenBid;
    title.hidden=!game && !bid;
    if (bid && !game) {
      const team=teams.find(t=>t.id===bid.id);
      const heading=document.createElement('strong');
      heading.textContent=(postseason?'Big Ten automatic bid':'Big Ten bid leader')+(bid.step?' · '+bid.step:'');
      const button=document.createElement('button');
      button.type='button';
      button.className='champion';
      button.textContent=team.name+' · '+team.cw+'–'+team.cl;
      addMark(button,team.slot);
      button.onclick=()=>selectTeam(team.id);
      title.append(heading,button);
    }
    if (game) {
      const heading=document.createElement('strong');
      heading.textContent=league.value+' championship · '+(game.completed?'Final':'Upcoming');
      title.append(heading);
      for (const side of ['away','home']) {
        const team=teams.find(t=>t.id===game[side]);
        const button=document.createElement('button');
        button.type='button';
        button.textContent=team.name;
        addMark(button,team.slot);
        if (game.completed) {
          const score=document.createElement('b');
          score.textContent=game[side+'Score'];
          button.append(score);
          if (game[side+'Score']===Math.max(game.awayScore,game.homeScore)) {
            button.className='champion';
            button.setAttribute('aria-label',team.name+', '+score.textContent+', conference champion');
          }
        }
        button.onclick=()=>selectTeam(team.id);
        title.append(button);
      }
      const note=titleNotes?.get(league.value);
      if (note) {
        const text=document.createElement('small');
        text.textContent=note;
        title.append(text);
      }
    }
    function selectTeam(id) {
      school.value=String(id);
      showSchool();
      if (matchMedia('(max-width:720px)').matches) menu.scrollTop=0;
    }
    for (const t of teams.filter(t=>t.league===league.value)) {
      const record=t.league==='Independent'?'—':t.cw+'–'+t.cl;
      const tr=line(table,t.name,record,t.w+'–'+t.l);
      tr.dataset.id=t.id;
      addMark(tr.cells[0],t.slot);
      tr.onclick=()=>selectTeam(t.id);
      school.add(new Option(t.name,t.id,false,t.id===+old));
    }
    showSchool();
  }
  document.getElementById('dynasty-year').textContent='Year '+year+' · '+(stage || (postseason?'Postseason':'Regular season'));
  league.onchange=showLeague;
  school.onchange=showSchool;
  showLeague();
  panel.hidden=false;
  menu.scrollTop=0;
  league.focus({preventScroll:true});
}

// Follow the resolved bracket. A conditional game refers to its feeder
// by tag, so a projected favorite in the native schedule never leaks in.
function dynastyTeamPath(report,id) {
  const entry=report.field.rows.find(t=>t.id===id);
  if (!entry) {
    const bowl=report.bowls.find(g=>g.sides.some(t=>t.id===id));
    if (!bowl) return null;
    const team=bowl.sides.find(t=>t.id===id);
    const opponent=bowl.sides.find(t=>t.id!==id);
    return {team,games:[{title:bowl.title,round:'Week '+(bowl.week+1),opponent,
      result:bowl.winner?(bowl.winner===id?'Win':'Loss'):'Scheduled',points:team.points}]};
  }
  const games=[];
  let feeder=null;
  for (const [i,g] of report.games.entries()) {
    const sides=[g.away,g.home];
    const index=sides.findIndex(t=>t.id===id || (feeder && t.from===feeder));
    if (index<0) continue;
    const round=i<4?'First round':i<8?'Quarterfinal':i<10?'Semifinal':'Championship';
    const title=i<4?'First round':i<10?g.site+' Bowl':'National championship';
    const opponent=sides[1-index];
    const result=g.winner?(g.winner===id?'Win':'Loss'):feeder?'If advanced':opponent.from?'Waiting':'Next';
    const game={title,round,tag:g.tag,result,venue:g.host?(g.host===id?'Home':'Away'):'',opponent,points:sides[index].points};
    // Read only the resolved bracket. A later schedule slot can still
    // contain a provisional favorite even after an earlier upset.
    if (result==='Waiting') {
      const source=report.games.find(row=>row.tag===opponent.from);
      game.contenders=[source.away,source.home];
    }
    games.push(game);
    if (result==='Loss') break;
    feeder=g.winner?null:g.tag;
  }
  return {team:entry,games};
}

function renderDynastyBracket(report,preview,leave) {
  const root=document.getElementById('bracket-rounds');
  const sheet=document.getElementById('guide-marks')?.content;
  const element=(parent,tag,cls,text)=>{
    const node=document.createElement(tag);
    node.className=cls;
    if (text!==undefined) node.textContent=text;
    parent.append(node);
    return node;
  };
  const mark=(parent,team)=>{
    if (!sheet || !Number.isInteger(team.slot)) return;
    const icon=element(parent,'span','bracket-mark');
    icon.style.backgroundImage='url("school-guide.png")';
    icon.style.backgroundPosition=-(team.slot%16)*32+'px '+(-Math.floor(team.slot/16)*32)+'px';
    icon.setAttribute('aria-hidden','true');
  };
  const rounds=['First round','Quarterfinals','Semifinals','Championship'];
  const groups=[report.games.slice(0,4),report.games.slice(4,8),report.games.slice(8,10),report.games.slice(10)];
  const active=groups.findIndex(games=>games.some(g=>!g.winner));
  const jump=document.getElementById('bracket-jump');
  const current=String(active<0?3:active);
  jump.onchange=()=>{
    const target=root.children[jump.selectedIndex];
    const offset=target.getBoundingClientRect().top-root.parentElement.querySelector('header').getBoundingClientRect().bottom;
    menu.scrollTop+=offset-12;
  };
  const title=report.games[10];
  const champion=report.champion && [title.away,title.home].find(t=>t.id===report.champion);
  document.getElementById('bracket-year').textContent='Dynasty  /  Year '+report.year;
  document.getElementById('bracket-status').textContent=preview?'Field preview':
    champion?'11 games complete':report.completed+' of 11 complete';
  const note=document.getElementById('bracket-note');
  if (preview) note.textContent='Choose playoff bowls in the dropdown. Start changes invitations, uses 11 of 33 slots and replaces the previous backup.';
  else if (champion) note.textContent=report.bowls.some(g=>!g.winner)
    ? 'Playoff complete. Check the remaining bowl games before advancing to the offseason.'
    : 'Season complete. Return to Dynasty to save your career and continue to the offseason.';
  else {
    const next=groups[active].filter(g=>!g.winner).map(g=>g.tag);
    note.textContent='Next · '+rounds[active]+'  /  '+next.join(', ')+'. Reopen the Dynasty schedule to play or simulate. Save under a new name.';
  }
  const page=document.getElementById('bowl-page');
  const bowls=document.getElementById('bowl-games');
  const status=document.getElementById('bracket-status');
  const heading=document.getElementById('bracket-title');
  const originalStatus=status.textContent;
  const finals=report.bowls.filter(g=>g.winner).length;
  const field=document.getElementById('playoff-field');
  const selectionOption=document.getElementById('selection-option');
  selectionOption.disabled=selectionOption.hidden=!report.selection;
  function drawField(data,selectionDay) {
    field.replaceChildren();
    const grid=element(field,'ol','field-grid');
    for (const team of data.rows) {
      const row=element(grid,'li','field-row');
      element(row,'b','field-seed',team.seed);
      mark(row,team);
      const school=element(row,'div','');
      element(school,'strong','',team.name);
      element(school,'small','',[team.league,team.record,team.rank && 'Rank '+team.rank].filter(Boolean).join(' · '));
      const label=element(row,'span','field-reason',team.reason);
      if (selectionDay && team.seed<=4) element(label,'small','','First-round bye');
      if (team.id===report.champion || (selectionDay && team.reason!=='At-large')) label.classList.add('earned');
    }
    if (selectionDay) {
      const detail=(label,list)=>{
        const line=element(field,'div','field-detail');
        element(line,'b','',label);
        element(line,'span','',list.join(' · '));
      };
      detail('First two out',data.outside.map(t=>'#'+t.rank+' '+t.name));
      detail(preview?'Losing bowl invitations':'Replaced invitations',data.displaced);
    }
  }
  drawField(report.field,preview);
  // Keep the preview detached. Start recomputes the draw from the live
  // career and compares it to this preview before any save is replaced.
  const sitesPage=document.getElementById('playoff-sites');
  const controls=[];
  const venues={
    Peach:'Atlanta · Jan 1', Fiesta:'Glendale · Dec 30', Cotton:'Arlington · Jan 1',
    Rose:'Pasadena · Jan 1', Orange:'Miami Gardens · Jan 14', Sugar:'New Orleans · Jan 15'
  };
  sitesPage.replaceChildren();
  element(sitesPage,'p','site-intro',preview?
    'Pick in seed order. No. 4 takes the last bowl. No. 1 also chooses the semifinal for its half of the bracket.':
    'Selections are locked. Winners keep their path through the bracket, including after an upset.');
  const picks=element(sitesPage,'div','site-grid');
  const seedOrder=dynastySiteGames.slice(0,4).map(i=>report.games[i].home);
  const captions=['Winner of 8 vs 9','Winner of 7 vs 10','Winner of 6 vs 11','Winner of 5 vs 12',
    'Winners of P05 and P06','Winners of P07 and P08'];
  function refreshSites() {
    const sites=dynastySiteGames.map(i=>report.games[i].site);
    for (const [k,{choice,detail}] of controls.entries()) {
      if (choice.tagName==='SELECT') {
        choice.replaceChildren();
        for (const site of sites.slice(k,k<4?4:6).sort())
          choice.add(new Option(site+' Bowl',site,false,site===sites[k]));
      } else choice.textContent=sites[k]+' Bowl';
      detail.textContent=venues[sites[k]];
    }
  }
  for (const [k,i] of dynastySiteGames.entries()) {
    const team=seedOrder[k];
    const card=element(picks,'div','site-card'+(team?'':' semi'));
    const meta=element(card,'div','bracket-meta');
    element(meta,'span','',report.games[i].tag+' · '+(team?'Quarterfinal':'Semifinal'));
    const editable=preview && k!==3 && k!==5;
    element(meta,'span',editable?'bracket-live':'',editable?'Choose':preview?'Assigned':'Locked');
    const line=element(card,'div','site-team');
    if (team) mark(line,team);
    const name=team?'#'+team.seed+' '+team.name:k===4?'No. 1 and 4 path':'No. 2 and 3 path';
    element(line,'strong','',name);
    element(card,'small','',captions[k]);
    const choice=element(card,editable?'select':'b','site-choice');
    const detail=element(card,'small','site-city');
    controls.push({choice,detail});
    if (editable) {
      choice.setAttribute('aria-label',name+' bowl');
      choice.onchange=()=>{
        if (stateBusy) return refreshSites();
        const next=dynastyPickSite(dynastySiteGames.map(j=>report.games[j].site),k,choice.value);
        dynastySiteGames.forEach((j,n)=>{
          const game=report.games[j];
          game.site=next[n];
          game.nativeTitle=next[n]+' Bowl';
          const card=root.querySelector('[data-game="'+game.tag+'"]');
          card.title='Dynasty schedule · '+game.tag+' · '+game.nativeTitle;
          card.querySelector('.bracket-site').textContent=game.nativeTitle;
        });
        refreshSites();
      };
    }
  }
  refreshSites();
  element(sitesPage,'p','site-intro','2026–27 reference cities and dates. Dynasty uses the game calendar and available stadiums.');
  const teamPage=document.getElementById('playoff-team');
  const picker=document.getElementById('postseason-school');
  const route=document.getElementById('postseason-route');
  const previous=picker.value;
  const back=document.getElementById('bracket-back');
  let origin=null;
  const bracketRows=[];
  let pointed=null, focused=null;
  function traceTeam() {
    const id=pointed ?? focused;
    const path=id && dynastyTeamPath(report,id);
    let feeder=null;
    for (const {card,row,team,tag} of bracketRows) {
      const game=path && path.games.find(g=>g.tag===tag);
      if (game) card.dataset.path=game.result;
      else delete card.dataset.path;
      if (game && (team.id===id || (feeder && team.from===feeder))) {
        row.dataset.path=team.from?'possible':'known';
        feeder=tag;
      } else delete row.dataset.path;
    }
  }
  function teamRow(card,team,style) {
    const row=element(card,team.id?'button':'div','bracket-side'+style);
    if (card.dataset.game) {
      bracketRows.push({card,row,team,tag:card.dataset.game});
      if (team.id) {
        row.onpointerenter=event=>{
          if (event.pointerType==='touch') return;
          pointed=team.id;
          traceTeam();
        };
        row.onpointerleave=row.onpointercancel=()=>{
          pointed=null;
          traceTeam();
        };
        row.onfocus=()=>{
          pointed=null;
          focused=team.id;
          traceTeam();
        };
        row.onblur=()=>{
          focused=null;
          traceTeam();
        };
      }
    }
    if (!team.id) return row;
    row.type='button';
    row.title='View '+team.name+' postseason path';
    row.onclick=()=>{
      const list=page.value==='0'?root:bowls;
      origin={page:page.value,round:jump.value,scroll:menu.scrollTop,list,
        index:[...list.querySelectorAll('button.bracket-side')].indexOf(row)};
      picker.value=String(team.id);
      page.value='team';
      page.onchange();
      picker.focus({preventScroll:true});
    };
    return row;
  }
  back.onclick=()=>{
    if (!origin) return leave();
    const {page:source,round,scroll,list,index}=origin;
    page.value=source;
    page.onchange();
    jump.value=round;
    menu.scrollTop=scroll;
    (list.querySelectorAll('button.bracket-side')[index] || page).focus({preventScroll:true});
  };
  picker.replaceChildren();
  const participants=[...report.field.rows,...report.bowls.flatMap(g=>g.sides)];
  for (const team of participants.sort((a,b)=>a.name.localeCompare(b.name))) {
    picker.add(new Option(team.name,String(team.id)));
  }
  picker.value=participants.some(t=>String(t.id)===previous)?previous:String(report.field.rows[0].id);
  function showTeam() {
    const {team,games}=dynastyTeamPath(report,Number(picker.value));
    route.replaceChildren();
    const banner=element(route,'div','route-team');
    mark(banner,team);
    const caption=element(banner,'div','');
    element(caption,'strong','',team.name);
    element(caption,'small','',[team.league,team.record && team.record+' before bowls',
      team.seed && 'Seed '+team.seed,team.seed<=4 && 'First-round bye'].filter(Boolean).join(' · '));
    const last=games.at(-1);
    const next=games.find(g=>g.result==='Next' || g.result==='Waiting');
    const waiting=next?.result==='Waiting';
    status.textContent=report.champion===team.id?'National champion':
      last.result==='Loss'?(team.seed?'Eliminated':'Bowl loss'):last.result==='Win'?'Bowl win':
      waiting?'Awaiting '+next.opponent.from:next?(preview?'Projected · ':'Next · ')+next.tag:
      preview?'Projected bowl':'Scheduled';
    const list=element(route,'ol','route-games');
    for (const game of games) {
      const pending=game.result==='If advanced';
      const row=element(list,'li',pending?'conditional':'');
      const stage=element(row,'div','route-stage');
      element(stage,'small','',game.title===game.round?[game.tag,game.venue].filter(Boolean).join(' · '):game.tag?game.tag+' · '+game.round:game.round);
      element(stage,'strong','',game.title);
      const opponent=game.opponent;
      const match=element(row,'div','route-opponent');
      if (opponent.id) {
        mark(match,opponent);
        element(match,'span','',(opponent.seed?'#'+opponent.seed+' ':'')+opponent.name);
      } else if (game.contenders) {
        row.className='awaiting';
        const pair=element(match,'div','route-pair');
        element(pair,'small','','Winner of '+opponent.from);
        for (const side of game.contenders) {
          const contender=element(pair,'div','');
          mark(contender,side);
          element(contender,'span','',side.id?'#'+side.seed+' '+side.name:'Winner of '+side.from);
        }
      } else element(match,'span','','Winner of '+opponent.from);
      const result=game.points===undefined?game.result:game.result+' · '+game.points+'–'+opponent.points;
      element(row,'b','route-result',preview && ['Next','Scheduled'].includes(result)?'Projected':result);
    }
    note.textContent=preview?'Preview only. Start playoff applies the entire draw and replaces your previous backup.':
      waiting?'Finish '+next.opponent.from+' to confirm the opponent for '+next.tag+'. Reopen the bracket after the result.':
      next?'Find '+next.tag+' on the Dynasty schedule. Scores show '+team.name+' first.':
      team.seed?'Scores show '+team.name+' first.':
      'Scores show your selected team first. Open the Dynasty schedule to play or simulate this bowl.';
  }
  picker.onchange=showTeam;
  const originalNote=note.textContent;
  page.value='0';
  page.onchange=()=>{
    if (pointed || focused) {
      pointed=focused=null;
      traceTeam();
    }
    const history=page.value==='selection' && !!report.selection;
    const selection=page.value==='field' || history;
    if (selection) drawField(history?report.selection:report.field,preview || history);
    const paths=page.value==='sites';
    const byTeam=page.value==='team';
    if (!byTeam) origin=null;
    back.textContent=origin?(origin.page==='0'?'Back to playoff':'Back to bowls'):'Back to menu';
    teamPage.hidden=!byTeam;
    sitesPage.hidden=!paths;
    const start=selection || paths || byTeam?-1:(Number(page.value)-1)*8;
    root.hidden=jump.hidden=selection || paths || byTeam || start>=0;
    field.hidden=!selection;
    bowls.hidden=start<0;
    heading.textContent=paths?'Playoff bowls':history?'Selection day':selection?'Playoff field':start<0?'College Football Playoff':'Bowl schedule';
    status.textContent=paths?(preview?'Selection day':'Paths locked'):selection && (preview || history)?'12 selected':start<0?originalStatus:preview?'Draw preview':finals+' of 22 complete';
    note.textContent=history?'Original poll, records and bids before bowl play. Choose Playoff field for current results.':
      selection && !preview && report.selection?'Choose Selection day to see the original poll and qualifying bids.':
      start<0?originalNote:preview?'Projected invitations · Records before bowl play. Start playoff to apply the draw.':
      'Records before bowl play. Open the Dynasty schedule to play or simulate these bowls.';
    const progress=document.getElementById('bracket-progress');
    progress.firstElementChild.style.width=(100*(start<0?report.completed/11:finals/22))+'%';
    bowls.replaceChildren();
    menu.scrollTop=0;
    progress.hidden=byTeam;
    if (byTeam) {
      heading.textContent='Team postseason';
      showTeam();
      return;
    }
    if (start<0) {
      jump.value=current;
      if (jump.offsetWidth && current!=='0') jump.onchange();
      return;
    }
    for (const game of report.bowls.slice(start,start+8)) {
      const card=element(bowls,'article','bracket-game');
      const meta=element(card,'div','bracket-meta');
      element(meta,'span','',game.title);
      element(meta,'span',game.winner?'bracket-final':'bracket-live',game.winner?'Final':'Wk '+(game.week+1));
      for (const team of game.sides) {
        const row=teamRow(card,team,game.winner===team.id?' won':game.winner?' lost':'');
        mark(row,team);
        const label=element(row,'span','bracket-team',team.name);
        element(label,'small','bowl-record',[team.league,team.record].filter(Boolean).join(' · '));
        if (game.winner) element(row,'b','bracket-score',team.points);
      }
    }
  };
  root.replaceChildren();
  groups.forEach((games,r)=>{
    const round=element(root,'section','bracket-round'+(r===active?' current':''));
    const heading=element(round,'h3','',rounds[r]);
    if (r===active) heading.setAttribute('aria-current','step');
    const slots=element(round,'div','bracket-slots');
    for (const game of games) {
      const card=element(slots,'article','bracket-game');
      card.dataset.game=game.tag;
      card.title='Dynasty schedule · '+game.tag+' · '+game.nativeTitle;
      const header=element(card,'div','bracket-meta');
      element(header,'span','',game.tag);
      element(header,'span','bracket-site',r===0?(game.host?'At '+game.home.name:'First round'):r===3?'National final':game.site+' Bowl');
      if (game.winner) element(header,'span','bracket-final','Final');
      else if (r===active && !preview) element(header,'span','bracket-live','Next');
      for (const team of [game.away,game.home]) {
        const won=team.id && game.winner===team.id;
        const row=teamRow(card,team,won?' won':game.winner?' lost':'');
        if (team.from) {
          element(row,'span','bracket-unknown','Winner of '+team.from);
          continue;
        }
        element(row,'span','bracket-seed',team.seed);
        mark(row,team);
        element(row,'span','bracket-team',team.name);
        if (game.winner) element(row,'b','bracket-score',team.points);
        else if (team.seed<=4 && r===1 && !game.away.id) element(row,'span','bracket-bye','Bye');
      }
    }
    if (r===3) {
      const trophy=element(slots,'div','bracket-trophy');
      element(trophy,'span','',champion?'National champion':'First-round byes');
      if (champion) {
        mark(trophy,champion);
        element(trophy,'strong','',champion.name);
        element(trophy,'small','','Seed '+champion.seed+'  /  '+Math.max(title.away.points,title.home.points)+'–'+Math.min(title.away.points,title.home.points));
      } else {
        const byes=element(trophy,'div','bracket-byes');
        for (const team of groups[1].map(g=>g.home).sort((a,b)=>a.seed-b.seed)) {
          const item=element(byes,'div','');
          mark(item,team);
          element(item,'small','',team.seed+'  '+team.name);
        }
      }
    }
  });
}

// The digest always covers the original snapshot, including its memory card.
// Legacy slots hold uncompressed bytes. Keep the same atomic IndexedDB key.
async function dynastyBackup(bytes) {
  const record={bytes,digest:await stateDigest(bytes),savedAt:Date.now()};
  if (typeof CompressionStream==='function' && typeof DecompressionStream==='function') {
    const stream=new Blob([bytes]).stream().pipeThrough(new CompressionStream('gzip'));
    const packed=new Uint8Array(await new Response(stream).arrayBuffer());
    if (packed.length<bytes.length) return {...record,bytes:packed,encoding:'gzip',size:bytes.length};
  }
  return record;
}

async function readDynastyBackup(record) {
  const invalid=()=>Error('No intact Dynasty backup on this card.');
  if (!(record?.bytes instanceof Uint8Array)) throw invalid();
  let bytes=record.bytes;
  if (record.encoding!==undefined) {
    if (record.encoding!=='gzip' || !Number.isSafeInteger(record.size) ||
        record.size<=0 || record.size>128*1024*1024) throw invalid();
    if (typeof DecompressionStream!=='function') throw Error('Open the backup in a browser with gzip support.');
    try {
      const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
      bytes=await readStartupState(new Response(stream));
    } catch { throw invalid(); }
    if (bytes.length!==record.size) throw invalid();
  }
  if (record.digest!==await stateDigest(bytes)) throw invalid();
  return bytes;
}

function installDynasty(plan,roster) {
  for (const row of roster) row.openingCoach=plan.coaches?.[row.id]?.join(' ');
  if (plan.players) {
    installLineups(plan,roster);
    let prepared;
    try { prepared=prepareOpeningRoster(plan); }
    catch (error) { console.warn('Keeping the original roster.',error); }
    applyStockRoster=live=>{
      if (!prepared || !openingRoster.checked) return;
      try {
        Module.openingPlayers=applyOpeningRoster(live,plan,prepared);
      } catch (error) {
        console.warn('Keeping the original roster.',error);
      }
    };
  }
  const switchCard=document.getElementById('dynasty-card');
  const panel=document.getElementById('dynasty-panel');
  const apply=document.getElementById('dynasty-apply');
  const postseason=document.getElementById('dynasty-playoff');
  const restore=document.getElementById('dynasty-restore');
  const feedback=document.getElementById('dynasty-feedback');
  switchCard.hidden=false;
  switchCard.onclick=()=>{
    const url=new URL(location.href);
    if (dynastyCard) url.searchParams.delete('dynasty');
    else url.searchParams.set('dynasty','2026');
    url.searchParams.delete('state');
    location.assign(url);
  };
  if (!dynastyCard) return;
  loadDynastyAwards=prepareDynastyAwards;
  switchCard.textContent='Use standard card';
  panel.hidden=false;
  document.getElementById('player-edition').textContent='2026 · Separate Dynasty card';
  const backupKey=()=>stateKey()+'|before-realignment';
  const records=document.getElementById('dynasty-records');
  const refresh=document.getElementById('dynasty-refresh');
  const automatic=document.getElementById('dynasty-auto');
  const preference=artPreference('dynasty-auto');
  let candidate=0, since=0, handled=0;
  try { automatic.checked=localStorage.getItem(preference)!=='0'; } catch {}
  function rememberAuto() {
    try { localStorage.setItem(preference,automatic.checked?'1':'0'); } catch {}
    candidate=handled=0;
  }
  automatic.onchange=rememberAuto;
  watchDynasty=()=>{
    if (!automatic.checked || !Module._ps2web_rollover_schedule || stateBusy || room ||
        Module.noCard || !menu.hidden || !Module.running || dynastyUpdating) return;
    const key=Module._ps2web_rollover_schedule()>>>0;
    if (key!==candidate) {
      candidate=key;
      since=performance.now();
      if (!key) handled=0;
      return;
    }
    if (!key || key===handled || performance.now()-since<1500) return;
    handled=key;
    dynastyUpdating=true;
    syncSettingsPause();
    change(false,false,key).finally(()=>{
      dynastyUpdating=false;
      syncSettingsPause();
    });
  };
  const board=document.getElementById('dynasty-bracket');
  const back=document.getElementById('bracket-back');
  const commit=document.getElementById('bracket-start');
  const resume=document.getElementById('bracket-resume');
  const message=document.getElementById('bracket-note');
  const leave=()=>{
    board.hidden=true;
    commit.onclick=null;
    if (!menu.hidden) postseason.focus();
  };
  back.onclick=leave;
  resume.onclick=closeMenu;
  function showBracket(report,preview) {
    if (!settingsPaused || menu.hidden) return;
    renderDynastyBracket(report,preview,leave);
    board.hidden=false;
    document.getElementById('bowl-page').onchange();
    commit.hidden=!preview;
    resume.hidden=preview;
    commit.onclick=null;
    if (preview) {
      commit.onclick=()=>change(false,true,0,{
        field:JSON.stringify([report.year,report.games,report.bowls,report.field]),
        sites:dynastySiteGames.map(i=>report.games[i].site)
      });
    }
    back.disabled=false;
    back.focus({preventScroll:true});
  }
  async function change(undo, playoff=false, expected=0, approved='',titles=null) {
    if (stateBusy || !Module.running || !settingsPaused || room || Module.noCard) {
      feedback.textContent=playoff ? 'Open Menu at the Dynasty bowl schedule after the conference title games.' :
        'Start a local Dynasty and open Menu during Week 1.';
      return;
    }
    if (titles && !confirm('Use conference standings for these title games?\n\n'+
        titles.changes.map(c=>c.text).join('\n\n')+
        '\n\nOther games stay unchanged. This replaces the last Dynasty backup.')) return;
    if (!titles && !expected && !playoff && !confirm(undo ? 'Restore the last Dynasty backup, including its Dynasty card?' :
        'Apply the 2026 schedule and conferences? In Year 1, this adds 2026 players and coaches. Teams with named players keep their roster. This replaces the previous alignment backup on this card.')) return;
    records.hidden=true;
    setStateBusy(true);
    menu.setAttribute('aria-busy','true');
    menuToggle.disabled=switchCard.disabled=true;
    automatic.disabled=apply.disabled=restore.disabled=postseason.disabled=true;
    if (approved) {
      back.disabled=commit.disabled=true;
      message.textContent='Checking the field and saving a backup…';
    }
    feedback.textContent=undo ? 'Checking backup…' : 'Checking Dynasty tables…';
    const report={};
    try {
      let bytes;
      if (undo) {
        const record=await stateSlot(undefined,backupKey());
        bytes=await readDynastyBackup(record);
        if (!await prepareStateRestore(bytes)) { feedback.textContent='Restore canceled.'; return; }
      } else {
        await requestState(false);
        const original=FS.readFile(STATE_FILE);
        const info=inspectState(original);
        checkStateGame(info);
        if (!info.hasCard) throw Error('A separate Dynasty card is required.');
        const rules=playoff ? football2026(roster,'dynasty') : null;
        if (playoff && approved) rules.sites=approved.sites;
        bytes=titles ? applyDynastyTitles(original.slice(),plan,roster,titles) :
          alignDynasty(original.slice(),plan,report,rules,expected);
        if (report.unchanged) {
          feedback.textContent='Week 1 schedule already aligned.';
          return;
        }
        if (playoff) {
          if (!approved || !report.changed) {
            feedback.textContent=report.changed ? 'Preview only. Original bowls retained.' : report.text.split('\n')[0];
            if (!report.changed) {
              try { report.selection=await dynastySelection(report,false,stateKey(),stateSlot,stateDigest); }
              catch { report.selection=null; }
            }
            showBracket(report,report.changed);
            return;
          }
          if (approved.field!==JSON.stringify([report.year,report.games,report.bowls,report.field])) {
            throw Error('The field changed. Reopen the playoff to review the draw.');
          }
        }
        new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength).setUint32(bytes.length-4,stateChecksum(bytes.subarray(0,-4)),true);
        inspectState(bytes);
        feedback.textContent='Saving a Dynasty backup…';
        try {
          await stateSlot(await dynastyBackup(original),backupKey());
        } catch {
          throw Error('Backup failed. Check available browser storage and retry. Your Dynasty is unchanged.');
        }
      }
      if (!settingsPaused || room) throw Error('Keep Menu open until the change finishes.');
      FS.writeFile(STATE_FILE,bytes);
      await requestState(true);
      applyStateShape(inspectState(bytes));
      if (undo) {
        automatic.checked=false;
        rememberAuto();
      } else if (report.fingerprint) {
        // Vblank can still publish the pre-load key until the next sample.
        // Require a new stability interval before considering another edit.
        candidate=0;
        handled=report.fingerprint;
      }
      feedback.textContent=titles ? 'Title games updated. Reopen the schedule and save your Dynasty.' :
        undo ? 'Dynasty backup restored. Automatic refresh is off.' : playoff ? 'Playoff started. Reopen the schedule and save your Dynasty.' :
        `Year ${report.year} · Aligned 120 teams and ${report.games} games. ${report.coaches ? report.coaches+' coaches named. ' : ''}${report.players ? report.players+' players named. ' : ''}Reopen Team Schedule and save the career.`;
      if (playoff) {
        report.selection=report.field;
        report.field={rows:report.selection.rows.map((t,i)=>({...t,rank:undefined,
          reason:dynastySeedStatus(report,t.id,i)}))};
        try {
          const saved=await dynastySelection({...report,field:report.selection},true,stateKey(),stateSlot,stateDigest);
          if (!saved) throw Error();
        } catch {
          feedback.textContent+=' Selection details available only until you close this view.';
        }
        showBracket(report,false);
      }
      if (expected) note('Year '+report.year+' · Schedule refreshed. Save your Dynasty.');
    } catch (error) {
      if (approved) leave();
      if (expected) note('Schedule unchanged. Check Dynasty tools in Menu.');
      feedback.textContent=error.name==='QuotaExceededError' ? 'Not enough space for a backup. No changes applied.' : error.message;
    } finally {
      try { FS.unlink(STATE_FILE); } catch {}
      setStateBusy(false);
      back.disabled=commit.disabled=false;
      menu.removeAttribute('aria-busy');
      menuToggle.disabled=switchCard.disabled=false;
      automatic.disabled=apply.disabled=restore.disabled=postseason.disabled=false;
    }
  }
  refresh.onclick=async ()=>{
    if (stateBusy || !Module.running || !settingsPaused || room) {
      feedback.textContent='Open a local Dynasty to read the schedule.';
      return;
    }
    setStateBusy(true);
    records.hidden=true;
    refresh.disabled=true;
    feedback.textContent='Reading season…';
    try {
      await requestState(false);
      const bytes=FS.readFile(STATE_FILE);
      checkStateGame(inspectState(bytes));
      const snapshot=dynastyRecords(bytes,plan,roster,football2026(roster,'dynasty'));
      if (snapshot.postseason && !snapshot.tenBid) {
        const field=await dynastySelection(snapshot.postseason,false,stateKey(),stateSlot,stateDigest).catch(()=>null);
        const pick=field?.rows.find(t=>t.league==='Big Ten' && t.reason?.startsWith('Big Ten '));
        if (pick) snapshot.tenBid={id:pick.id,step:'poll tiebreak'};
      }
      if (settingsPaused) {
        renderDynastyRecords(snapshot);
        setupTitleReview(snapshot,()=>change(false,false,0,'',{
          year:snapshot.year,changes:snapshot.titleChanges
        }));
      }
      feedback.textContent='';
    } catch (error) {
      feedback.textContent=error.message;
    } finally {
      try { FS.unlink(STATE_FILE); } catch {}
      setStateBusy(false);
      refresh.disabled=false;
    }
  };
  apply.onclick=()=>change(false);
  postseason.onclick=()=>change(false,true);
  restore.onclick=()=>change(true);
}
