<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Drawing review · Wire to IFC</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f5f1;color:#152f39;font:16px/1.48 system-ui,sans-serif}header{background:#102f39;color:white;padding:22px max(16px,calc((100% - 1120px)/2))}header span,.eyebrow{font-size:11px;font-weight:750;text-transform:uppercase;letter-spacing:.14em}h1{margin:3px 0 2px;font-size:clamp(25px,4.5vw,42px);line-height:1.15;letter-spacing:-.04em}main{max-width:1152px;padding:16px;margin:auto}h2{margin:0;font-size:21px;letter-spacing:-.03em}p{margin:6px 0 11px}section{background:white;border:1px solid #d6deda;padding:18px;border-radius:13px;margin-bottom:14px}button,select,input{font:inherit;min-height:40px;max-width:100%;accent-color:#006f70}button,select{font-size:14px;border:1px solid #b9c8c9;border-radius:7px;padding:7px 12px;background:white;color:#12333d;cursor:pointer}button[aria-pressed=true]{background:#0b545c;border-color:#0b545c;color:white}select{font-weight:650}.bar{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin:12px 0}canvas{display:block;width:100%;height:auto;background:white}#stage{background:#fff;overflow:auto;max-height:76vh;border:1px solid #bacbca;border-radius:6px;position:relative}#panel{display:grid;grid-template-columns:1fr 1fr;gap:12px}strong{font-weight:720}.teal{color:#006967}.red{color:#ae351e}.small,summary{color:#466069;font-size:14px}#line{font-variant-numeric:tabular-nums;margin:6px 0 0;font-weight:660}.datum{font-size:1.5em;font-weight:740;letter-spacing:-.04em}.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:14px}#notes{max-height:250px;overflow:auto;white-space:pre-wrap;font-size:13px;background:#f4f6f5;padding:8px;overflow-wrap:anywhere}#hint{min-height:40px}a{color:#026369}summary{cursor:pointer}label{font-size:13px;font-weight:700}#stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}#stats div{background:#f3f6f7;padding:8px;border-radius:4px;font-size:13px}#rows button{min-width:41px}h3{font-size:16px;margin:12px 0 4px}small{font-size:13px}footer{font-size:13px;color:#43606b;padding:2px 4px 24px}@media(max-width:660px){section{padding:12px}main{padding:10px}#panel{grid-template-columns:1fr}#stats{grid-template-columns:repeat(2,1fr)}.bar{gap:5px}button{padding:5px 9px}#rows button{min-width:35px}body{font-size:15px}.legend{gap:6px 12px}}
</style>
<header><span>Coordination review &nbsp; / &nbsp; 29 December 2026</span><h1>Where the wire and the model diverged</h1><div>Seven sheets · December build B · Private diagnostic</div></header>
<main>
<section>
<div class="bar" id="modes" style="margin-top:0"></div>
<div id="rowArea"><h2>Select a rack row</h2><div class="bar" id="rows"></div>
<div class="legend"><b class="teal">■ November wire band</b><b class="red">■ December IFC cabinets</b></div><p id="line"></p><div class="small">Centres measured north from the southwest datum. The schedule sets the tile address. The image is a registration check.</div></div>
<div id="wireArea" hidden><h2>Inspect a drawing region</h2>
<div class="bar"><select id="sheet" aria-label="Sheet"></select><select id="area" aria-label="Drawing region"></select></div>
<div class="bar" id="looks"></div><p class="small" id="hint"></p>
<div class="bar"><label for="seam">Seam</label><input id="seam" type="range" value="50" min="5" max="95"><button id="reset">Centre</button><button id="getsvg">Export region SVG</button></div></div>
<div class="bar"><label for="zoom">Zoom</label><input id="zoom" type="range" min="100" max="400" value="100" step="25"><span class="small" id="percent">100%</span></div>
<div id="stage"><canvas id="plan" aria-label="Registered plan with comparison layers"></canvas></div>
<div id="metrics" hidden><p class="small">Each quadrant shows source ink covered / wire supported, within one pixel. Text masking and line extraction are provisional. Blank regions have no score.</p><div id="stats"></div></div>
<p class="small" id="caption"></p>
<details id="txt" hidden><summary>Inspect provisional word candidates, including low-confidence reads</summary><p class="small">OCR is grouped by overlapping tile. Each line gives the sheet coordinates, token and OCR confidence. Read critical cells on the original.</p><div id="notes"></div></details>
</section>
<div id="panel"><section><span class="eyebrow">A-601 · Cabinet types</span><div class="datum">119 + 9 = 128</div><p>The sheet specifies 119 cabinets 600 mm wide and nine 800 mm wide. All 128 IFC cabinets are 600 mm wide. The correct count hid 1,800 mm of missing cabinet width across six rows.</p><button onclick="openSheet('A-601')">Inspect the schedule</button></section>
<section><span class="eyebrow">A-602 · Construction data</span><div class="datum">4 of 8 doors</div><p>The schedule shows four end doors per aisle at 2,055.5 mm high. The IFC contains two per aisle at 2,555.5 mm. The structural slab top is −700 mm where the stated top is −900 mm.</p><button onclick="openSheet('A-602')">Inspect construction data</button></section></div>
<section><h2>Why the checks disagreed</h2>
<h3>Two complementary pictures cover the whole area</h3><p>That tells us every location was available to inspect. Match quality needs separate tests in both directions. A drawing with a missing line can still give every line it kept a perfect match.</p>
<h3>Two coordinate systems survived in the November files</h3><p>The old DXF exporter divided 21,000 mm by 440 pixels. The corrected room spans 275 pixels. That room span maps to about 13,125 mm using the old factor. The outer DXF rectangle still measures about 21,000 mm because it uses the wrong bounds too. The first A-row band in the saved DXF is only 477.3 mm deep. This is a separate defect from the row reversal.</p>
<h3>The December model was checked from the file</h3><p>All seven pipe overlaps are 0.15 mm. One branch face coordinate was rounded and reused. The supply and return remain separate. Confirm the intended system representation at the actual equipment and entries. Avoid a fictitious connection.</p>
</section>
<footer>Calibration and local checks only. No contest score. The row view projects the reloaded IFC onto A-101 using the saved room bounds. The November layer includes occupied, spare and cooling bays. The IFC layer highlights cabinets only. The drawing comparison uses a fresh provisional trace. All views work locally without a server.</footer>
</main>
<script>
const data=__DATA__, $=id=>document.getElementById(id),s=data.sheets;
const choose=(id,labels,cb)=>{for(let [k,v] of Object.entries(labels)){let b=document.createElement('button');b.textContent=v;b.dataset.key=k;b.onclick=()=>cb(k);$(id).appendChild(b)}};
const active=(id,k)=>Array.from($(id).children).forEach(b=>b.setAttribute('aria-pressed',b.dataset.key===k?'true':'false'));
let mode='row',row='A',look='overlay',serial=0;
const opts={overlay:'Overlay',left:'Half',right:'Swap halves',q1:'Quarters A',q2:'Quarters B',wire:'Wire',source:'Sheet',words:'Words'};
choose('modes',{row:'Row placement',trace:'Wire proof & words'},k=>{mode=k;refresh()});
choose('rows',Object.fromEntries(Object.keys(data.rows).map(r=>[r,r])),k=>{row=k;refresh()});
choose('looks',opts,k=>{look=k;refresh()});
for(let n of Object.keys(s))$('sheet').add(new Option(n,n));
function areas(){let a=$('area');a.innerHTML='';for(let n of Object.keys(s[$('sheet').value].areas))a.add(new Option(n.replaceAll('-',' '),n));}
function openSheet(n){mode='trace';look='source';$('sheet').value=n;areas();refresh();window.scrollTo(0,0)}
$('sheet').onchange=()=>{areas();refresh()};$('area').onchange=()=>{if(['source','words'].includes(look))look='overlay';refresh()};
$('reset').onclick=()=>{$('seam').value=50;refresh()};
$('zoom').oninput=()=>{$('plan').style.width=$('percent').textContent=$('zoom').value+'%'};
$('seam').oninput=refresh;
const info=()=>s[$('sheet').value].areas[$('area').value];
$('getsvg').onclick=()=>{const {lines,box:[x,y,r,b]}=info();let svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[x,y,r-x,b-y].join(' ')+'">'+lines.map(([a,c,d,e,w])=>'<line x1="'+a+'" y1="'+c+'" x2="'+d+'" y2="'+e+'" stroke="#15445b" stroke-width="'+w+'"/>').join('')+'</svg>';let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));a.download=$('sheet').value+'-'+$('area').value+'-provisional.svg';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
const images={};function refresh(){
const ticket=++serial, isrow=mode==='row',sheet=isrow?'A-101':$('sheet').value,src=s[sheet],rec=info(),full=['source','words'].includes(look);
active('modes',mode);active('rows',row);active('looks',look);$('rowArea').hidden=!isrow;$('wireArea').hidden=isrow;$('metrics').hidden=isrow||full;$('txt').hidden=isrow;
const [want,got]=data.axis[row];$('line').textContent='Row '+row+' · '+want.toLocaleString('en-US')+' mm on plan · '+got.toLocaleString('en-US')+' mm in IFC';
$('hint').textContent=full?'Full sheet. Use zoom to inspect any note or schedule.':look==='overlay'?'Orange strokes show the provisional wire over the original region.':look==='wire'?'Only the detected linework is visible.':'The seam swaps drawing and trace in the same coordinates. Nothing is mirrored.';
$('seam').disabled=!['left','right','q1','q2'].includes(look);
$('caption').textContent=isrow?'W marks the original wire. M marks the model. The same row label moved to a different location.':full?sheet+' · '+src.words.length+' OCR candidates. In Words view, orange boxes flag confidence below 80.':sheet+' · '+rec.lines.length+' observed segments · pixel coordinates only. Use printed measurements for fabrication dimensions.';
if(!isrow){$('notes').textContent=src.words.map(w=>'('+w[1]+', '+w[2]+')  '+w[0]+'   '+w[5]).join('\n');$('stats').innerHTML='';let pct=v=>v===null?'—':(100*v).toFixed(1)+'%';for(let name of ['NW','NE','SW','SE']){let n=document.createElement('div'),m=rec.metrics[name];n.textContent=name+'   '+pct(m.coverage)+' / '+pct(m.precision);$('stats').appendChild(n)}}
const paint=im=>{if(ticket!==serial)return;const [x,y,u,v]=isrow?[432,167,842,497]:full?[0,0,im.width,im.height]:rec.box;const w=u-x,h=v-y,scale=w<820?3:1,c=$('plan');c.width=w*scale;c.height=h*scale;const g=c.getContext('2d');g.scale(scale,scale);g.translate(-x,-y);g.drawImage(im,0,0);
if(isrow){for(let [key,col] of [['rows','#00766e'],['placed','#d43a1a']]){g.lineWidth=1.12;g.strokeStyle=col;g.fillStyle=col+'40';let values=data[key][row];for(let [a,b,d,e] of values){g.fillRect(a,b,d-a,e-b);g.strokeRect(a,b,d-a,e-b)}g.fillStyle=col;g.fillRect(434,values[0][1],26,16);g.font='bold 9px system-ui';g.fillStyle='white';g.fillText((key==='rows'?'W ':'M ')+row,437,values[0][1]+11)}return}
if(full){if(look==='words'){for(let [str,a,b,d,e,conf] of src.words){g.strokeStyle=conf<80?'#da4800':'#007872';g.lineWidth=0.85;g.strokeRect(a,b,d-a,e-b)}}return}
let dx=Math.round(w*Number($('seam').value)/100),dy=h>>1;g.save();g.beginPath();
if(look==='left')g.rect(x+dx,y,w-dx,h);else if(look==='right')g.rect(x,y,dx,h);else if(look==='q1'){g.rect(x+dx,y,w-dx,dy);g.rect(x,y+dy,dx,h-dy)}else if(look==='q2'){g.rect(x,y,dx,dy);g.rect(x+dx,y+dy,w-dx,h-dy)}else g.rect(x,y,w,h);
g.clip();g.fillStyle='#fff';if(look!=='overlay')g.fillRect(x,y,w,h);
g.strokeStyle=look==='overlay'?'#db4900bc':'#113854';for(let [a,b,d,e,t] of rec.lines){g.lineWidth=look==='overlay'?0.83:t;g.beginPath();g.moveTo(a,b);g.lineTo(d,e);g.stroke()}g.restore();
if(!$('seam').disabled){g.lineWidth=.7;g.strokeStyle='#d44300';g.setLineDash([3,3]);g.beginPath();g.moveTo(x+dx,y);g.lineTo(x+dx,v);if(look.startsWith('q')){g.moveTo(x,y+dy);g.lineTo(u,y+dy)}g.stroke()}};
if(images[sheet])paint(images[sheet]);else{const im=new Image();im.onload=()=>{images[sheet]=im;paint(im)};im.src=src.img}}
areas();refresh()
</script></html>
