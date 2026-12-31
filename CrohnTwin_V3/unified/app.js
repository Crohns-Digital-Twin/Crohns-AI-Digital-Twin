'use strict';
// A case is resolved once per selection. No renderer fits or calibrates a model.
(() => {
// Enable only after verifying the deployed HTTPS service. Never read a host from a link.
const STUDY_ORIGIN='https://crohntwin-v3-api-production.up.railway.app';
const canOpenStudy=!!STUDY_ORIGIN&&(
 location.origin==='https://crohns-digital-twin.github.io'||
 (location.hostname==='127.0.0.1'&&STUDY_ORIGIN.startsWith('http://127.0.0.1:'))
);
const $=id=>document.getElementById(id);
const data=JSON.parse($('input').textContent);
const live=data.mode==='live';
let demo=data.mode==='demo';
const fmt=v=>v.toFixed(4);
const months=[0,6,12,18,24];
const steps=[...document.querySelectorAll('[data-step]')];
const visit=i=>i?'Month '+months[i]:'Surgery';
const txt=(id,value)=>$(id).textContent=value;
const pathNames={updated:'Updated',forecast:'Forecast'};
function fixtures(){
  // Invented interface examples only. No project cases or fitted weights here.
  return [
    ['A',true,[.612,.819,.683,.622,.548],[.612,.553,.51,.469,.451],.541],
    ['B',false,[.364,.401,.445,.392,.378],null,.402],
    ['C',true,[.732,.41,.387,.421,.47],[.732,.668,.602,.580,.552],.62],
    ['D',true,[.243,.352,.301,.281,.233],[.243,.245,.249,.268,.262],.32]
  ].map(([id,sample,updated,forecast,fixed])=>({
    id:'Demo '+id,sample,split:'demo',
    models:{mixed:{updated,forecast:forecast||updated},clinical:{updated:Array(5).fill(fixed),forecast:Array(5).fill(fixed)}}
  }));
}
const cases=demo?fixtures():live?[]:data.cases;
const byId=new Map(cases.map(p=>[p.id,p]));
let index=live?data.index:cases.map(p=>({id:p.id,split:p.split,sample:p.sample,risk:p.models.mixed.updated[0]}));
let model='mixed',lane='updated',step=1,active=null,seq=0,clock=null,gut=null,timeline=null;
const picked=()=>active.models[model];
const other=()=>lane==='updated'?'forecast':'updated';
const current=()=>picked()[lane][step];
const change=(arr,i)=>{
  if(!i)return '—';
  const diff=Math.round(arr[i]*10000)-Math.round(arr[i-1]*10000);
  return (diff>0?'+':'')+fmt(diff/10000);
};
function source(i){
  if(!i)return 'Surgery sample';
  if(model==='clinical')return 'Fixed inputs';
  return i===1&&lane==='updated'&&active.sample?'Biopsy update':'Simulation';
}
function meaning(){
  if(model==='clinical')return 'Sex and smoking are fixed at surgery. A new biopsy cannot change this two-input score.';
  if(!step)return 'Both paths start at surgery. The model estimates recurrence at the follow-up examination.';
  if(!active.sample)return 'There is no six-month biopsy. Both paths simulate the same follow-up states from surgery.';
  if(step===1&&lane==='updated')return 'This score uses the biopsy collected at the outcome visit. Select Forecast to see the estimate made without that biopsy.';
  if(lane==='forecast')return 'This simulation uses only the surgery inputs. It excludes all later biopsy information.';
  return 'This simulated state follows the six-month biopsy update. No later biopsy was measured.';
}
function sync(){
  if(!active)return;
  const matches=!!gut&&!!timeline&&
    ['gut','gl'].every(id=>$(id).dataset.score===$('score').textContent&&$(id).dataset.month===String(6*step))&&
    $('chart').querySelector('[data-visit="'+step+'"]')?.dataset.score===$('score').textContent;
  $('align').classList.toggle('warn',!matches);
  txt('align',matches?'All three views agree':gut&&timeline?'Check display values':'3D unavailable');
}
function lose(id){
 if(id==='gut'){
   gut=null;$('gut').hidden=true;$('noGut').hidden=false;
   $('focus').disabled=$('reset').disabled=$('expand').disabled=true;
 }else{
   timeline=null;$('gl').hidden=$('ticks').hidden=true;$('noTime').hidden=false;$('home').disabled=true;
 }
 $('save').disabled=!gut;sync();
}
function mount(){
 try{
    gut=window.mountGut($('gut'));
    $('gut').querySelector('canvas').addEventListener('webglcontextlost',()=>lose('gut'));
 }catch(e){lose('gut')}
 try{timeline=window.mountTimeline(()=>lose('timeline'))}catch(e){lose('timeline')}
}
function chart(){
 const host=$('chart'),w=Math.max(200,host.clientWidth),h=Math.max(112,host.clientHeight);
 const x=i=>31+i*(w-54)/4,y=s=>10+(1-s)*(h-34),m=picked();
 const color=p=>p==='updated'?'#007974':'#bd581e';
 let svg='<svg role="img" aria-label="Trajectory from surgery to month 24" viewBox="0 0 '+w+' '+h+'">';
 for(const v of [0,.25,.5,.75,1]){
   svg+='<line x1="31" x2="'+(w-21)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#dfe9ed"/><text text-anchor="end" x="25" y="'+(y(v)+4)+'">'+v+'</text>';
 }
 svg+='<line x1="'+x(step)+'" x2="'+x(step)+'" y1="5" y2="'+(h-22)+'" stroke="#819daa" stroke-dasharray="3 3"/>';
 for(const p of ['updated','forecast']){
   const pts=m[p].map((v,i)=>x(i)+','+y(v)).join(' ');
   svg+='<polyline data-path="'+p+'" fill="none" points="'+pts+'" stroke="'+color(p)+'" stroke-width="'+(p===lane?3:2)+'" '+(p==='forecast'?'stroke-dasharray="6 5"':'')+'/>';
 }
 m[lane].forEach((v,i)=>{
   svg+='<circle data-visit="'+i+'" data-score="'+fmt(v)+'" cx="'+x(i)+'" cy="'+y(v)+'" r="'+(i===step?5.6:3.5)+'" fill="'+color(lane)+'" stroke="white" stroke-width="1.5"/>';
   svg+='<text x="'+x(i)+'" y="'+(h-6)+'" text-anchor="middle">'+(i?months[i]+' mo':'Op')+'</text>';
   const width=(w-54)/4;
   svg+='<rect data-hit="'+i+'" x="'+(x(i)-width/2)+'" width="'+width+'" height="'+h+'" fill="transparent"><title>'+visit(i)+' · Updated '+fmt(m.updated[i])+' · Forecast '+fmt(m.forecast[i])+'</title></rect>';
 });
 host.innerHTML=svg+'</svg>';
}
function explanation(){
 const exp=picked().explanation,host=$('bars');host.replaceChildren();
 txt('xkind',demo?'Example data':'Linear SHAP · surgery');
 if(!exp){
   txt('xnote','The public cases use invented scores to demonstrate the controls. Real gene contributions are available only in the private V3 viewer.');
   return;
 }
 const max=Math.max(1e-9,...exp.features.map(f=>Math.abs(f.phi)));
 for(const f of exp.features){
   const row=document.createElement('div');row.className='feature';
   row.innerHTML='<span></span><div><i></i></div><b></b>';
   row.firstChild.textContent=f.name;
   row.lastChild.textContent=(f.phi>0?'+':'')+f.phi.toFixed(3);
   Object.assign(row.querySelector('i').style,{width:49*Math.abs(f.phi)/max+'%', [f.phi>0?'left':'right']:'50%',background:f.phi>0?'#c45632':'#0d8884'});
   host.append(row);
 }
 txt('xnote','Base log-odds '+exp.base.toFixed(3)+'. Orange terms raise the surgery score and teal terms lower it. These contributions explain the baseline only.');
}
function rows(){
 $('rows').innerHTML=months.map((_,i)=>'<tr data-row="'+i+'" tabindex="0" class="'+(i===step?'active':'')+'"><td>'+visit(i)+'</td><td>'+fmt(picked().updated[i])+'</td><td>'+fmt(picked().forecast[i])+'</td><td>'+change(picked()[lane],i)+'</td></tr>').join('');
}
function redraw(){
 if(!active)return;
 const score=current();
 for(const id of ['mixed','clinical','updated','forecast'])$(id).setAttribute('aria-pressed',String(id===model||id===lane));
 steps.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===step)));
 txt('caseName',active.id);txt('visit',visit(step));txt('source',source(step));
 txt('caseInfo',(demo?'Illustrative case':active.split==='test'?'Test case':'Training case')+' · '+(active.sample?'6 mo biopsy':'No 6 mo biopsy'));
 txt('score',fmt(score));$('score').style.color=lane==='updated'?'#006f70':'#a34918';
 txt('chosen',pathNames[lane]+' score');txt('delta',change(picked()[lane],step));txt('initial',fmt(picked().updated[0]));
 txt('meaning',meaning());txt('solid',pathNames[lane]);txt('dots',pathNames[other()]);
 txt('gutValue',fmt(score));txt('ringValue',fmt(score));
 chart();rows();
 if(gut)gut.update(score,step*6);
 if(timeline)timeline.update(picked()[lane],picked()[other()],step);
 sync();
}
function stop(){
 if(clock!==null){clearInterval(clock);clock=null;$('play').innerHTML=playIcon}
}
const playIcon=$('play').innerHTML;
function jump(i){stop();step=i;redraw()}
function sortList(){
 const list=index.slice(),order=$('sort').value;
 if(order==='high'||order==='low')list.sort((a,b)=>(b.risk-a.risk)*(order==='high'?1:-1));
 if(order==='test')list.sort((a,b)=>Number(b.split==='test')-Number(a.split==='test'));
 if(order==='sample')list.sort((a,b)=>Number(b.sample)-Number(a.sample));
 $('patient').replaceChildren(...list.map(p=>new Option(p.id,p.id)));
}
// The server authorizes each request. Only this tab holds the short-lived session.
let session='',deadline=0,expiry=null,login=null,pending=null,signedOut=false;
const access=$('access'),code=$('accessCode');
function post(route,token,body,options){
 return fetch(STUDY_ORIGIN+'/v1/'+route,{
   method:'POST',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',
   headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},
   body:JSON.stringify(body),...options
 });
}
function endSession(){
 if(!session)return;
 post('logout',session,{},{keepalive:true}).catch(()=>{});
 signedOut=true;session='';active=null;index=[];++seq;
 clearTimeout(expiry);pending?.abort();stop();
 document.body.replaceChildren();
}
function signOut(expired=false){
 endSession();
 if(expired===true)history.replaceState(null,'',location.pathname+'#sign-in');
 location.reload();
}
function cancelLogin(){
 login?.abort();login=null;code.value='';
 code.disabled=$('accessSubmit').disabled=false;
}
function showAccessNote(message,error=false){
 txt('accessStatus',message);$('accessStatus').classList.toggle('error',error);
}
function validateSession(reply){
 const items=reply.index;
 return typeof reply.token==='string'&&reply.token.length>0&&
   Number.isFinite(reply.expires_in)&&reply.expires_in>0&&
   Array.isArray(items)&&items.length===196&&new Set(items.map(p=>p.id)).size===items.length&&
   items.every(p=>typeof p.id==='string'&&p.id&&['train','test'].includes(p.split)&&
     typeof p.sample==='boolean'&&Number.isFinite(p.risk));
}
function openStudy(reply){
 session=reply.token;index=reply.index;demo=false;
 const duration=Math.min(reply.expires_in,1800)*1000;
 deadline=Date.now()+duration;expiry=setTimeout(()=>signOut(true),duration);
 access.close();$('privateBtn').hidden=true;$('logout').hidden=false;
 $('sort').add(new Option('Test cases first','test'),3);$('sort').value='id';
 model='mixed';lane='updated';step=1;
 showMode();
 sortList();
 selectCase((index.find(item=>item.split==='test'&&item.sample)||index[0]).id);
}
$('privateBtn').hidden=!(demo&&canOpenStudy);
$('privateBtn').onclick=()=>{
 stop();showAccessNote('Sessions last up to 30 minutes. After inactivity, you may need to enter the code again. Sign out when you finish.');
 access.showModal();code.focus();
};
$('accessClose').onclick=()=>access.close();
access.onclose=cancelLogin;
$('logout').onclick=()=>signOut();
if(demo&&canOpenStudy&&location.hash==='#sign-in'){
 history.replaceState(null,'',location.pathname);
 $('privateBtn').click();
 showAccessNote('Your session ended. Enter your code to reopen the private study. The examples behind this window are fictional.');
}
$('accessForm').onsubmit=async e=>{
 e.preventDefault();
 if(login||!access.open||!demo||!canOpenStudy)return;
 if(!/^[A-Za-z0-9_-]{43}$/.test(code.value.trim())){
   showAccessNote('Paste the complete 43-character code supplied by your study team.',true);
   code.focus();code.select();return;
 }
 const request=login=new AbortController();
 const timer=setTimeout(()=>request.abort(),90000);
 code.disabled=$('accessSubmit').disabled=true;
 showAccessNote('Connecting to the study server… The first visit after a break can take about a minute.');
 try{
   const response=post('session',code.value.trim(),{},{signal:request.signal});
   code.value='';
   const r=await response;
   if(login!==request||!access.open)return;
   if(r.status===401||r.status===403)return showAccessNote('Access denied. Check the code with your study team and try again.',true);
   if(r.status===429)return showAccessNote('Too many attempts. Please wait a few minutes and try again.',true);
   if(!r.ok)throw Error();
   const reply=await r.json();
   if(login!==request||!access.open)return;
   if(!validateSession(reply))throw Error();
   openStudy(reply);
 }catch{
   if(login===request)showAccessNote('The study server is unavailable. Wait a minute, then enter your code again.',true);
 }finally{
   clearTimeout(timer);
   if(login===request){cancelLogin();if(access.open)code.focus()}
 }
};
window.addEventListener('pagehide',()=>{cancelLogin();endSession()});
window.addEventListener('pageshow',()=>{if(signedOut)location.reload()});
document.addEventListener('visibilitychange',()=>{if(session&&Date.now()>=deadline)signOut(true)});
function validCase(row,id){
 if(!row||row.id!==id||typeof row.sample!=='boolean')return false;
 return ['mixed','clinical'].every(k=>{
    const m=row.models[k];
    if(m.updated[0]!==m.forecast[0])return false;
    return [m.updated,m.forecast].every(a=>a.length===5&&a.every((n,i)=>Number.isFinite(n)&&n>=0&&n<=1&&
      (row.sample||m.forecast[i]===m.updated[i])&&(k!=='clinical'||n===m.updated[0])));
 });
}
async function selectCase(id){
 stop(); const request=++seq;active=null;
 $('root').dataset.ready='no';$('save').disabled=true;$('patient').value=id;
 try{
   let row;
   if(session||live){
     $('work').hidden=true;$('notice').hidden=false;txt('notice','Running both V3 models…');txt('caseInfo','');
     if(session){
       if(Date.now()>=deadline)return signOut(true);
       pending?.abort();
       const controller=pending=new AbortController();
       const timer=setTimeout(()=>controller.abort(),90000);
       try{
         const r=await post('case',session,{id},{signal:controller.signal});
         if(request!==seq)return;
         if(r.status===401||r.status===403)return signOut(true);
         if(!r.ok)throw Error();
         row=await r.json();
         const info=index.find(p=>p.id===id);
         if(!info||row.split!==info.split||row.sample!==info.sample)throw Error();
       }finally{
         clearTimeout(timer);if(pending===controller)pending=null;
       }
     }else{
       const i=index.findIndex(a=>a.id===id),r=await fetch('case?i='+i,{cache:'no-store'});
       if(!r.ok)throw Error('Run failed');row=await r.json();
     }
   }else row=byId.get(id);
   if(request!==seq)return;
   if(!validCase(row,id))throw Error('Invalid result');
   active=row;$('notice').hidden=true;$('work').hidden=false;
   if(!initialized){mount();initialized=true}
   explanation();redraw();$('save').disabled=!gut;$('root').dataset.ready='yes';
 }catch(e){
   if(request!==seq)return;active=null;$('work').hidden=true;$('notice').hidden=false;
   txt('notice',session?'Unable to verify this result. Please wait a moment, then select Run model to retry.':'Unable to verify this case. Check the model files and V3 exports, then retry.');$('root').dataset.ready='error';
 }
}
function move(d){
 const s=$('patient');s.selectedIndex=(s.selectedIndex+d+s.length)%s.length;selectCase(s.value)
}
$('patient').onchange=e=>selectCase(e.target.value);
$('prev').onclick=()=>move(-1);$('next').onclick=()=>move(1);
$('sort').onchange=()=>{sortList();selectCase($('patient').value)};
$('run').onclick=()=>selectCase($('patient').value);
for(const id of ['mixed','clinical'])$(id).onclick=()=>{stop();model=id;if(active){explanation();redraw()}};
for(const id of ['updated','forecast'])$(id).onclick=()=>{stop();lane=id;redraw()};
steps.forEach((b,i)=>b.onclick=()=>jump(i));
$('chart').onclick=e=>{if(e.target.hasAttribute('data-hit'))jump(+e.target.dataset.hit)};
$('rows').onclick=e=>{const tr=e.target.closest('tr');if(tr)jump(+tr.dataset.row)};
$('rows').onkeydown=e=>{if(e.key==='Enter')jump(+e.target.dataset.row)};
$('play').onclick=()=>{
 if(clock!==null){stop();return}
 if(step===4)jump(0);
 txt('play','Pause');clock=setInterval(()=>{step++;redraw();if(step===4)stop()},1750)
};
$('focus').onclick=()=>gut?.focus();$('reset').onclick=()=>gut?.reset();$('home').onclick=()=>timeline?.home();
const card=document.querySelector('.anatomy');
$('expand').onclick=()=>{
 const big=card.classList.toggle('big');$('expand').setAttribute('aria-label',big?'Exit expanded view':'Expand anatomy');
 $('expand').setAttribute('aria-pressed',String(big));gut?.resize();
};
$('studyBtn').onclick=()=>{stop();$('study').showModal()};$('close').onclick=()=>$('study').close();
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&card.classList.contains('big'))$('expand').click();
 if(!active||$('study').open||access.open||e.target.tagName==='SELECT')return;
 if(e.key==='ArrowLeft'||e.key==='ArrowRight')jump(Math.max(0,Math.min(4,step+(e.key==='ArrowLeft'?-1:1))));
});
function saveFigure(){
 if(!gut||!active)return;
 stop();
 const image=document.createElement('canvas');image.width=1460;image.height=910;const ctx=image.getContext('2d');
 ctx.fillStyle='white';ctx.fillRect(0,0,1460,910);ctx.fillStyle='#14354a';ctx.font='bold 34px Arial';
 ctx.fillText('CrohnTwin V3    /    '+(demo?'Synthetic example':'Private research figure'),45,56);
 ctx.font='24px Arial';
 ctx.fillText((model==='mixed'?'Clinical + genes':'Clinical only')+'    ·    '+visit(step)+'    ·    '+pathNames[lane]+'    ·    '+source(step)+'    ·    Score '+fmt(current()),45,109);
 function frame(c,x,y,w,h){const s=Math.min(w/c.width,h/c.height);ctx.drawImage(c,x+(w-c.width*s)/2,y+(h-c.height*s)/2,c.width*s,c.height*s)}
 frame($('gut').querySelector('canvas'),15,140,725,600);
 if(timeline)frame($('gl'),755,132,660,300);
 ctx.fillStyle='#0a625f';ctx.font='bold 22px Arial';ctx.fillText('Visit',790,470);ctx.fillText('Updated',1015,470);ctx.fillText('Forecast',1220,470);
 months.forEach((_,i)=>{
   ctx.fillStyle=step===i?'#0a625f':'#1c3e50';ctx.font=(step===i?'bold ':'')+'22px Arial';const y=517+47*i;
   ctx.fillText(visit(i),790,y);ctx.fillText(fmt(picked().updated[i]),1015,y);ctx.fillText(fmt(picked().forecast[i]),1220,y);
 });
 ctx.fillStyle='#344e60';ctx.font='20px Arial';
 ctx.fillText('Schematic anatomy. Color intensity follows the model score. The highlighted location is fixed.',45,791);
 ctx.fillText(meaning(),45,828);ctx.fillText('Research use only. This figure does not show a patient scan or establish a diagnosis.',45,865);
 const a=document.createElement('a');a.download='CrohnTwin_'+model+'_'+lane+'_M'+months[step]+'.png';a.href=image.toDataURL('image/png');a.click()
}
$('save').onclick=()=>{requestAnimationFrame(()=>requestAnimationFrame(saveFigure))};
let initialized=false;
function showMode(){
 const running=live||!!session;
 txt('mode',demo?'Synthetic demo':running?'Private · live V3':'Private · V3 replay');
 $('mode').classList.toggle('example',demo);
 txt('origin',session?'The study server runs both fitted V3 models in Python using compact projections of the study inputs. Select Run model to repeat the calculation for the current case.':demo?'The public demonstration uses fictional scores. It does not contain patient records or run a model.':live?'Python runs both estimators on case selection. The mixed trajectories must agree with both archived exports before display.':'This file contains scores from a completed V3 run and baseline explanations. It does not rerun Python. Keep this file private.');
 txt('foot',demo?'Illustrative scores only. The study metrics are reported separately.':(running?'Live Python inference':'Saved Python outputs')+' · '+index.length+' cases · Keep private');
 $('run').hidden=!running;
}
showMode();
$('sort').title='Baseline ordering uses the mixed model at surgery';
if(demo)$('sort').querySelector('[value="test"]').remove();
sortList();selectCase(data.start||index[0].id);
new ResizeObserver(()=>{if(active){chart();timeline?.home();sync()}}).observe($('chart'));
})();
