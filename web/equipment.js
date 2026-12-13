// Guide diagrams describe colors only. The same selectors ultimately
// choose the GPU artwork for both the guide and Player settings.
function equipmentLooks(team, choice, alternate) {
  let [helmet,home,pants,away,road]=team.kit;
  const white='f8f9fb',black='101013',gold='d7b36b';
  let awayHelmet;
  const extra=[];
  let stripe='',cuff='',hint='';
  switch (team.name) {
    case 'Georgia':
      home='c41125';
      pants=road='e2e3e4';
      break;
    case 'Kentucky':
      if (choice.wildcats===1) helmet='1756b4';
      if (choice.wildcats===2) awayHelmet='1756b4';
      hint='White helmet for Home, blue for Away.';
      break;
    case 'LSU':
      if (choice.lsu===1) helmet=pants=road=white;
      if (choice.lsu===2) awayHelmet=road=white;
      hint='Pick Home for white or Away for purple. The helmet and pants change together.';
      break;
    case 'UCF':
      if (choice.knights===1) { helmet=gold; pants=road=white; }
      if (choice.knights===2) { awayHelmet=gold; road=white; }
      hint='Black for Home, gold and white for Away.';
      break;
    case 'Louisville':
      if (choice.cardinals===1) helmet=black;
      extra.push(['Alternate H1',choice.cardinals===2?black:helmet,black,black]);
      hint=choice.cardinals===2?'Alternate H1 uses the black helmet.':'Pick the black helmet and Alternate H1 for all black.';
      break;
    case 'TCU':
      if (choice.frogs) { home=black; pants='502989'; }
      break;
    case 'Georgia Tech':
      home=pants=['393b40','dac077',white][choice.jackets];
      break;
    case 'Penn State':
      if (alternate) { stripe='041e42'; cuff=white; }
      hint='The alternate adds white home cuffs and a navy stripe to both pairs of pants.';
      break;
    case 'Ole Miss':
      helmet=['132442','1686bd',white,white,white][choice['rebel-shell']];
      home=['132442','cf142b','132442','1686bd'][choice['rebel-shirt']];
      if (choice['rebel-pants']) pants=road=white;
      extra.push(['Alternate H1',helmet,'cf142b',pants]);
      hint='Jersey accents change the Away lettering. Alternate H1 stays red.';
      break;
  }
  return {looks:[['Home',helmet,home,pants],['Away',awayHelmet || helmet,away,road],...extra],stripe,cuff,hint};
}

