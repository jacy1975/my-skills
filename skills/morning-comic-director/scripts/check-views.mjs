// Read-only geometry check for annotated, level, rectilinear shots. No image inference.
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

function requireInput(value, where) {
  if (!value) throw new Error('請核對輸入欄位 ' + where);
}
const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const vector = (v,n) => Array.isArray(v) && v.length === n && v.every(Number.isFinite);
const name = v => typeof v === 'string' && v.trim().length > 0;
const list = v => Array.isArray(v) && v.every(name) && new Set(v).size === v.length;
function reason(point, shot, blocked) {
  const [dx,dy] = shot.toward, m = Math.hypot(dx,dy);
  const [x,y,z] = point.at.map((v,k) => v - shot.eye[k]);
  const depth = (x*dx+y*dy)/m, right = (x*dy-y*dx)/m;
  if (depth <= 1e-9) return '鏡後或與鏡頭同平面';
  if (point.normal && point.normal.reduce((s,v,i)=>s+v*[x,y,z][i],0)>=0) return '背向或側對鏡頭';
  const [hw,hh] = shot.fov.map(a=>depth*Math.tan(a*Math.PI/360));
  if (Math.abs(right)>hw+1e-9 || Math.abs(z)>hh+1e-9) return '取景範圍外';
  if (blocked) return '被遮擋';
  return right/depth;
}

function review(scene) {
  requireInput(object(scene) && object(scene.fixed) && Array.isArray(scene.shots) && scene.shots.length, 'fixed / shots');
  const fixed = Object.entries(scene.fixed);
  for (const [k,p] of fixed) {
    requireInput(name(k) && object(p) && vector(p.at,3), 'fixed.at');
    if (p.normal !== undefined) requireInput(vector(p.normal,3) && Math.hypot(...p.normal)>0, 'normal');
  }
  requireInput(list(scene.shots.map(s=>s?.id)), 'id');
  const issues = [];
  for (const s of scene.shots) {
    const {id,eye,toward,fov,people={},seen,order=[],blocked=[]}=s;
    requireInput(vector(eye,3) && vector(toward,2) && Math.hypot(...toward)>0, id+' eye / toward');
    requireInput(vector(fov,2) && fov.every(v=>v>0 && v<180), id+' fov');
    requireInput(object(people) && Object.entries(people).every(([k,v])=>name(k) && vector(v,3)
      && !Object.hasOwn(scene.fixed,k)), id+' people');
    const points = new Map([...fixed,...Object.entries(people).map(([k,at])=>[k,{at}])]);
    requireInput(points.size && list(seen) && list(blocked) && list(order)
      && [...seen,...blocked].every(k=>points.has(k)) && order.every(k=>Object.hasOwn(people,k) && seen.includes(k)), id+' seen / blocked / order');
    const uv = new Map();
    for (const [k,pt] of points) {
      const pos=reason(pt,s,blocked.includes(k));
      const exists=seen.includes(k);
      if (typeof pos==='string') {
        if (exists) issues.push({id,code:'unexpected',item:k,why:pos});
      } else {
        uv.set(k,pos);
        if (!exists) issues.push({id,code:'missing',item:k,why:'應入鏡，請複核遮擋與裁切'});
      }
    }
    for (let i=1;i<order.length;i++) {
      const a=order[i-1], b=order[i];
      if (uv.has(a) && uv.has(b) && uv.get(a)>uv.get(b)+1e-9)
        issues.push({id,code:'order',item:[a,b],why:'左右次序與指定機位不符'});
    }
  }
  return {ok:issues.length===0,shots:scene.shots.length,issues};
}

function test() {
  const fixture = readFileSync(new URL('../references/shot-continuity.md',import.meta.url),'utf8');
  const example=JSON.parse(fixture.match(/`{3}json\s*([\s\S]*?)\s*`{3}/)[1]);
  const tests=[];
  function trial(label,change,codes=[],invalid=false) {
    const d=structuredClone(example);
    change(d,d.shots[0],d.shots[1]);
    if (invalid) assert.throws(()=>review(d),/請核對輸入欄位/,label);
    else assert.deepEqual(review(d).issues.map(x=>x.code),codes,label);
    tests.push(label);
  }
  trial('門開與反打正例',()=>{});
  trial('誤補鏡後面板',(_,a,b)=>b.seen.push('門側盤'),['unexpected']);
  trial('向外漏畫面板',(_,a)=>a.seen.shift(),['missing']);
  trial('反打站位顛倒',(_,a,b)=>b.order.reverse(),['order']);
  trial('把後牆畫到大廳',(_,a)=>a.seen.push('後壁'),['unexpected']);
  trial('門外向內仍看不到面板正面',(_,a,b)=>{b.eye[1]=1;b.seen.push('門側盤')},['unexpected']);
  trial('局部遮擋',(_,a)=>{a.blocked=[a.seen.shift()]});
  trial('遮擋仍出現',(_,a)=>{a.blocked=['門側盤']},['unexpected']);
  trial('裁切後面板在畫外',(_,a)=>{a.fov[1]=12;a.seen.shift()});
  trial('裁切後誤補面板',(_,a)=>{a.fov[1]=12},['unexpected']);
  trial('側牆副面板可見',(d,a,b)=>{
    d.fixed['副盤']={at:[0.65,-1.5,1.38],normal:[-1,0,0]};
    b.seen.push('副盤');
  });
  trial('腰高扶手低於取景',(d)=>{d.fixed['扶手']={at:[0,-1.1,0.85]}});
  trial('斜拍櫃檯螢幕',(d)=>{
    d.fixed={'螢幕正面':{at:[1,1,1.4],normal:[-1,-1,0]}};
    d.shots=[{id:'斜拍',eye:[0,0,1.4],toward:[1,1],fov:[58,40],seen:['螢幕正面']}];
  });
  trial('未知設備不能靜默略過',(_,a)=>a.seen.push('未建立'),[],true);
  trial('無效視角',(_,a)=>{a.fov[1]=0},[],true);
  trial('無方向',(_,a)=>{a.toward=[0,0]},[],true);
  trial('缺少觀察值',(_,a)=>{delete a.seen},[],true);
  trial('畫外人物不能標記畫面順序',(_,a)=>{a.seen.splice(1,1)},[],true);
  function closeup(d) {
    d.fixed=Object.fromEntries(['開門','關門','1','2','3','4','5','6','對講','警鈴']
      .map((key,i)=>[key,{at:[0.50+0.1*(i%2),0,1.09+0.1*Math.floor(i/2)],normal:[0,-1,0]}]));
    d.shots=[{id:'特寫',eye:[0.55,-0.45,1.14],toward:[0,1],fov:[62,30],seen:['開門','關門','1','2']}];
  }
  trial('特寫只拍門控及最下排樓層鍵',closeup);
  trial('只剩開門鍵',d=>{closeup(d);d.shots[0].seen=['開門']},['missing','missing','missing']);
  trial('特寫誤畫上排警鈴',d=>{closeup(d);d.shots[0].seen.push('警鈴')},['unexpected']);
  return {ok:true,passed:tests.length,tests};
}

try {
  const args=process.argv.slice(2);
  requireInput(args.length===1,'node scripts/check-views.mjs --test | scene.json');
  const result=args[0]==='--test'?test():review(JSON.parse(readFileSync(args[0],'utf8')));
  console.log(JSON.stringify(result));
  process.exitCode=result.ok?0:1;
} catch (error) {
  console.error(error.message);
  process.exitCode=2;
}
