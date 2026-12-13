// Private checkpoints only. Supply a US main-menu or team-select .state.gz,
// followed by any incompatible (e.g. loaded Dynasty) checkpoints.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {execFileSync} from 'node:child_process';
const plan=JSON.parse(execFileSync('python3',['-c',
  'import json; from ncaa_dynasty import dynasty_plan; print(json.dumps(dynasty_plan()))'],
  {cwd:new URL('../scripts/',import.meta.url)}));
const {applyOpeningRoster:apply,dynastyTables,playerFields,dynastyLetters,openingPlayers,prepareOpeningRoster}=
  Function(readFileSync(new URL('../web/dynasty.js',import.meta.url),'utf8')+
  ';return {applyOpeningRoster,dynastyTables,playerFields,dynastyLetters,openingPlayers,prepareOpeningRoster}')();
function slice(path) {
  const data=gunzipSync(readFileSync(path));
  return new Uint8Array(data.subarray(0x5b4+0x1f8a940,0x5b4+0x2000000));
}
function reject(input) {
  const before=input.slice();
  assert.equal(apply(input,plan),0);
  assert.deepEqual(input,before);
}
const original=slice(process.argv[2]);
for (const path of process.argv.slice(3)) reject(slice(path));
for (const offset of [5,37,0x1ff5970-0x1f8a940,0x1ff53ec-0x1f8a940,0x1fffeac-8-0x1f8a940]) {
  const edited=original.slice();
  edited[offset]^=1;
  reject(edited);
}
const target=original.slice();
assert.equal(apply(target,plan),8156);
reject(target);
// A correct set of names alone does not prove the starter got the
// right number. Compare all bytes against the general depth-chart editor.
const reference=original.slice();
assert.equal(openingPlayers(dynastyTables(reference,true),plan),8156);
assert.deepEqual(target,reference,'Packed roster must preserve every depth assignment and unrelated bit');
const prepared=prepareOpeningRoster(plan);
const cold=original.slice();
assert.equal(apply(cold,plan,prepared),8156);
assert.deepEqual(cold,reference);
assert.equal(apply(cold,plan,prepared),0);
const invalid=original.slice();
const bad=prepared.positions.slice();
bad[bad.length-1]=0xffff;
assert.equal(apply(invalid,plan,{...prepared,positions:bad}),0);
assert.deepEqual(invalid,original,'An incomplete depth match must leave live memory untouched');
const {PLAY}=dynastyTables(target,true);
const old=dynastyTables(original,true).PLAY;
const expected=new Set(Object.entries(plan.players).flatMap(([team,rows])=>
  rows.map(row=>[team,...row].join('|'))));
// Each unmatched reserve must stay in its original slot and retain its
// number. A count alone hides a name shifted onto the wrong position.
const unmatched=[];
for (let i=0;i<PLAY.count;i++) {
  const name=fields=>fields.map(f=>dynastyLetters[PLAY(i,f)]).join('').split('\0')[0];
  const first=name(playerFields.slice(0,10)),last=name(playerFields.slice(10));
  if (!first && !last) {
    assert.equal(PLAY(i,'PJEN'),old(i,'PJEN'));
    unmatched.push([Math.floor(PLAY(i,'PGID')/70),PLAY(i,'PPOS'),PLAY(i,'PJEN')]);
  }
  else assert(expected.delete([Math.floor(PLAY(i,'PGID')/70),PLAY(i,'PPOS'),PLAY(i,'PJEN'),first,last].join('|')));
  for (const key of [...playerFields,'PJEN']) PLAY(i,key,old(i,key));
}
assert.equal(expected.size,0);
const slots=Object.entries(plan.reserves).flatMap(([team,rows])=>rows.map(row=>[+team,...row]));
assert.deepEqual(unmatched.sort((a,b)=>a[0]-b[0]),slots);
assert.deepEqual(slots,[
  [29,15,32],  // Fresno State ROLB
  [44,1,4],    // Louisville HB
  [59,0,11],   // Nevada QB
  [230,14,34], // FIU MLB
]);
assert.deepEqual(target,original,'Only name and jersey fields may change');
console.log('Passed stock roster, protected fields, repeat and custom roster checks.');