// Decode the atlas pattern in the jersey's own palette. The crown and
// pants retain the school's primary color when the road jersey is white.
function equipmentTrim(team,choice,title,shirt,stripe) {
  const [primary,accent]=team.colors;
  const white='f8f9fb',black='101013';
  const home=title!=='Away';
  let ink=shirt===white?primary:'ffffff',edge;
  let [crown='',bands='',word='',pants='']=team.trim || [];
  const palette={p:primary,a:accent,w:white,k:black};
  switch (team.name) {
    case 'Penn State': crown='p'; break;
    case 'Nebraska': crown='p'; bands='^ww'; break;
    case 'Ohio State': crown='kwpwk'; break;
    case 'Alabama': crown='w'; break;
    case 'Oklahoma': crown='w'; break;
    case 'LSU': bands=home?'^pap':'^awa'; pants='pwp'; word='LSU'; break;
    case 'Georgia':
      palette.r='cb1426'; crown='w'; pants='wrw'; edge=home?black:'c41125';
      if (!home) ink=black;
      break;
    case 'UCF': edge='d7b36b'; if (!home) ink=black; break;
    case 'Tennessee': crown='p'; pants='pwp'; break;
    case 'Clemson': palette.a='522d80'; pants=home?'awa':'pwp'; break;
    case 'Kentucky': crown=(choice.wildcats===1 || (choice.wildcats===2 && !home))?'w':'b'; palette.b='50bcf0'; word='KENTUCKY'; break;
    case 'Texas': bands='ww'; word='TEXAS'; break;
    case 'James Madison': pants='pap'; break;
    case 'Mississippi State':
      crown='w'; bands='wsw'; palette.s='b7b5bb'; pants='pwp'; word='MISSISSIPPI STATE'; break;
    case 'Louisville': word='LOUISVILLE'; break;
    case 'North Carolina': word='CAROLINA'; break;
    case 'Ole Miss':
      palette.r='cf142b'; palette.b='1686bd'; palette.n='132442';
      crown=['r','r','r','rnr','rbr'][choice['rebel-shell']];
      bands='^ww';
      if (!home) ink=['cf142b','cf142b','132442','1686bd'][choice['rebel-shirt']];
      if (!choice['rebel-pants']) pants='nrn';
      break;
    case 'Georgia Tech':
      ink=home?['dac077',white,'c3a351'][choice.jackets]:'c3a351';
      edge=home && !choice.jackets?white:black;
      palette.g=shirt===white?'b7a15f':choice.jackets?white:'dac077';
      bands='gg'; break;
  }
  const decode=(pattern,colors)=>Array.from(pattern,k=>colors[k]);
  const shoulder=bands.startsWith('^');
  const sleeveColors=team.name==='LSU'?palette:{...palette,p:shirt,w:ink};
  const legBands=team.legBands?.[home?0:1];
  return {ink,edge,word,shoulder,crown:decode(crown,palette),
    bands:decode(bands.replace(/^\^/,''),sleeveColors),pants:legBands || (stripe?[stripe]:decode(pants,palette)),
    cropped:team.name==='Nebraska'};
}

function drawEquipmentTrim(svg,trim) {
  function path(group,d,color,width) {
    const node=document.createElementNS(svg.namespaceURI,'path');
    node.setAttribute('fill','none');
    node.setAttribute('stroke','#'+color);
    node.setAttribute('stroke-width',width);
    node.setAttribute('d',d);
    svg.querySelector(group).append(node);
  }
  trim.crown.forEach((color,i)=>{
    const y=13.2+i*(trim.crown.length>3 ? 0.85:1.25);
    path('.crown',`M16 ${y+1} Q34 ${y-4} 40 ${y+13}`,color,trim.crown.length===1?2:trim.crown.length>3 ? 0.9:1.3);
  });
  trim.bands.forEach((color,i)=>{
    const gap=trim.bands.length===2?4:2.3;
    const x=54+i*gap,y=23+i*gap;
    path('.sleeves',trim.shoulder
      ?`M${x} ${12-i}l5 12 M${150-x} ${12-i}l-5 12`
      :`M47.5 ${y}l10 4 M102.5 ${y}l-10 4`,color,2.3);
  });
  trim.pants.forEach((color,i)=>{
    if (!color) return;
    const x=113+(i-(trim.pants.length-1)/2)*(trim.pants.length>3 ? 0.87:1.4);
    const length=trim.cropped?20:28;
    path('.piping',`M${x} 11l-4 13 2 ${length} M${246-x} 11l4 13 -2 ${length}`,color,trim.pants.length===1?2.7:trim.pants.length>3 ? 0.92:1.45);
  });
  if (trim.edge) {
    const number=svg.querySelector('.number');
    number.setAttribute('stroke','#'+trim.edge);
    number.setAttribute('paint-order','stroke');
    number.setAttribute('stroke-width','1.2');
  }
  if (trim.word) {
    const label=document.createElementNS(svg.namespaceURI,'text');
    for (const [key,value] of Object.entries({x:75,y:24,fill:'#'+trim.ink,stroke:'none',
      'font-size':4,'font-weight':900,'text-anchor':'middle',textLength:Math.min(27,trim.word.length*3),
      lengthAdjust:'spacingAndGlyphs'})) label.setAttribute(key,value);
    label.textContent=trim.word;
    svg.append(label);
  }
}

