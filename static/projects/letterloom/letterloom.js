(async()=>{
"use strict";
const letters = {
 A:[9,1], B:[3,4], C:[4,3], D:[4,2], E:[12,1], F:[3,4], G:[3,3], H:[4,3], I:[8,1], J:[1,9], K:[2,5], L:[5,2], M:[3,3], N:[7,2], O:[8,1], P:[3,4], Q:[1,12], R:[7,1], S:[6,1], T:[7,1], U:[4,2], V:[2,5], W:[3,4], X:[1,9], Y:[3,4], Z:[1,10]
};
const bag=Object.entries(letters).flatMap(([letter,[quantity]])=>Array(quantity).fill(letter));
const score=(word,multipliers=[])=>[...word].reduce((sum,letter,i)=>sum+letters[letter][1]*(multipliers[i]??1),0);
const makeTile=(letter,id)=>({id,letter,points:letters[letter][1]});
const vowels=new Set('AEIOU');
function draw(random=Math.random){
 // Reject whole racks, rather than forcing specific tiles or positions.
 // This preserves the bag's weighted distribution conditional on 3–5 vowels (5–7 consonants).
 for(let attempt=0;attempt<500;attempt++){
  const pool=[...bag];
  const tiles=Array.from({length:10},(_,id)=>{
   const [letter]=pool.splice(Math.floor(random()*pool.length),1); return {id,letter,points:letters[letter][1]};
  });
  const vowelCount=tiles.filter(tile=>vowels.has(tile.letter)).length;
  if(vowelCount>=3&&vowelCount<=5)return tiles;
 }
 throw new Error('Unable to draw a rack containing three to five vowels');
}
const rank=(a,b)=>b.points-a.points||b.word.length-a.word.length||a.word.localeCompare(b.word);
function compile(text){
 return [...new Set(text.split(/\s+/).filter(w=>/^[A-Z]{2,10}$/.test(w)))].map(word=>{
 const counts=new Uint8Array(26); for(const l of word)counts[l.charCodeAt(0)-65]++;
 return {word,points:score(word),counts:[...counts].flatMap((n,i)=>n?[[i,n]]:[])};
 }).sort(rank);
}
function matcher(tiles){
 const counts=new Uint8Array(26);for(const tile of tiles)counts[tile.letter.charCodeAt(0)-65]++;
 return entry=>entry.counts.every(([i,n])=>counts[i]>=n);
}
function bestWord(tiles,entries,multipliers){return multipliers?playableWords(tiles,entries,multipliers)[0]??null:entries.find(matcher(tiles))||null}
function playableWords(tiles,entries,multipliers){
 const results=entries.filter(matcher(tiles));
 return multipliers?results.map(entry=>({...entry,points:score(entry.word,multipliers)})).sort(rank):results;
}
// Count each distinct playable dictionary word once, not physical tile permutations.
function distributionFor(playable,points){
 const histogram=new Map();let total=0,higher=0,equal=0;
 for(const entry of playable){
  histogram.set(entry.points,(histogram.get(entry.points)||0)+1);total++;
  if(entry.points>points)higher++;else if(entry.points===points)equal++;
 }
 const lower=total-higher-equal;
 const groups=[...histogram].sort(([a],[b])=>b-a).map(([points,count])=>({points,count}));
 return {groups,total,higher,equal,lower,atOrBelow:lower+equal,percentile:total?(lower+equal)*100/total:0};
}
// Compare the discovered words against each attainable score, including ties.
function huntDistribution(playable,foundWords){
 const histogram=new Map(),found=new Set(foundWords.map(entry=>entry.word));
 for(const entry of playable){
  if(!histogram.has(entry.points))histogram.set(entry.points,{points:entry.points,found:0,unfound:0,total:0});
  const group=histogram.get(entry.points);group.total++;group[found.has(entry.word)?'found':'unfound']++;
 }
 return [...histogram.values()].sort((a,b)=>a.points-b.points);
}
function scoreDistribution(tiles,entries,points,multipliers){return distributionFor(playableWords(tiles,entries,multipliers),points)}
// All accepted entries are unique; compiled order is score descending, length descending, then word.
function createHunt(playable){
 const valid=new Map(playable.map(entry=>[entry.word,entry])),found=new Set();
 return {
  total:valid.size,
  has:word=>valid.has(word),
  isFound:word=>found.has(word),
  get count(){return found.size},
  add(word){
   if(!valid.has(word))return {status:'invalid'};
   if(found.has(word))return {status:'duplicate'};
   found.add(word);return {status:'added',entry:valid.get(word)};
  },
  foundWords:()=>playable.filter(entry=>found.has(entry.word)),
  get complete(){return found.size===valid.size&&valid.size>0}
 };
}
// Choose bonuses independently of the letters. Two slots maximum within the
// opening eight, with a separate rare bonus at slot nine or ten.
function drawMultipliers(random=Math.random){
 const multipliers=Array(10).fill(1),positions=[],early=[0,1,2,3,4,5,6,7];
 const roll=random(),count=roll<.10?0:roll<.80?1:2;
 for(let i=0;i<count;i++)positions.push(early.splice(Math.floor(random()*early.length),1)[0]);
 if(random()<.05)positions.push(random()<.5?8:9);
 const triples=[];
 for(const position of positions){
  multipliers[position]=random()<.25?3:2;
  if(multipliers[position]===3)triples.push(position);
 }
 // Resolve multiple triple rolls uniformly so no position is favoured.
 if(triples.length>1){
  const keep=triples[Math.floor(random()*triples.length)];
  for(const position of triples)if(position!==keep)multipliers[position]=2;
 }
 return multipliers;
}
const seedCache=new WeakMap();
function seedsFor(entries){
 if(!seedCache.has(entries)){
  seedCache.set(entries,entries.filter(e=>e.word.length===8&&
   e.counts.every(([i,n])=>n<=2&&n<=letters[String.fromCharCode(65+i)][0])&&
   [...e.word].filter(letter=>vowels.has(letter)).length>=1&&
   [...e.word].filter(letter=>vowels.has(letter)).length<=5));
 }
 return seedCache.get(entries);
}
function shuffle(array,random){
 for(let i=array.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[array[i],array[j]]=[array[j],array[i]]}
 return array;
}
function drawSeededRack(entries,random=Math.random){
 const seeds=seedsFor(entries);
 if(!seeds.length)throw new Error('No eligible eight-letter seed words');
 for(let attempt=0;attempt<500;attempt++){
  const seed=seeds[Math.floor(random()*seeds.length)].word;
  const selected=[...seed],pool=[...bag];
  for(const letter of selected)pool.splice(pool.indexOf(letter),1);
  for(let i=0;i<2;i++)selected.push(pool.splice(Math.floor(random()*pool.length),1)[0]);
  const counts=new Map();
  for(const letter of selected)counts.set(letter,(counts.get(letter)||0)+1);
  const vowelCount=selected.filter(letter=>vowels.has(letter)).length;
  if(vowelCount<3||vowelCount>5||[...counts.values()].some(n=>n>2))continue;
  const extra=selected.slice(8);
  const tiles=shuffle(selected,random).map(makeTile);
  return {tiles,seed,extra};
 }
 throw new Error('Unable to generate a balanced eight-letter seed rack');
}
function newRack(entries,{rackLetters,slotMultipliers}={},random=Math.random){
 const tiles=rackLetters?Array.from(rackLetters,makeTile):drawSeededRack(entries,random).tiles;
 const multipliers=slotMultipliers??drawMultipliers(random);
 const playable=playableWords(tiles,entries,multipliers);
 return {tiles,multipliers,playable,best:playable[0]};
}

// A shared rack contains ten letters followed by ten slot multipliers (1–3).
function encodeRack(tiles,multipliers){
 const rackLetters=tiles.map(tile=>tile.letter).join('');
 return btoa(rackLetters+multipliers.join('')).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
}
function decodeRack(token){
 if(typeof token==='string'&&/^[A-Za-z0-9_-]{27}$/.test(token)){
  const decoded=atob(token.replaceAll('-','+').replaceAll('_','/'));
  if(/^[A-Z]{10}[123]{10}$/.test(decoded)){
   return {rackLetters:decoded.slice(0,10),slotMultipliers:Array.from(decoded.slice(10),Number)};
  }
 }
}
function readSharedRack(searchParams){
 const rack=decodeRack(searchParams.get('rack'));
 if(rack)return rack;
 const legacyLetters=searchParams.get('letters');
 if(legacyLetters&&/^[A-Za-z]{10}$/.test(legacyLetters))return {rackLetters:legacyLetters.toUpperCase()};
}

const $=id=>document.getElementById(id);
const game=document.querySelector('.letterloom');
const rackEl=$('rack'),slotsEl=$('slots'),result=$('result'),resultContent=$('resultContent');
const searchParams=new URLSearchParams(window.location.search);
const dailyMode=searchParams.get('mode')!=='practice'&&!searchParams.has('rack')&&!searchParams.has('letters');
const dailyURL=$('letterloom-config').dataset.dailyUrl;
const playerStorageKey='letterloom.player.v1';
const submissionTimeout=8000;
const submissionRetries=2;
const retryableStatus=new Set([408,429,502,503,504]);
let dailyDeadline=0,dailyTimer,dailySubmission,dailyLoadId,playerRegistration;
let progress;
let entries=[],tiles=[],order=[],placed=[],best=null,multipliers=Array(10).fill(1),playable=[],hunt=null,locked=false,ready=false,drag=null,suppressClickUntil=0;
const getTile=id=>tiles.find(t=>t.id===id);
const currentWord=()=>placed.map(id=>getTile(id).letter).join('');
function tileButton(tile,inWord,multiplier=1){
 const btn=document.createElement('button');btn.type='button';btn.className='tile';btn.dataset.tile=tile.id;btn.disabled=locked;btn.setAttribute('aria-label',tile.letter+', '+tile.points*multiplier+' points'+(multiplier>1?', '+(multiplier===2?'double':'triple')+' letter':'')+', '+(inWord?'return to tiles':'add to word'));
 const letter=document.createElement('span');letter.className='letter';letter.textContent=tile.letter;
 const value=document.createElement('span');value.className='value';value.textContent=tile.points*multiplier;btn.append(letter,value);return btn;
}
function render(){
 if(drag)cleanDrag();
 slotsEl.replaceChildren();rackEl.replaceChildren();
 for(let i=0;i<10;i++){
  const slot=document.createElement('div');slot.className='slot';slot.dataset.slot=i;
  const multiplier=multipliers[i]??1;
  if(multiplier>1){slot.classList.add('bonus-slot',multiplier===2?'double-letter':'triple-letter');slot.setAttribute('aria-label','Position '+(i+1)+', '+(multiplier===2?'double':'triple')+' letter score')}
  if(placed[i]!=null)slot.append(tileButton(getTile(placed[i]),true,multiplier));
  if(multiplier>1){const label=document.createElement('span');label.className='bonus-label';label.textContent=multiplier===2?'DL':'TL';slot.append(label)}
  slotsEl.append(slot)
 }
 for(const id of order){const spot=document.createElement('div');spot.className='rack-place';spot.dataset.rack=id;if(!placed.includes(id))spot.append(tileButton(getTile(id),false));rackEl.append(spot)}
 const word=currentWord(),check=ready&&word.length>=2,valid=check&&hunt.has(word);
 $('score').textContent=score(word,multipliers);
 $('shuffle').disabled=!ready||locked||order.filter(id=>!placed.includes(id)).length<2;$('clear').disabled=!ready||locked||!word;
 slotsEl.classList.toggle('word-valid',valid);
 slotsEl.classList.toggle('word-invalid',check&&!valid);
 $('wordStatus').textContent=check?(valid?'Valid word':'Invalid word'):'';
}
const sparksPerTile=11;
const sparkDurationMs=1200;
const maxSparkDelayMs=45;
function burstWord(){
 if(locked||window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
 const board=$('playBoard');
 const bounds=board.getBoundingClientRect();
 board.querySelector('.word-sparks')?.remove();
 const burst=document.createElement('div');
 burst.className='word-sparks';
 burst.setAttribute('aria-hidden','true');
 for(const tile of slotsEl.querySelectorAll('.tile')){
  const rect=tile.getBoundingClientRect();
  const x=rect.left+rect.width/2-bounds.left-board.clientLeft;
  const y=rect.top+rect.height/2-bounds.top-board.clientTop;
  const phase=Math.random()*Math.PI*2;
  for(let i=0;i<sparksPerTile;i++){
   const spark=document.createElement('span');
   const angle=phase+i*Math.PI*2/sparksPerTile;
   const distance=(24+Math.random()*25)*Math.min(1,rect.width/40+0.35);
   spark.style.left=x+'px';
   spark.style.top=y+'px';
   spark.style.setProperty('--spark-x',Math.cos(angle)*distance+'px');
   spark.style.setProperty('--spark-y',Math.sin(angle)*distance+'px');
   spark.style.setProperty('--spark-angle',angle+'rad');
   spark.style.animationDuration=(sparkDurationMs*(0.7+Math.random()*0.3))+'ms';
   spark.style.animationDelay=(Math.random()*maxSparkDelayMs)+'ms';
   burst.append(spark);
  }
 }
 board.append(burst);
 setTimeout(()=>burst.remove(),sparkDurationMs+maxSparkDelayMs+45);
}
function arrangeTiles(id,destination,index){
 const nextPlaced=placed.filter(tile=>tile!==id);
 const nextOrder=[...order];
 if(destination==='word')nextPlaced.splice(Math.min(index,nextPlaced.length),0,id);
 else if(index!==undefined&&nextOrder[index]!==id){
  nextOrder.splice(nextOrder.indexOf(id),1);
  nextOrder.splice(index,0,id);
 }
 return {placed:nextPlaced,order:nextOrder};
}
function move(id,destination,index=destination==='word'?placed.length:undefined){
 if(refreshExpiredDaily()||locked||!ready||!getTile(id))return;
 ({placed,order}=arrangeTiles(id,destination,index));
 const discovery=registerSelection();
 render();
 if(discovery)burstWord();
}
function toggle(id,focus=false){if(placed.includes(id))move(id,'rack');else move(id,'word');if(focus&&!locked)document.querySelector('[data-tile="'+id+'"]')?.focus({preventScroll:true})}

const storageKey=mode=>'letterloom.progress.v1.'+mode;
function readProgress(mode){
 try{return JSON.parse(window.localStorage.getItem(storageKey(mode)));}
 catch{return null;}
}
function restoreWords(saved){
 if(!Array.isArray(saved?.words)||saved.date!==progress.date||saved.rack!==progress.rack)return;
 for(const word of saved.words)hunt.add(word);
}
function saveProgress(){
 try{
  const {mode,date,rack}=progress;
  const words=hunt.foundWords().map(entry=>entry.word);
  window.localStorage.setItem(storageKey(mode),JSON.stringify({date,rack,words}));
 }catch{
  // A blocked or full storage area should not interrupt play.
 }
}

function start(sharedRack,{mode='practice',date=null,saved}={}){
 if(!ready)return;
 const rack=newRack(entries,sharedRack);tiles=rack.tiles;best=rack.best;multipliers=rack.multipliers;playable=rack.playable;hunt=createHunt(playable);order=tiles.map(t=>t.id);placed=[];locked=false;
 progress={mode,date,rack:encodeRack(tiles,multipliers)};
 restoreWords(saved);
 saveProgress();
 if(!dailyMode){
  const shareURL=new URL(window.location.href);
  shareURL.search='';
  shareURL.hash='';
  shareURL.searchParams.set('rack',progress.rack);
  $('shareLink').href=shareURL.href;
  $('shareStatus').textContent='';
  const rackShare=$('rackShare');
  $('playBoard').append(rackShare);
  rackShare.hidden=false;
 }
 result.hidden=true;resultContent.replaceChildren();$('playScreen').hidden=false;$('rulesBtn').hidden=false;render();renderHunt();
}
function resumePractice(){
 const sharedRack=readSharedRack(searchParams);
 const mode=sharedRack?'shared':'practice';
 const saved=readProgress(mode);
 const savedRack=decodeRack(saved?.rack);
 let rack=sharedRack??savedRack;
 if(sharedRack&&!sharedRack.slotMultipliers&&sharedRack.rackLetters===savedRack?.rackLetters)rack=savedRack;
 start(rack,{mode,saved});
}
const fmt=n=>n.toLocaleString('en-GB');
function renderHunt(discovery){
 const found=hunt?.foundWords()??[],count=found.length;
 $('foundRatio').textContent=fmt(count);
 $('huntBest').textContent=count?found[0].points+' pts':'—';
 $('foundEmpty').hidden=count>0;
 const list=$('foundList');list.replaceChildren();
 for(const entry of found){
  const li=document.createElement('li');
  if(entry.word===discovery)li.className='found-discovery';
  const w=document.createElement('span');w.className='found-word';w.textContent=entry.word;const points=document.createElement('strong');points.textContent=entry.points;li.append(w,points);list.append(li);
 }
 $('endRound').disabled=!ready||locked;
}
function registerSelection(){
 if(locked||!ready||!hunt)return false;
 const added=hunt.add(currentWord());
 if(added.status!=='added')return false;
 restoreWords(readProgress(progress.mode));
 saveProgress();
 renderHunt(added.entry.word);
 if(hunt.complete&&!dailyMode)finish();
 return true;
}
function percentage(value,complete){
 return Math.min(complete?100:99.9,Math.round(value*10)/10).toLocaleString('en-GB',{maximumFractionDigits:1})+'%';
}
function makeDistribution(groups,bestPoints){
 const section=document.createElement('section');section.className='vertical-distribution';section.setAttribute('aria-labelledby','distribution-title');
 const heading=document.createElement('h3');heading.id='distribution-title';heading.textContent='Score distribution';
 const legend=document.createElement('div');legend.className='distribution-legend';
 for(const [cls,label] of [['found','Found'],['unfound','Unfound']]){
  const item=document.createElement('span');const swatch=document.createElement('i');swatch.className=cls;item.append(swatch,document.createTextNode(label));legend.append(item);
 }
 const header=document.createElement('div');header.className='chart-heading';header.append(heading,legend);
 const detail=document.createElement('div');detail.className='chart-detail';detail.setAttribute('aria-live','polite');
 const axisLayout=document.createElement('div');axisLayout.className='chart-layout';
 const axis=document.createElement('div');axis.className='chart-axis';axis.setAttribute('aria-hidden','true');
 const maxCount=Math.max(1,...groups.map(g=>g.total)),step=Math.ceil(maxCount/4),max=step*4;
 for(let i=4;i>=0;i--){const tick=document.createElement('span');tick.textContent=fmt(i*step);axis.append(tick)}
 const scroller=document.createElement('div');scroller.className='chart-scroll';
 const chart=document.createElement('div');chart.className='column-chart';chart.style.setProperty('--columns',groups.at(-1).points-groups[0].points+1);chart.setAttribute('role','group');chart.setAttribute('aria-label','Found and unfound words by points');
 const byScore=new Map(groups.map(g=>[g.points,g]));
 let active=null;
 const select=(group,btn)=>{
  if(active){active.classList.remove('active');active.setAttribute('aria-pressed','false')}
  active=btn;btn.classList.add('active');btn.setAttribute('aria-pressed','true');
  detail.textContent=group.points+' pts  ·  '+fmt(group.found)+' found  ·  '+fmt(group.unfound)+' unfound';
 };
 for(let points=groups[0].points;points<=groups.at(-1).points;points++){
  const g=byScore.get(points)??{points,total:0,found:0,unfound:0};
  const column=document.createElement('button');column.type='button';column.className='chart-column';column.setAttribute('aria-label',g.points+' points: '+g.found+' found, '+g.unfound+' unfound');column.setAttribute('aria-pressed','false');column.title=g.points+' pts: '+g.found+' found, '+g.unfound+' unfound';
  const track=document.createElement('span');track.className='column-track';
  const stack=document.createElement('span');stack.className='column-stack';stack.style.height=(g.total/max*100)+'%';
  const missing=document.createElement('span');missing.className='column-unfound';missing.style.flexGrow=String(g.unfound);
  const found=document.createElement('span');found.className='column-found';found.style.flexGrow=String(g.found);
  stack.append(missing,found);track.append(stack);
  const label=document.createElement('span');label.className='column-label';label.textContent=g.points;column.append(track,label);chart.append(column);
  column.addEventListener('click',()=>select(g,column));column.addEventListener('focus',()=>select(g,column));
  if(g.points===bestPoints||(!active&&bestPoints===null&&g.total))select(g,column);
 }
 scroller.append(chart);axisLayout.append(axis,scroller);
 const units=document.createElement('div');units.className='chart-units';units.textContent='Points per word';
 section.append(header,detail,axisLayout,units);return section;
}
function renderResults(){
 if(!playable.length){
  const message=document.createElement('p');
  message.textContent='There are no playable words in this rack.';
  resultContent.replaceChildren(message);
  return;
 }
 const found=hunt.foundWords(),highest=found[0],word=highest?.word??'No words found',points=highest?.points??0,stats=distributionFor(playable,points);
 const summary=document.createElement('div');summary.className='result-metrics';
 function metric(label,pct,description){
  const item=document.createElement('div');item.className='result-metric';
  const title=document.createElement('h3');title.textContent=label;
  const value=document.createElement('strong');value.className='rank-value';value.textContent=pct;
  const text=document.createElement('p');text.textContent=description;item.append(title,value,text);return item;
 }
 const topScore=metric('Best score percentile',percentage(stats.percentile,stats.higher===0),fmt(stats.atOrBelow)+' of '+fmt(stats.total)+' words scored at or below yours.');
 const bestFound=document.createElement('p');bestFound.className='result-best';
 bestFound.textContent=highest?word+' · '+fmt(points)+' pts':word;
 topScore.insertBefore(bestFound,topScore.lastElementChild);
 if(!dailyMode){
  const benchmark=document.createElement('p');
  benchmark.textContent='Best possible: '+best.word+' · '+fmt(best.points)+' pts';
  topScore.append(benchmark);
 }
 summary.append(topScore,metric('Words found',percentage(found.length/stats.total*100,hunt.complete),fmt(found.length)+' of '+fmt(stats.total)+' possible words.'));
 const groups=huntDistribution(playable,found);
 resultContent.replaceChildren(summary,makeDistribution(groups,highest?points:null));
}
function finish(){
 if(refreshExpiredDaily()||locked||!ready||!hunt)return;
 locked=true;cleanDrag();
 $('playScreen').hidden=true;$('rulesBtn').hidden=true;
 $('result-title').textContent=dailyMode?'Daily results':hunt.complete?'Every word found!':'Round complete';
 if(dailyMode){
  const found=hunt.foundWords();
  dailySubmission={
   date:progress.date,rack:progress.rack,words:found.map(entry=>entry.word),attemptId:crypto.randomUUID()
  };
  $('leaderboard').hidden=true;
 }else{
  resultContent.before($('rackShare'));
 }
 renderResults();result.hidden=false;
 $('result-title').focus({preventScroll:true});window.scrollTo({top:0,behavior:'instant'});
 if(dailyMode)uploadDailyScore();
}
for(const container of [rackEl,slotsEl]){
 container.addEventListener('click',e=>{const btn=e.target.closest('[data-tile]');if(btn&&performance.now()>suppressClickUntil&&!locked)toggle(Number(btn.dataset.tile),e.detail===0)});
 container.addEventListener('pointerdown',e=>{
  const btn=e.target.closest('[data-tile]');if(!btn||drag||locked||!ready||e.button!==0)return;
  const rect=btn.getBoundingClientRect();drag={id:Number(btn.dataset.tile),pointer:e.pointerId,x:e.clientX,y:e.clientY,rect,btn,moved:false,ghost:null};btn.setPointerCapture(e.pointerId);
 });
}
function cleanDrag(){
 if(!drag)return;
 const {ghost,btn,pointer,landing}=drag;
 drag=null;
 ghost?.remove();
 landing?.classList.remove('over');
 btn.classList.remove('dragging');
 game.classList.remove('drag-active');
 for(const tile of game.querySelectorAll('.tile.shifted')){
  tile.classList.remove('shifted');
  tile.style.removeProperty('translate');
 }
 if(btn.hasPointerCapture(pointer))btn.releasePointerCapture(pointer);
}
function dropTarget(x,y){
 const target=document.elementFromPoint(x,y);
 const grid=target?.closest('#slots,#rack');
 if(grid!==slotsEl&&grid!==rackEl)return null;
 const cell=target.closest('.slot,.rack-place');
 const destination=grid===slotsEl?'word':'rack';
 if(cell)return {destination,index:destination==='word'?Number(cell.dataset.slot):order.indexOf(Number(cell.dataset.rack))};
 const {left,width}=grid.getBoundingClientRect();
 const index=Math.max(0,Math.min(9,Math.floor((x-left)/width*10)));
 return {destination,index};
}
function previewDrop(target){
 if(drag.preview?.destination===target?.destination&&drag.preview?.index===target?.index)return;
 drag.preview=target;
 const next=target?arrangeTiles(drag.id,target.destination,target.index):{placed,order};
 const destinationFor=id=>{
  const wordIndex=next.placed.indexOf(id);
  return wordIndex===-1?rackEl.children[next.order.indexOf(id)]:slotsEl.children[wordIndex];
 };
 drag.landing?.classList.remove('over');
 drag.landing=target?destinationFor(drag.id):null;
 drag.landing?.classList.add('over');
 const shifts=[];
 for(const tile of game.querySelectorAll('.tile')){
  if(tile===drag.btn)continue;
  const destination=destinationFor(Number(tile.dataset.tile));
  if(destination===tile.parentElement){
   shifts.push([tile,'']);
   continue;
  }
  const from=tile.parentElement.getBoundingClientRect(),to=destination.getBoundingClientRect();
  shifts.push([tile,(to.left-from.left)+'px '+(to.top-from.top)+'px']);
 }
 for(const [tile,offset] of shifts){
  tile.style.translate=offset;
  tile.classList.toggle('shifted',Boolean(offset));
 }
}
document.addEventListener('pointermove',e=>{
 if(!drag||drag.pointer!==e.pointerId)return;
 if(!drag.moved&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<(e.pointerType==='touch'?7:4))return;
 if(!drag.moved){
  drag.moved=true;
  game.classList.add('drag-active');
  drag.btn.classList.add('dragging');
  drag.ghost=document.createElement('div');
  drag.ghost.className='ghost';
  drag.ghost.textContent=getTile(drag.id).letter;
  Object.assign(drag.ghost.style,{width:drag.rect.width+'px',height:drag.rect.height+'px'});
  game.append(drag.ghost);
 }
 drag.ghost.style.left=e.clientX+'px';drag.ghost.style.top=e.clientY+'px';
 previewDrop(dropTarget(e.clientX,e.clientY));
});
document.addEventListener('pointerup',e=>{
 if(!drag||drag.pointer!==e.pointerId)return;
 const {id,moved}=drag;
 const target=moved?dropTarget(e.clientX,e.clientY):null;
 cleanDrag();
 if(!moved)return;suppressClickUntil=performance.now()+400;e.preventDefault();
 if(target)move(id,target.destination,target.index);
});
for(const event of ['pointercancel','lostpointercapture']){
 document.addEventListener(event,e=>{if(drag?.pointer===e.pointerId)cleanDrag();});
}
$('shuffle').addEventListener('click',()=>{
 const unused=order.filter(id=>!placed.includes(id));for(let i=unused.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[unused[i],unused[j]]=[unused[j],unused[i]]}
 order=order.map(id=>placed.includes(id)?id:unused.shift());render();
});
$('clear').addEventListener('click',()=>{placed=[];render()});$('endRound').addEventListener('click',finish);
$('reload').addEventListener('click',()=>{
 if(dailyMode){
  if(refreshExpiredDaily())return;
  locked=false;
  dailySubmission=null;
  result.hidden=true;
  $('playScreen').hidden=false;
  $('rulesBtn').hidden=false;
  render();renderHunt();
  $('endRound').focus({preventScroll:true});
  window.scrollTo({top:0,behavior:'instant'});
  return;
 }
 const url=new URL(window.location.href);
 url.searchParams.delete('rack');
 url.searchParams.delete('letters');
 url.searchParams.set('mode','practice');
 if(url.href!==window.location.href){
  window.history.replaceState(window.history.state,'',url);
 }
 start();window.scrollTo({top:0,behavior:'instant'});
});
$('copyShareLink').addEventListener('click',async()=>{
 const link=$('shareLink').href;
 let message;
 try{
  await navigator.clipboard.writeText(link);
  message='Link copied.';
 }catch{
  message='Couldn’t copy. You can copy the address from the share link.';
 }
 if($('shareLink').href===link)$('shareStatus').textContent=message;
});
document.addEventListener('keydown',e=>{
 if(!ready||locked||document.querySelector('dialog[open]')||e.ctrlKey||e.metaKey||e.altKey||e.repeat)return;
 if(/^[a-zA-Z]$/.test(e.key)){const id=order.find(i=>!placed.includes(i)&&getTile(i).letter===e.key.toUpperCase());if(id!==undefined){e.preventDefault();move(id,'word')}}
 else if(e.key==='Backspace'&&placed.length){e.preventDefault();move(placed.at(-1),'rack')}
});
for(const [btn,id] of [['rulesBtn','rules'],['creditsBtn','credits']]){
 const dlg=$(id);$(btn).addEventListener('click',()=>dlg.showModal());dlg.querySelectorAll('.dismiss,.close').forEach(b=>b.addEventListener('click',()=>dlg.close()));dlg.addEventListener('click',e=>{if(e.target===dlg){const r=dlg.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dlg.close()}})
}

function refreshExpiredDaily(){
 if(!dailyMode||!ready||Date.now()<dailyDeadline)return false;
 loadDaily();
 return true;
}

function isPlayerName(name){
 return typeof name==='string'&&/^[A-Z][a-z]+ [A-Z][a-z]+ [1-9][0-9]{3}$/.test(name);
}
function readPlayer(){
 try{
  const player=JSON.parse(window.localStorage.getItem(playerStorageKey));
  if(typeof player?.token==='string'&&/^[a-f0-9]{64}$/.test(player.token)){
   return {token:player.token,displayName:isPlayerName(player.displayName)?player.displayName:null};
  }
 }catch{
  // Storage may be disabled or the saved data may be unreadable.
 }
 return {};
}
function leaderboardRows(rows,possibleWords){
 return rows.map(row=>{
  const tr=document.createElement('tr');
  const rank=document.createElement('td');
  const player=document.createElement('th');
  const bestScore=document.createElement('td');
  const words=document.createElement('td');
  words.className='leaderboard-percent';
  rank.textContent=fmt(row.rank);
  player.scope='row';
  player.textContent=row.displayName+(row.isCurrentPlayer?' (you)':'');
  bestScore.textContent=fmt(row.bestScore);
  tr.classList.toggle('current-player',row.isCurrentPlayer);
  const pct=possibleWords?row.wordsFound/possibleWords*100:0;
  words.textContent=percentage(pct,row.wordsFound===possibleWords);
  tr.append(rank,player,bestScore,words);
  return tr;
 });
}
function renderLeaderboard(saved){
 const rows=[...saved.top];
 if(!rows.some(row=>row.isCurrentPlayer))rows.push({...saved,isCurrentPlayer:true});
 $('leaderboardRows').replaceChildren(...leaderboardRows(rows,saved.possibleWords));
 const total=saved.totalPlayers;
 $('leaderboardTotal').textContent=fmt(total)+(total===1?' player today':' players today');
 $('leaderboard').hidden=false;
}

const historyDialog=$('history');
const historyStart='2026-12-30';
let historyDate,historyRequest;
function puzzleLabel(day){
 const date=new Date(day+'T12:00:00Z');
 const number=(date-Date.parse(historyStart+'T12:00:00Z'))/86400000+1;
 const dayOfMonth=date.getUTCDate();
 const ordinal=new Intl.PluralRules('en-GB',{type:'ordinal'}).select(dayOfMonth);
 const suffix={one:'st',two:'nd',few:'rd',other:'th'}[ordinal];
 const month=date.toLocaleDateString('en-GB',{month:'long',year:'numeric',timeZone:'UTC'});
 return 'Puzzle '+number+': '+dayOfMonth+suffix+' '+month;
}
function shiftDay(day,by){
 const date=new Date(day+'T12:00:00Z');
 date.setUTCDate(date.getUTCDate()+by);
 return date.toISOString().slice(0,10);
}
async function showPastLeaderboard(day){
 historyDate=day;
 $('historyDate').textContent=puzzleLabel(day);
 $('historyPrevious').disabled=day<=historyStart;
 $('historyNext').disabled=day>=progress.date;
 $('historyTable').hidden=true;
 $('historyRows').replaceChildren();
 $('historyStatus').textContent='Loading leaderboard…';
 historyRequest?.abort();
 const request=new AbortController();
 historyRequest=request;
 const url=new URL('leaderboard',dailyURL);
 url.searchParams.set('date',day);
 const {token}=readPlayer();
 try{
  const response=await fetch(url,{
   headers:token?{Authorization:'Bearer '+token}:{},
   signal:AbortSignal.any([request.signal,AbortSignal.timeout(8000)])
  });
  if(!response.ok)throw new Error('Past leaderboard request failed');
  const data=await response.json();
  if(historyRequest!==request||!historyDialog.open)return;
  if(!data.totalPlayers){
   $('historyStatus').textContent='No scores available for this day.';
   return;
  }
  $('historyRows').replaceChildren(...leaderboardRows(data.rows,data.possibleWords));
  $('historyStatus').textContent=fmt(data.totalPlayers)+(data.totalPlayers===1?' player':' players');
  $('historyTable').hidden=false;
  $('historyTable').scrollTop=0;
 }catch{
  if(historyRequest===request&&historyDialog.open)$('historyStatus').textContent='Couldn’t load this leaderboard. Close and reopen to try again.';
 }
}
if(dailyURL){
 $('historyBtn').addEventListener('click',()=>{
  const yesterday=shiftDay(progress.date,-1);
  historyDialog.showModal();
  showPastLeaderboard(yesterday<historyStart?historyStart:yesterday);
 });
 $('historyPrevious').addEventListener('click',()=>{if(historyDate>historyStart)showPastLeaderboard(shiftDay(historyDate,-1));});
 $('historyNext').addEventListener('click',()=>{if(historyDate<progress.date)showPastLeaderboard(shiftDay(historyDate,1));});
 historyDialog.querySelector('.close').addEventListener('click',()=>historyDialog.close());
 historyDialog.addEventListener('close',()=>historyRequest?.abort());
}
async function fetchSubmission(path,options,onRetry,stillActive=()=>true){
 const url=new URL(path,dailyURL);
 for(let attempt=0;attempt<=submissionRetries;attempt++){
  if(!stillActive())return null;
  let response;
  try{
   response=await fetch(url,{...options,signal:AbortSignal.timeout(submissionTimeout)});
  }catch(error){
   if(attempt===submissionRetries)throw error;
  }
  if(response&&(!retryableStatus.has(response.status)||attempt===submissionRetries))return response;
  if(!stillActive())return null;
  onRetry(attempt+1);
  await new Promise(resolve=>setTimeout(resolve,250*(attempt+1)+Math.random()*150));
 }
}
async function uploadDailyScore(){
 const submission=dailySubmission;
 if(!submission||refreshExpiredDaily())return;
 const status=$('scoreStatus'),retry=$('retryScore');
 let player=readPlayer();
 const retryStatus=(operation,attempt)=>{
  if(dailySubmission===submission)status.textContent=operation+' Retrying ('+attempt+' of '+submissionRetries+')…';
 };
 retry.hidden=true;
 if(!player.displayName){
  status.textContent='Creating your player name…';
  try{
   playerRegistration??=registerPlayer(attempt=>retryStatus('Creating your player name.',attempt))
    .finally(()=>{playerRegistration=null;});
   player=await playerRegistration;
  }catch(error){
   if(dailySubmission!==submission)return;
   status.textContent=error.message;
   retry.hidden=false;
   return;
  }
 }
 if(dailySubmission!==submission||refreshExpiredDaily())return;
 status.textContent='Saving your score…';
 try{
  const response=await fetchSubmission('scores',{
   method:'POST',headers:{Authorization:'Bearer '+player.token,'Content-Type':'application/json'},
   body:JSON.stringify(submission)
  },attempt=>retryStatus('Saving your score.',attempt),()=>dailySubmission===submission&&!refreshExpiredDaily());
  if(!response||dailySubmission!==submission)return;
  if(response.status===409){
   status.textContent='This rack is no longer accepting scores.';
   return;
  }
  if(!response.ok)throw new Error('Score upload failed (HTTP '+response.status+')');
  const saved=await response.json();
  if(dailySubmission!==submission)return;
  renderLeaderboard(saved);
  status.textContent='';
 }catch{
  if(dailySubmission!==submission)return;
  status.textContent='Couldn’t save your score. You can try again.';
  retry.hidden=false;
 }
}
function savePlayer(player){
 try{
  window.localStorage.setItem(playerStorageKey,JSON.stringify(player));
 }catch{
  throw new Error('Couldn’t save your player name in browser storage.');
 }
}
function playerToken(){
 const existing=readPlayer().token;
 if(existing)return existing;
 const token=Array.from(crypto.getRandomValues(new Uint8Array(32)),byte=>byte.toString(16).padStart(2,'0')).join('');
 savePlayer({token});
 return token;
}
async function registerPlayer(onRetry){
 const token=playerToken();
 let response;
 try{
  response=await fetchSubmission('players',{
   method:'POST',headers:{Authorization:'Bearer '+token},cache:'no-store'
  },onRetry);
 }catch{
  throw new Error('Couldn’t reach the player name service.');
 }
 if(!response.ok)throw new Error('Couldn’t create a player name (HTTP '+response.status+').');
 const payload=await response.json().catch(()=>null);
 const displayName=payload?.displayName;
 if(!isPlayerName(displayName))throw new Error('The player name service returned an invalid name.');
 const player={token,displayName};
 savePlayer(player);
 return player;
}

async function fetchDailyChallenge(){
 try{
  const token=playerToken();
  dailyLoadId??=crypto.randomUUID();
  const response=await fetchSubmission('loads',{
   method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
   body:JSON.stringify({loadId:dailyLoadId}),cache:'no-store'
  },attempt=>{$('loadStatus').textContent='Joining today’s leaderboard. Retrying ('+attempt+' of '+submissionRetries+')…';});
  if(response?.ok)return {response,token};
 }catch{
  // The daily puzzle is still available when storage or load logging is unavailable.
 }
 return {response:await fetch(dailyURL,{cache:'no-store',signal:AbortSignal.timeout(8000)})};
}

async function loadDaily(){
 clearTimeout(dailyTimer);
 dailySubmission=null;
 ready=false;
 cleanDrag();
 result.hidden=true;
 $('playScreen').hidden=false;
 $('gameLayout').hidden=true;
 $('dailyMeta').hidden=true;
 $('loadingPanel').hidden=false;
 $('retryDaily').hidden=true;
 $('loadStatus').textContent='Loading the daily rack…';
 if(!dailyURL){
  $('loadStatus').textContent='The daily rack is unavailable. You can still play Practice.';
  return;
 }
 try{
  const {response,token}=await fetchDailyChallenge();
  if(!response.ok)throw new Error('Daily rack request failed (HTTP '+response.status+')');
  const challenge=await response.json();
  const rack=decodeRack(challenge.rack);
  const duration=Date.parse(challenge.endsAt)-Date.parse(challenge.serverTime);
  const date=new Date(challenge.date+'T12:00:00Z');
  if(!rack||!(duration>0&&duration<=25*60*60*1000)||!Number.isFinite(date.getTime())){
   throw new Error('Invalid daily rack response');
  }
  if(token&&token===readPlayer().token&&isPlayerName(challenge.displayName)){
   try{savePlayer({token,displayName:challenge.displayName});}
   catch{/* The puzzle can still open if browser storage becomes unavailable. */}
  }
  dailyDeadline=Date.now()+duration;
  $('dailyDate').textContent=puzzleLabel(challenge.date);
  ready=true;
  start(rack,{mode:'daily',date:challenge.date,saved:readProgress('daily')});
  $('dailyMeta').hidden=challenge.date<historyStart;
  if(historyDialog.open)$('historyNext').disabled=historyDate>=challenge.date;
  dailyLoadId=null;
  $('gameLayout').hidden=false;
  $('loadingPanel').hidden=true;
  dailyTimer=setTimeout(refreshExpiredDaily,duration);
 }catch(error){
  console.error(error);
  ready=false;
  $('loadStatus').textContent='Couldn’t load the daily rack. Try again or play Practice.';
  $('retryDaily').hidden=false;
 }
}

$(dailyMode?'dailyMode':'practiceMode').setAttribute('aria-current','page');
if(dailyMode){
 $('gameLayout').hidden=true;
 $('endRound').textContent='Submit';
 $('reload').textContent='Back to puzzle';
 $('scoreboard').hidden=false;
 $('retryScore').addEventListener('click',uploadDailyScore);
 $('roundRules').textContent='Submit to see your best-score percentile, how many words you found and the score distribution. You can go back to find more words and submit again. A new puzzle starts at midnight UK time.';
 $('retryDaily').addEventListener('click',loadDaily);
 document.addEventListener('visibilitychange',refreshExpiredDaily);
}
render();
try{
 const response=await fetch(new URL('enable.txt',document.currentScript.src));
 if(!response.ok)throw new Error('Word list request failed (HTTP '+response.status+')');
 entries=compile(await response.text());
 if(entries.length<100000)throw new Error('Word list incomplete');
 if(dailyMode){
  await loadDaily();
 }else{
  ready=true;resumePractice();$('loadingPanel').hidden=true;
 }
}catch(error){console.error(error);ready=false;$('loadStatus').textContent='Word list could not load. Refresh the page to retry.'}

})();
