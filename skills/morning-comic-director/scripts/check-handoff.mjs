// Read-only consistency check for manually annotated two-person swaps. No image inference.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const object = v => !!v && typeof v === 'object' && !Array.isArray(v);
const name = v => typeof v === 'string' && v.trim() === v && v.length > 0;
const count = v => Number.isSafeInteger(v) && v > 0;
const hand = v => v === 'L' || v === 'R';
const rating = v => ['ok','bad','unknown'].includes(v);
function requireInput(valid, field) {
  if (!valid) throw new Error('請核對輸入欄位 ' + field);
}

function review(d) {
  requireInput(object(d) && count(d.panels) && object(d.plan), 'panels / plan');
  requireInput(d.fixedCount === undefined || count(d.fixedCount), 'fixedCount');
  requireInput(typeof d.reveal === 'boolean' &&
    (d.requireShown === undefined || typeof d.requireShown === 'boolean'), 'reveal / requireShown');
  requireInput(['shown','implied','unclear'].includes(d.transfer), 'transfer');
  requireInput(['merged','distinct','repeat','unknown'].includes(d.ending), 'ending');
  const ids = Object.keys(d.plan);
  requireInput(ids.length === 2 && ids.every(id => name(id) && object(d.plan[id])
    && hand(d.plan[id].hand) && name(d.plan[id].item)), 'plan');
  requireInput(d.plan[ids[0]].item !== d.plan[ids[1]].item, 'plan.item');
  requireInput(Array.isArray(d.frames) && d.frames.length >= 2, 'frames');
  const issues = [];
  const flag = (code,panel,actor) => issues.push({code,panel,actor});
  if (d.fixedCount && d.fixedCount !== d.panels) flag('count');
  if (d.transfer === 'unclear' || (d.requireShown && d.transfer !== 'shown')) flag('transfer');
  if (d.ending === 'repeat') flag('repeat',d.panels);
  if (d.ending === 'unknown') flag('reviewEnding',d.panels);

  let prior;
  for (const frame of d.frames) {
    requireInput(object(frame) && count(frame.panel) &&
      frame.panel > (prior?.panel ?? 0) && frame.panel <= d.panels, 'frames.panel');
    const {panel,actors,scale} = frame;
    requireInput(object(actors) && Object.keys(actors).length === 2 &&
      ids.every(id => Object.hasOwn(actors,id)), 'actors');
    requireInput(rating(scale), 'scale');
    if (scale !== 'ok') flag('scale',panel);
    for (const [i,id] of ids.entries()) {
      const a = actors[id];
      requireInput(object(a) && (a.item === null || name(a.item)) && name(a.pose)
        && (hand(a.hand) || a.hand === null) && rating(a.grip), id);
      if (!a.item) flag('empty',panel,id);
      else if (a.item !== d.plan[ids[prior ? 1-i : i]].item) flag('owner',panel,id);
      const last = prior ? prior.actors[id] : d.plan[id];
      if (!a.hand || (a.hand !== last.hand && !(prior && name(a.handCue)))) flag('hand',panel,id);
      if (prior && a.pose !== last.pose && !name(a.poseCue)) flag('pose',panel,id);
      if (a.grip !== 'ok') flag('grip',panel,id);
      if (d.reveal && a.open !== Boolean(prior)) flag('reveal',panel,id);
    }
    const first = actors[ids[0]].item;
    if (first && first === actors[ids[1]].item) flag('duplicate',panel);
    prior = frame;
  }
  return {ok:!issues.length, issues};
}

function test() {
  const doc = readFileSync(new URL('../references/storyboard-patterns.md',import.meta.url),'utf8');
  const sample = JSON.parse(doc.split('<!-- handoff-example -->')[1].split('```json')[1].split('```')[0]);
  const tests = [];
  function trial(label,edit,expected=[]) {
    const d = structuredClone(sample);
    const [start,end] = d.frames;
    const [a,b] = Object.keys(d.plan);
    edit(d,start.actors[a],start.actors[b],end.actors[a],end.actors[b]);
    if (expected === null) assert.throws(()=>review(d),/請核對輸入欄位/,label);
    else assert.deepEqual(review(d).issues.map(x=>x.code).sort(),expected.slice().sort(),label);
    tests.push(label);
  }
  trial('定稿，略過兩個臉部特寫',()=>{});
  trial('指定五格，另畫交接',d=>{d.panels=d.fixedCount=d.frames[1].panel=5;d.transfer='shown';d.requireShown=true});
  trial('交換後換手有動作依據',(d,a,b,c,e)=>{e.hand='R';e.handCue='先托底再收回左手'});
  trial('兩人有落座過程',(d,a,b,c,e)=>{for (const v of [c,e]) {v.pose='坐';v.poseCue='已走到長椅坐下'}});
  trial('不拆封的交換',(d,a,b,c,e)=>{d.reveal=false;c.open=e.open=false});
  trial('開場兩人都空手',(d,a,b)=>{a.item=b.item=null},['empty','empty']);
  trial('右方角色左手從一開始就畫錯',(d,a,b,c,e)=>{b.hand=e.hand='R'},['hand']);
  trial('反轉握法',(d,a,b,c,e)=>{e.grip='bad'},['grip']);
  trial('握點看不清',(d,a,b,c)=>{c.grip='unknown'},['grip']);
  trial('手或道具過大',d=>{d.frames[1].scale='bad'},['scale']);
  trial('有提示但沒有換主人',(d,a,b,c,e)=>{c.item=a.item;e.item=b.item},['owner','owner']);
  trial('同一袋出現兩次',(d,a,b,c,e)=>{c.item=e.item},['owner','duplicate']);
  trial('交換線索不足',d=>{d.transfer='unclear'},['transfer']);
  trial('明示要畫出交接卻跳過',d=>{d.requireShown=true},['transfer']);
  trial('提早揭曉',(d,a)=>{a.open=true},['reveal']);
  trial('收尾仍未拆袋',(d,a,b,c,e)=>{e.open=false},['reveal']);
  function next(d) {
    const last = structuredClone(d.frames[1]);
    d.panels=last.panel=5;
    d.frames.push(last);
    d.ending='distinct';
    return Object.values(last.actors);
  }
  trial('保留必要的獨立反應',d=>next(d));
  trial('末格無故換手和坐下',d=>{const [,b]=next(d);b.hand='R';b.pose='坐'},['hand','pose']);
  trial('末格又拿回原物',(d,a,b)=>{const [c,e]=next(d);c.item=a.item;e.item=b.item},['owner','owner']);
  trial('末格重複',d=>{next(d);d.ending='repeat'},['repeat']);
  trial('意義未判定',d=>{d.ending='unknown'},['reviewEnding']);
  trial('未解除指定格數就併格',d=>{d.fixedCount=5},['count']);
  trial('不能用同一標記追蹤兩件物品',d=>{const [a,b]=Object.values(d.plan);a.item=b.item},null);
  trial('不默認缺少的角色',d=>{delete d.frames[0].actors[Object.keys(d.plan)[0]]},null);
  trial('亂序記錄',d=>{d.frames.reverse()},null);
  trial('無效手別',(d,a)=>{a.hand='畫面左'},null);
  return {ok:true,passed:tests.length,tests};
}

try {
  const args=process.argv.slice(2);
  requireInput(args.length===1,'node scripts/check-handoff.mjs --test | notes.json');
  const result=args[0]==='--test'?test():review(JSON.parse(readFileSync(args[0],'utf8')));
  console.log(JSON.stringify(result));
  process.exitCode=result.ok?0:1;
} catch (error) {
  console.error(error.message);
  process.exitCode=2;
}