function equipmentGuide() {
  const panel=document.getElementById('equipment-guide');
  const preview=document.getElementById('equipment-looks');
  const settings=document.getElementById('equipment-settings');
  const note=document.getElementById('equipment-note');
  const size=document.getElementById('equipment-size');
  size.onclick=()=>{
    const large=preview.classList.toggle('expanded');
    size.setAttribute('aria-expanded',String(large));
    size.textContent=large?'Compact':'Enlarge';
    if (large) panel.scrollIntoView({block:'nearest'});
  };
  const selectors={
    Kentucky:['wildcats'],Louisville:['cardinals'],LSU:['lsu'],UCF:['knights'],
    TCU:['frogs'],'Georgia Tech':['jackets'],'Ole Miss':['rebel-shirt','rebel-shell','rebel-pants']
  };
  const sheet=document.getElementById('guide-marks')?.content;
  let current;
  const mirrors=new Map();
  function draw() {
    if (panel.hidden) return;
    const choice={};
    for (const [control,mirror] of mirrors) {
      mirror.selectedIndex=control===psuAlternate?Number(control.checked):control.selectedIndex;
      mirror.disabled=control.disabled;
      choice[control.id.slice(4)]=mirror.selectedIndex;
    }
    const {looks,stripe,cuff,hint}=equipmentLooks(current,choice,psuAlternate.checked);
    preview.replaceChildren();
    for (const [title,helmet,shirt,pants] of looks) {
      const item=document.getElementById('equipment-diagram').content.cloneNode(true);
      const svg=item.querySelector('svg');
      const shell=item.querySelector('.shell-mark');
      if (sheet && Number.isInteger(current.slot) && !['Penn State','Boston College','Alabama','Michigan','Ohio State','Notre Dame','Florida State'].includes(current.name)) {
        const mark=document.createElementNS('http://www.w3.org/2000/svg','image');
        mark.setAttribute('href','school-guide.png');
        mark.setAttribute('width','320');
        mark.setAttribute('height','260');
        mark.setAttribute('x',8-current.slot%16*20);
        mark.setAttribute('y',17-Math.floor(current.slot/16)*20);
        shell.style.clipPath='inset(17px 114px 25px 8px) view-box';
        shell.append(mark);
      }
      const trim=equipmentTrim(current,choice,title,shirt,stripe);
      drawEquipmentTrim(svg,trim);
      for (const [key,value] of Object.entries({helmet,shirt,pants,
        cuff:(title==='Home' && cuff)||shirt,ink:trim.ink}))
        svg.style.setProperty('--'+key,'#'+value);
      item.querySelector('b').textContent=title;
      item.querySelector('figure').title=title+' · Helmet #'+helmet+' · Jersey #'+shirt+' · Pants #'+pants;
      preview.append(item);
    }
    size.hidden=preview.hidden=!modernJerseys.checked;
    note.textContent=!modernJerseys.checked?'Enable 2026 uniforms and helmets in Player settings.':
      (hint?hint+' ':'')+'Choose the jersey in Play Now.';
  }
  for (const control of [modernJerseys,psuAlternate,...kitSelectors.map(k=>k.select)])
    control.addEventListener('change',draw);
  return team=>{
    current=team;
    panel.hidden=!team.kit || !kitOptions.wildcats;
    settings.replaceChildren();
    mirrors.clear();
    if (panel.hidden) return;
    const penn=team.name==='Penn State';
    for (const id of penn?['psu-alternate']:selectors[team.name]||[]) {
      const control=penn?psuAlternate:document.getElementById('kit-'+id);
      const mirror=document.createElement('select');
      const label=document.createElement('label');
      label.textContent=penn?'Penn State pants and cuffs':kitOptions[id].labels[0];
      for (const name of penn?['Standard','Alternate']:Array.from(control.options,o=>o.text))
        mirror.add(new Option(name,name));
      mirror.onchange=()=>{
        if (penn) control.checked=!!mirror.selectedIndex;
        else control.selectedIndex=mirror.selectedIndex;
        control.dispatchEvent(new Event('change',{bubbles:true}));
      };
      mirrors.set(control,mirror);
      label.append(mirror);
      settings.append(label);
    }
    draw();
  };
}
