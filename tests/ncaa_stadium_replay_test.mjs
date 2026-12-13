// Optional integration test. Run the season-offense probe with
// PLAYABILITY_ANNOUNCER=captions or voice and pass its output directory
// in NCAA_STADIUM_REPLAY. Caption timestamps can vary with host pacing.
import assert from 'node:assert/strict';
import {existsSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import test from 'node:test';
import {gunzipSync} from 'node:zlib';

function readReport(directory) {
  const path=join(directory,'browser-report.json');
  return JSON.parse(existsSync(path)?readFileSync(path):gunzipSync(readFileSync(path+'.gz')));
}

const directory=process.env.NCAA_STADIUM_REPLAY;
test('Play Now announces the two starters, three confirmed runs and second quarter',
    {skip:!directory},()=>{
  const capture=readReport(directory)['season-offense'];
  assert.equal(capture.frame,16200);
  assert.deepEqual(capture.framebuffer,[1280,720]);
  assert.equal(capture.packagedUi.groups,7);
  const {rosterEnabled,openingPlayers,announcer,calls}=capture.seasonAudio;
  assert.equal(rosterEnabled,true);
  assert.equal(openingPlayers,8156);
  assert.ok(['voice','captions'].includes(announcer));
  assert.deepEqual(calls.map(([,label,text])=>[label,text.replace(/ +/g,' ')]),[
    ['Quarterbacks','Tulane · #11 Trace Johnson / LSU · #10 Sam Leavitt'],
    ['Rushing · 2nd & 4','Dilin Jones runs for 6 yards. Makai Williams on the tackle.'],
    ['Rushing · 3rd & 3','Dilin Jones runs for 1 yard. Makai Williams on the tackle.'],
    ['Rushing · 4th & 3','Dilin Jones runs for no gain. Dickson Agu on the tackle.'],
    ['Second quarter','Tulane 0, LSU 0'],
  ]);
  for (const [i,[first,last]] of [[4300,4900],[8400,9000],[9250,9800],[10200,10800],[12000,12500]].entries()) {
    const field=calls[i][0];
    assert.ok(field>=first && field<=last,'Call '+(i+1)+' occurred on field '+field);
  }
  if (announcer==='voice') {
    const file=join(directory,'voice.json');
    const speech=capture.seasonAudio.speech ?? (existsSync(file) && JSON.parse(readFileSync(file)));
    assert.ok(speech && speech.length===2*calls.length,'Use captions mode on machines without local speech');
    for (const [index,[field]] of calls.entries()) {
      const [start,end]=speech.slice(2*index,2*index+2);
      assert.equal(start[0],'start');
      assert.equal(end[0],'end');
      assert.ok(start[1]>=field && end[1]>start[1]);
      assert.ok(start[2] && start[3] && !start[4] && !end[4]);
      assert.equal(start[3],end[3]);
      const down=['','Second and 4.','Third and 3.','Fourth and 3.'][index];
      if (down) assert.equal(start[3],calls[index][2]+' '+down);
    }
  }
});

const saved=process.env.NCAA_STADIUM_SAVED;
test('an unnamed save retains its own numbers despite an updated opening roster',
    {skip:!saved},()=>{
  const capture=readReport(saved)['season-minute'];
  const {openingPlayers,calls,announcer,speech}=capture.seasonAudio;
  assert.equal(openingPlayers,8156);
  assert.equal(capture.frame,13440);
  assert.deepEqual(calls.map(([,label,text])=>[label,text.replace(/ +/g,' ')]),[
    ['Quarterbacks','Oregon · #7 / LSU · #9'],
    ['Passing','Number 9 completes to Number 10 for 10 yards.'],
  ]);
  if (announcer==='voice') {
    assert.deepEqual(speech.map(e=>e[0]),['start','end','start','end']);
    assert.equal(speech[2][3],calls[1][2]);
  }
});
