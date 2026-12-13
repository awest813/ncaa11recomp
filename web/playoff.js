// Included only in season releases by package_web.py. School IDs are disc IDs.
function football2026(roster, disc) {
  const field = [30, 103, 68, 109, 92, 91, 49, 16, 36, 94, 37, 12];
  const major = ['ACC', 'Big Ten', 'Big 12', 'SEC'];
  const other = ['American', 'CUSA', 'MAC', 'Mountain West', 'Pac-12', 'Sun Belt'];
  const teams = new Map(roster.filter(t => t.id && t.level !== 'Inactive').map(t => [t.id, t]));
  const fbs = [...teams.values()].filter(t => t.level === 'FBS');
  const rules = '2026-cfp12-v1';
  function check(ok, message = 'Invalid season file') {
    if (!ok) throw Error(message);
  }
  function ordered(ids) {
    check(Array.isArray(ids) && new Set(ids).size === ids.length &&
      ids.every(id => teams.get(id)?.level === 'FBS'), 'Choose distinct playable FBS teams.');
  }
  const otherBid = ranks => ranks.find(id => other.includes(teams.get(id).league));
  // Rankings include the ordered qualifiers even if outside the published top 25.
  function select(ranks, champs) {
    ordered(ranks);
    check(ranks.length >= 12, 'Rank at least 12 teams.');
    const bids = major.map(league => {
      const id = champs[league];
      check(teams.get(id)?.league === league && ranks.includes(id), 'Rank the ' + league + ' champion.');
      return id;
    });
    const best = otherBid(ranks);
    check(best, 'Include the highest ranked team from the other six conferences.');
    const chosen = new Set([...bids, best]);
    if (ranks.slice(0, 12).includes(68)) chosen.add(68);
    for (const id of ranks) if (chosen.size < 12) chosen.add(id);
    return ranks.filter(id => chosen.has(id));
  }
  // Positive numbers are seeds. Negative numbers are winners of earlier games.
  const paths = [
    [9,8,'Dec 18 · Campus'], [12,5,'Dec 19 · Campus'], [10,7,'Dec 19 · Campus'], [11,6,'Dec 19 · Campus'],
    [-1,1,'Jan 1 · Peach'], [-2,4,'Jan 1 · Rose'], [-3,2,'Dec 30 · Fiesta'], [-4,3,'Jan 1 · Cotton'],
    [-6,-5,'Jan 14 · Orange'], [-8,-7,'Jan 15 · Sugar'], [-9,-10,'Jan 25 · Las Vegas']
  ];
  function result(game, away, home) {
    check(away && home && game.away === away && game.home === home && game.source === 'manual',
      'Check the matchup and round.');
    check([game.a,game.h].every(n => Number.isInteger(n) && n >= 0 && n <= 255) && game.a !== game.h,
      'Enter two different final scores from 0 to 255, including overtime.');
    return game.a > game.h ? away : home;
  }
  function bracket(s) {
    check(s.rules === rules && s.disc === disc && Array.isArray(s.games) && s.games.length === 11);
    check(['published','custom','ranked','season'].includes(s.mode));
    ordered(s.seeds);
    check(s.seeds.length === (s.mode === 'season' ? 0 : 12));
    if (s.mode === 'published') check(field.every((id,i) => s.seeds[i] === id));
    if (s.mode === 'ranked') {
      const selected = select(s.ranks, s.champs);
      check(selected.every((id,i) => s.seeds[i] === id));
    }
    check(Array.isArray(s.schedule) && s.schedule.length <= 5000);
    for (const g of s.schedule) {
      const t = teams.get(g.away);
      check(t && g.away !== g.home && t.league !== 'Independent' && t.league === teams.get(g.home)?.league);
      result(g, g.away, g.home);
    }
    const games = [];
    const resolve = n => n > 0 ? s.seeds[n-1] : games[-n-1].winner;
    paths.forEach(([v,h,site], i) => {
      const away = resolve(v), home = resolve(h), score = s.games[i];
      const winner = score === null ? null : result(score, away, home);
      games.push({away, home, site, score, winner, ready: !!(away && home && !winner)});
    });
    if (s.pending && s.mode === 'season') {
      const {away,home} = s.pending;
      const t = teams.get(away);
      check(t && away !== home && t.league !== 'Independent' && teams.get(home)?.league === t.league);
    } else if (s.pending) {
      const {index,away,home} = s.pending;
      check(index < 4 ? s.pending.venue === 'campus' : ['bowl','substitute'].includes(s.pending.venue));
      check(Number.isInteger(index) && games[index]?.ready && games[index].away === away && games[index].home === home);
    }
    return games;
  }
  // The annual Army–Navy game is outside the American standings.
  // Keep its score in the ledger, including in seasons saved before this rule.
  function annualRivalry({away,home}) {
    return (away===8 && home===57) || (away===57 && home===8);
  }
  function standings(s, league) {
    const rows = new Map([...teams.values()].filter(t => t.league === league)
      .map(t => [t.id, { ...t, w:0, l:0, overallWins:0, overallLosses:0 }]));
    for (const g of s.schedule) if (rows.has(g.away)) {
      const win = g.a > g.h;
      rows.get(g.away)[win ? 'overallWins' : 'overallLosses']++;
      rows.get(g.home)[win ? 'overallLosses' : 'overallWins']++;
      if (annualRivalry(g)) continue;
      rows.get(g.away)[win ? 'w' : 'l']++;
      rows.get(g.home)[win ? 'l' : 'w']++;
    }
    const pct = t => t.w / (t.w+t.l || 1);
    return [...rows.values()].sort((a,b) => pct(b)-pct(a) || b.w-a.w || a.name.localeCompare(b.name));
  }
  function create(mode = 'published', seeds = field) {
    return {rules, disc, mode, seeds:[...seeds], games:Array(11).fill(null), schedule:[], pending:null};
  }
  return {result, create, bracket, standings, annualRivalry, select, otherBid, teams, fbs, major, field, check, rules, paths};
}

