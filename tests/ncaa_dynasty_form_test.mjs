import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';

const source=readFileSync(new URL('../web/dynasty.js',import.meta.url),'utf8');
const form=Function(source+';return seasonForm')();
function game(week,home,scored,conceded){
  const score=(scored>conceded?'W ':'L ')+scored+'–'+conceded;
  return {week,home,scored,conceded,score};
}

test('no final means no points, streak or chart, even with an in-progress score',()=>{
  const team={games:[{...game(1,true,14,0),score:''}]};
  assert.deepEqual(form(team),{overall:'0–0',home:'0–0',away:'0–0',close:'0–0',
    points:'—',allowed:'—',margin:'—',recent:[],streak:'',finals:[]});
});

test('splits handle shutouts, eight-point margins, byes and the home side of neutral fixtures',()=>{
  const games=[game(4,false,7,16),game(1,true,8,0),game(7,false,0,8),
    {...game(3,true,21,7),neutral:true},{...game(8,true,99,0),score:''}];
  const saved=JSON.stringify(games);
  const stats=form({games});
  assert.deepEqual(stats.finals.map(g=>g.week),[1,3,4,7]);
  assert.deepEqual([stats.home,stats.away,stats.close,stats.overall],['2–0','0–2','1–1','2–2']);
  assert.deepEqual([stats.points,stats.allowed,stats.margin],['9.0','7.8','+5']);
  assert.equal(stats.streak,'L2');
  assert.deepEqual(stats.recent,['W','W','L','L']);
  assert.equal(JSON.stringify(games),saved);
});

test('recent form is capped at five, but streak and margins cover the season',()=>{
  const games=Array.from({length:12},(_,i)=>game(i+1,i%2===0,17,16));
  const stats=form({games});
  assert.equal(stats.recent.length,5);
  assert.equal(stats.streak,'W12');
  assert.equal(stats.margin,'+12');
  games[0]=game(1,true,0,11);
  assert.equal(form({games}).margin,'0');
  games[1]=game(2,false,0,21);
  assert.equal(form({games}).margin,'-22');
  assert.equal(form({games}).streak,'W10');
});
