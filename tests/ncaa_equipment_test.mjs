import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import test from 'node:test';

const {equipmentLooks:looks,equipmentTrim}=Function(readFileSync(new URL('../web/equipment.js',import.meta.url),'utf8')+
  '\nreturn {equipmentLooks,equipmentTrim}')();
const [schools,coaches]=JSON.parse(execFileSync('python3',['-c',`
import json
from ncaa_conferences import season_guide
from ncaa_dynasty import dynasty_plan
print(json.dumps([season_guide(),dynasty_plan()['coaches']]))
`],{cwd:new URL('../scripts/',import.meta.url)}));
const select=(name,opts={},psu=false)=>looks(schools.find(t=>t.name===name),
  {jackets:0,'rebel-shell':0,'rebel-shirt':0,...opts},psu);

test('staff colors cover every roster and equipment covers the 67 Power Four schools and three featured teams',()=>{
  const staff=schools.filter(t=>coaches[t.id]);
  assert.equal(staff.length,120);
  for(const t of staff) {
    assert.equal(t.colors.length,2);
    for(const color of t.colors)assert.match(color,/^[0-9a-f]{6}$/);
  }
  const power=schools.filter(t=>['Big 12','Big Ten','SEC','ACC'].includes(t.league));
  assert.equal(power.length,67);
  const expected=new Set([...power.map(t=>t.name),'USF','Notre Dame','James Madison']);
  assert.deepEqual(new Set(schools.filter(t=>t.kit).map(t=>t.name)),expected);
  for(const school of expected){
    const {looks}=select(school);
    assert.deepEqual(looks.slice(0,2).map(row=>row[0]),['Home','Away']);
    for(const row of looks)for(const color of row.slice(1))assert.match(color,/^[0-9a-f]{6}$/);
  }
});
test('guide diagram follows both jersey slots and shared gear',()=>{
  const white='f8f9fb';
  assert.deepEqual(select('LSU',{lsu:1}).looks[1],['Away',white,'461d7c',white]);
  assert.deepEqual(select('LSU').looks[0],['Home','fdd023',white,'fdd023']);
  assert.deepEqual(select('Kentucky',{wildcats:1}).looks[1],['Away','1756b4',white,'1756b4']);
  assert.deepEqual(select('UCF',{knights:1}).looks[1],['Away','d7b36b',white,white]);
  assert.deepEqual(select('USF').looks[1],['Away','cfc493',white,'006747']);
  assert.deepEqual(select('Miami').looks[0],['Home',white,'ed4923',white]);
  assert.equal(select('Penn State',{},true).stripe,'041e42');
  assert.equal(select('Penn State',{},true).cuff,white);
  assert.deepEqual(select('Louisville',{cardinals:1}).looks[2],['Alternate H1','101013','101013','101013']);
  assert.deepEqual(select('Georgia Tech',{jackets:2}).looks[0].slice(2),[white,white]);
  assert.deepEqual(select('TCU',{frogs:1}).looks[0].slice(2),['101013','502989']);
  assert.deepEqual(select('Ole Miss',{'rebel-shirt':3,'rebel-shell':1,'rebel-pants':1}).looks[0],
    ['Home','1686bd','1686bd',white]);
});

test('uniform trim follows the material palette and changes with the jersey slot',()=>{
  const choice={jackets:0,'rebel-shell':0,'rebel-shirt':0};
  const detail=(name,index=0,options={})=>{
    const t=schools.find(s=>s.name===name);
    const {looks,stripe}=select(name,options);
    const [title,,shirt]=looks[index];
    return equipmentTrim(t,{...choice,...options},title,shirt,stripe);
  };
  assert.equal(schools.filter(t=>t.trim).length,43);
  for(const t of schools.filter(t=>t.kit)){
    for(const [i] of select(t.name).looks.entries()){
      const d=detail(t.name,i);
      for(const c of [d.ink,...d.bands,...d.crown,...d.pants.filter(Boolean)]) assert.match(c,/^[0-9a-f]{6}$/,t.name);
    }
  }
  assert.deepEqual(detail('Auburn').bands,['ffffff','e87722','ffffff']);
  assert.deepEqual(detail('Auburn',1).bands,['0c2340','e87722','0c2340']);
  assert.deepEqual(detail('Auburn',1).pants,detail('Auburn').crown);
  assert.equal(detail('UCLA').shoulder,true);
  assert.equal(schools.filter(t=>t.legBands).length,9);
  assert.deepEqual(detail('USC').pants,['990000',null,'990000']);
  assert.deepEqual(detail('Nebraska',1).pants,['f8f9fb',null,'f8f9fb']);
  assert.equal(detail('Ohio State').pants.length,5);
  assert.equal(detail('Washington',1).pants.length,0);
  assert.deepEqual(detail('LSU').bands,['461d7c','fdd023','461d7c']);
  assert.deepEqual(detail('Kentucky',1,{wildcats:1}).crown,['f8f9fb']);
  assert.equal(detail('Georgia Tech',0,{jackets:2}).ink,'c3a351');
  assert.deepEqual(detail('Ole Miss',1,{'rebel-shell':4}).crown,['cf142b','1686bd','cf142b']);
});

test('Automatic matches each jersey without changing the home gear',()=>{
  for(const [team,key,slot] of [['LSU','lsu',1],['UCF','knights',1],
    ['Kentucky','wildcats',1],['Louisville','cardinals',2]]) {
    const auto=select(team,{[key]:2}).looks;
    for(const [i,row] of auto.entries())
      assert.deepEqual(row,select(team,{[key]:Number(i===slot)}).looks[i],team);
  }
});