function mountPlayoff(roster, disc, openSettings, closeSettings) {
  const {result, create, bracket, standings, annualRivalry, select, teams, fbs, major, field, check, rules} = football2026(roster, disc);
  const root = document.getElementById('playoff'), launch = document.getElementById('launch-playoff');
  const toggle = document.getElementById('playoff-toggle');
  launch.hidden = toggle.hidden = false;
  const labels = {season:'Conference season', published:'2026 playoff', custom:'Custom playoff', ranked:'Ranked playoff'};
  const storageKey = rules + '-' + disc;
  let db, saved = [], current = null, busy = false;
  const name = id => teams.get(id)?.name || 'TBD';
  function el(tag, text, parent = root) {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }
  const message = document.getElementById('playoff-status');
  async function run(fn) {
    if (busy) return;
    busy = true;
    message.textContent = '';
    try { await fn(); }
    catch (error) {
      message.textContent = error.name==='QuotaExceededError' ?
        'Browser storage is full. Your previous results are unchanged. Free space and retry.' :
        error.message || 'Unable to save season.';
    }
    finally { busy = false; }
  }
  function button(title, fn, parent) {
    const b = el('button', title, parent);
    b.type = 'button';
    b.onclick = () => run(fn);
    return b;
  }
  function pick(title, pairs, value, parent = root) {
    const box = el('select', '', parent);
    box.setAttribute('aria-label', title);
    for (const [id, label] of pairs) box.add(new Option(label, id));
    if (value != null) box.value = value;
    return box;
  }
  function section(title) {
    root.replaceChildren();
    const heading = el('strong', title);
    heading.tabIndex = -1;
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:'nearest'});
  }
  function info(text) { el('p', text).className = 'muted'; }
  function actions() { const row = el('div',''); row.className = 'playoff-actions'; return row; }
  async function load() {
    if (!db) db = await new Promise((resolve,reject) => {
      const req = indexedDB.open(storageKey, 1);
      let blocked = false;
      req.onblocked = () => {
        blocked = true;
        reject(Error('Close other player tabs and reopen Playoff.'));
      };
      req.onupgradeneeded = () => {
        if (blocked) req.transaction.abort();
        else req.result.createObjectStore('seasons', {keyPath:'id'});
      };
      req.onsuccess = () => {
        const connection=req.result;
        if (blocked) return connection.close();
        connection.onversionchange = connection.onclose = () => {
          if (db===connection) db=null;
          connection.close();
        };
        resolve(connection);
      };
      req.onerror = () => reject(req.error);
    });
    const records = await new Promise((resolve,reject) => {
      const tx = db.transaction('seasons');
      const req = tx.objectStore('seasons').getAll();
      tx.oncomplete = () => resolve(req.result);
      tx.onabort = () => reject(tx.error || Error('Could not read saved seasons. Reopen Playoff.'));
    });
    // One unreadable season must not prevent access to other saves or import.
    saved = records.filter(s => {
      try {
        if (!s || typeof s.id!=='string' || !s.id || !Number.isSafeInteger(s.revision) ||
            s.revision<1 || !Number.isFinite(s.updated)) return false;
        bracket(s);
        return true;
      } catch { return false; }
    }).sort((a,b) => b.updated-a.updated);
    current = saved[0] || null;
    home();
    const skipped=records.length-saved.length;
    if (skipped) message.textContent='Could not open '+skipped+' saved '+(skipped===1?'season':'seasons')+
      '. The original data is still stored. Import a backup to recover it.';
  }
  async function save(data, fresh = false) {
    check(db,'Storage was closed. Reopen Playoff to refresh your seasons.');
    const s = {...data, updated:Date.now(), id:fresh ?
      [...crypto.getRandomValues(new Uint8Array(16))].map(n => n.toString(16).padStart(2,'0')).join('') : current.id,
      revision:fresh ? 1 : current.revision+1};
    bracket(s);
    await new Promise((resolve,reject) => {
      const tx = db.transaction('seasons','readwrite');
      const store = tx.objectStore('seasons');
      tx.oncomplete = resolve;
      tx.onabort = () => reject(tx.error || Error('This season changed in another tab. Reopen Playoff to refresh.'));
      if (fresh) store.add(s);
      else {
        const req = store.get(s.id);
        req.onsuccess = () => {
          if (req.result?.revision !== s.revision-1) tx.abort();
          else store.put(s);
        };
      }
    });
    current = s;
    saved = [s,...saved.filter(x => x.id !== s.id)];
    home();
  }
  function home() {
    if (!current) return start();
    section('2026  /  Postseason');
    {
      const menu = pick('Saved seasons', saved.map(s => [s.id, labels[s.mode] + ' · ' +
        new Date(s.updated).toLocaleString() + ' · ' + s.id.slice(0,4)]), current.id);
      menu.onchange = () => run(() => {
        current = saved.find(s => s.id === menu.value);
        home();
      });
      if (current.mode === 'season') {
        const count = current.schedule.length;
        info(count + (count===1 ? ' game saved.' : ' games saved.') + ' Pick champions after playing your schedule.');
        if (current.pending) button(annualRivalry(current.pending) ? 'Resume Army–Navy / enter final' : 'Resume league game / enter final', leagueGame);
        else {
          button('Conference games & standings', () => leaguePage());
          button('Select playoff from rankings', () => editor(true, true));
        }
      } else draw();
    }
    const row = actions();
    button('New season or playoff', start, row);
    button('Export', () => {
      const a = document.createElement('a');
      a.download = 'football-2026-' + current.id + '.json';
      a.href = URL.createObjectURL(new Blob([JSON.stringify(current)],{type:'application/json'}));
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }, row);
    importButton(row);
  }
  function start() {
    section('2026  /  New tournament');
    info('Play each game in Play Now and enter its final here. This browser saves each season separately.');
    button('2026 playoff · published seeds', () => save(create(), true));
    button('Conference season', () => save(create('season', []), true));
    button('Seed my own bracket', () => editor(false));
    button('Use rankings & champions', () => editor(true));
    if (current) button('Back to saved seasons', home);
    else importButton();
  }
  function importButton(row) {
    const file = el('input','');
    file.type = 'file';
    file.accept = '.json';
    file.hidden = true;
    file.onchange = () => run(async () => {
      const f = file.files[0];
      if (!f) return;
      check(f.size < 2000000, 'Season file too large.');
      await save(JSON.parse(await f.text()), true);
    });
    button('Import season', () => file.click(), row);
  }
  const choices = list => list.map(t => [t.id, t.name + ' · ' + t.league]);
  function editor(ranked, fromSeason = false) {
    section(ranked ? 'Rankings & conference champions' : 'Seed the field');
    const champs = {};
    if (ranked) {
      info('Choose the four champions. Ties and title games are your call.');
      for (const league of major) {
        const rows = fromSeason ? standings(current,league) : fbs.filter(t => t.league === league);
        const label = el('label', league);
        champs[league] = pick(league + ' champion', [...(fromSeason ? [[0,'Choose champion']] : []), ...rows.map(t => [t.id, t.name +
          (fromSeason ? ' · ' + t.w + '–' + t.l : '')])], fromSeason ? 0 : field.find(id => teams.get(id).league === league), label);
      }
      info('Order the top 12, then add missing champions and the best team from the other six leagues in rank order. Notre Dame qualifies if ranked in the top 12.');
    }
    info('Seeds 1–4 get byes. Only playable FBS schools are listed. The conference guide identifies unavailable schools.');
    const order = ranked ? [...field.slice(0,11),102,12,0,0,0,0] : field;
    const boxes = order.map((id,i) => {
      const label = el('label', String(i+1));
      label.className = 'playoff-seed';
      return pick((ranked ? 'Rank ' : 'Seed ') + (i+1), [...(i>=12 ? [[0,'Optional qualifier']] : []),...choices(fbs)], id, label);
    });
    button('Create bracket', () => {
      const ranks = boxes.map(b => +b.value).filter(Boolean);
      const winners = Object.fromEntries(major.map(k => [k,Number(champs[k]?.value)]));
      const s = create(ranked ? 'ranked' : 'custom', ranked ? select(ranks,winners) : ranks);
      if (ranked) Object.assign(s,{ranks,champs:winners});
      if (fromSeason) s.schedule = current.schedule;
      return save(s,true);
    });
    button('Cancel', home);
  }
  function scores(away,homeTeam,commit) {
    const choices = [['','Final score'],...Array.from({length:256},(_,i) => [i,String(i)])];
    const inputs = [away,homeTeam].map(id => {
      const label = el('label', name(id));
      return pick(name(id)+' final score',choices,'',label);
    });
    button('Confirm manual result', () => {
      check(inputs.every(b => b.value !== ''), 'Enter both final scores.');
      const g = {away,home:homeTeam,a:+inputs[0].value,h:+inputs[1].value,source:'manual'};
      result(g,away,homeTeam);
      if (confirm(name(away)+' '+g.a+' – '+g.h+' '+name(homeTeam)+' · Save final?')) return commit(g);
    });
  }
  function leaguePage(league = 'ACC') {
    section('Conference standings');
    const leagues = [...new Set([...teams.values()].map(t => t.league))].sort();
    const box = pick('Conference standings', leagues.map(l => [l,l]),league);
    box.onchange = () => leaguePage(box.value).focus({preventScroll:true});
    const list = standings(current,league);
    const missing = roster.filter(t => t.league === league && !t.id);
    info(list.length + ' playable · ' + list[0].level + (missing.length ? ' · Unavailable here — '+missing.map(t=>t.name).join(', ') : ''));
    if (current.mode === 'season' && list.length > 1 && league !== 'Independent') {
      info('Schedule a matchup in Play Now. Return here for the final.');
      const visitor = pick('Visitor',choices(list),list[0].id,el('label','Visitor'));
      const host = pick('Home',choices(list),list[1].id,el('label','Home'));
      function update() {
        entry.replaceChildren();
        const away = +visitor.value, homeTeam = +host.value;
        if (away === homeTeam) return el('p','Pick different schools.',entry);
        if (annualRivalry({away,home:homeTeam})) {
          el('p','Army–Navy counts toward overall records only.',entry).className='rivalry-note';
        }
        button('Save matchup & continue', async () => {
          await save({...current,pending:{away,home:homeTeam}});
          leagueGame();
        }, entry);
      }
      const entry = el('div','');
      visitor.onchange = host.onchange = update;
      update();
    }
    if (league === 'Independent') info('Independent schools have no league record.');
    else {
      const table = el('table','');
      table.className='league-records';
      table.setAttribute('aria-label',league+' standings');
      const head=el('tr','',el('thead','',table));
      for (const title of ['School','Conf','Overall']) el('th',title,head).scope='col';
      const body=el('tbody','',table);
      const marks=document.getElementById('guide-marks')?.content;
      for (const t of list) {
        const row=el('tr','',body);
        const cell=el('th','',row);
        cell.scope='row';
        const school=el('span','',cell);
        school.className='league-school';
        if (marks && Number.isInteger(t.slot)) {
          const logo=el('span','',school);
          logo.className='league-mark';
          logo.setAttribute('aria-hidden','true');
          logo.style.backgroundPosition=-(t.slot%16)*24+'px '+(-Math.floor(t.slot/16)*24)+'px';
        }
        el('span',t.name,school);
        el('td',t.w+'–'+t.l,row);
        el('td',t.overallWins+'–'+t.overallLosses,row);
      }
      info('Sorted by conference win percentage, wins and school name. Overall includes all games saved here.');
      const games=current.schedule.filter(g=>teams.get(g.away).league===league).reverse();
      if (games.length) {
        el('strong','Final scores');
        const filter=pick('Filter final scores by school',[[0,'All schools'],...list.map(t=>[t.id,t.name])],0);
        const finals=el('div','');
        finals.className='league-finals';
        filter.onchange=()=>{
          finals.replaceChildren();
          const id=Number(filter.value);
          const results=games.filter(g=>!id || g.away===id || g.home===id);
          if (!results.length) el('p','No finals for '+name(id)+' yet.',finals);
          for (const g of results) {
            const line=el('div','',finals);
            if (annualRivalry(g)) el('small','Army–Navy · Nonconference',line);
            el('span',name(g.away),line).className=g.a>g.h?'winner':'';
            el('b',g.a+'–'+g.h,line);
            el('span',name(g.home),line).className=g.h>g.a?'winner':'';
          }
        };
        filter.onchange();
      }
    }
    button(current.mode==='season'?'Back to season':'Back to bracket', home);
    return box;
  }
  function leagueGame() {
    const {away,home:host} = current.pending;
    const league = teams.get(away).league;
    section(annualRivalry(current.pending) ? 'Army–Navy · Nonconference' : league + ' · League game');
    instructions(away,host);
    scores(away,host, async g => {
      await save({...current,pending:null,schedule:[...current.schedule,g]});
      leaguePage(league);
    });
    button('Cancel pending matchup', () => save({...current,pending:null}));
    button('Season', home);
  }
  function instructions(away,host) {
    const team = id => name(id) + ' (' + teams.get(id).division + ' list)';
    info('Visitor — ' + team(away) + ' · Home — ' + team(host));
    info('Start or resume the player. Choose Play Now, select both teams, venue, sides and uniforms manually. Reopen Menu → Playoff to enter the final. No game state is saved here.');
    button('Return to player', closeSettings);
  }
  function draw() {
    const s = current, games = bracket(s);
    const seed = id => id ? '#' + (s.seeds.indexOf(id)+1) + ' ' + name(id) : 'TBD';
    const count = games.filter(g => g.score).length;
    el('strong',games[10].winner ? 'Champion · '+seed(games[10].winner) : labels[s.mode]+' · '+count+' of 11 finals');
    if (s.pending) button('Resume matchup / enter final', () => matchup(s.pending.index));
    if (s.schedule.length) button('Conference records', () => leaguePage());
    if (s.mode === 'ranked') info(major.map(l => l+' · '+name(s.champs[l])).join('  /  '));
    const next = games.findIndex(g => g.ready);
    games.forEach((g,i) => {
      const title = {0:'First round',4:'Quarterfinals',8:'Semifinals',10:'Championship'}[i];
      if (title) el('strong',title);
      const label = g.site+'\n'+seed(g.away)+(g.score ? '  '+g.score.a+' – '+g.score.h+'  ' : i<4 ? ' at ' : ' vs ')+seed(g.home);
      const b = button(label, () => matchup(i));
      if (g.home && g.away && document.getElementById('guide-marks')?.content) {
        const logos = el('span','',b);
        logos.className = 'playoff-logos';
        for (const id of [g.away,g.home]) {
          const slot = teams.get(id).slot;
          const icon = el('span','',logos);
          icon.style.backgroundPosition = -(slot % 16)*28 + 'px ' + -Math.floor(slot/16)*28 + 'px';
        }
      }
      b.disabled = !g.ready || !!s.pending && s.pending.index !== i;
      b.className = 'playoff-game';
      if (i === (s.pending?.index ?? next)) b.classList.add('playoff-next');
    });
  }
  function matchup(index) {
    const s = current, g = bracket(s)[index];
    check(g?.ready);
    section(g.site);
    if (!s.pending) {
      info(name(g.away)+' at '+name(g.home));
      info(index < 4 ? 'Use the home team’s stadium.' : 'Select the bowl site manually or confirm a substitute stadium available in Play Now.');
      const venue = index < 4 ? null : pick('Venue choice', [['bowl',g.site],['substitute','Use a substitute stadium']]);
      button('Save matchup & continue', async () => {
        await save({...s,pending:{index,away:g.away,home:g.home,venue:venue?.value || 'campus'}});
        matchup(index);
      });
    } else {
      if (s.pending.venue === 'substitute') info('Use your substitute stadium.');
      instructions(g.away,g.home);
      scores(g.away,g.home, score => {
        const games = s.games.slice();
        games[index] = {...score,venue:s.pending.venue};
        return save({...s,games,pending:null});
      });
      button('Cancel pending matchup', () => save({...s,pending:null}));
    }
    button('Bracket', home);
  }
  function show() {
    root.hidden = false;
    toggle.setAttribute('aria-expanded','true');
    run(load);
  }
  launch.onclick = () => { openSettings(); show(); };
  toggle.onclick = () => {
    if (root.hidden) show();
    else { root.hidden = true; toggle.setAttribute('aria-expanded','false'); }
  };
}
