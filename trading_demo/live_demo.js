const $ = id => document.getElementById(id);
const state = {lang:'en', dates:[], decision:null, context:null, factors:null, requestId:0};
const t = key => localText(...copy[key]);
const num = (x,d=1) => Number(x).toLocaleString(state.lang==='zh'?'zh-CN':'en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const escapeHtml = x => String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function getJSON(path) {
  if (window.roadshowRequest) return window.roadshowRequest(path);
  const response = await fetch(path, {cache: 'no-store'});
  const data = await response.json();
  if (!response.ok) throw Error(data.error || response.statusText);
  return data;
}

const copy = {
  navEvidence:['Market evidence','市场依据'],live:['Historical replay','历史市场回放'],
  date:['Decision date','决策日'],delivery:['Delivery date','交割日'],
  avgRatio:['Average day-ahead share','平均提前采购比例'],avgCost:['Daily average cost','日均预期成本'],
  sevenForecast:['Seven-day price forecast','七日电价预测'],
  daPrice:['Day-ahead (¥/MWh)','日前预测价（元/MWh）'],rtPrice:['Real-time estimate (¥/MWh)','实时估价（元/MWh）'],
  downside:['CVaR 95 (¥)','高成本情景均值（元）'],
  replayNote:['This next-day comparison is separate from the seven-day purchase plan.','此处是独立的次日预测实验。采购方案仍使用原七日预测。'],
  readOnly:['Read-only access','只读查询'], permissions:['Order approval','交易审批'],
  privacy:['A company can read forecasts and plans without sharing private transaction records.','企业可以查询预测和方案，内部成交记录留在自己的系统中。'],
  execution:['Buyers approve and place orders in their own system. This desk cannot submit orders.','采购员在企业系统中审批和下单。工作台不提交交易。'],
  balanced:['Balanced','均衡'],aggressive:['Cost focused','偏重成本'],conservative:['Conservative','保守'],
  loading:['Calculating the plan…','正在计算方案…'],ahead:['Day-ahead','日前采购'],spot:['Real-time','实时结算'],
  noSources:['No dated sources available.','当天没有可核查的来源。'],noSignals:['No markets selected.','当天没有入选的商品。'],
  undo:['Restore inputs','恢复上次参数'],
  home:['Overview','概览'], review:['Delivery review','交割复盘'], enter:['Open desk','进入工作台'],
  brand:['Guangdong Power Desk','广东购电决策台'], navDesk:['Purchase plan','采购方案'],
  projectLead:['AI & Data-Driven','人工智能与数据驱动的'],
  projectFocus:['Financial Derivatives Pricing,','金融衍生品定价、'],
  projectScope:[' Visualization and Risk Management Platform','可视化与风险管理平台'],
  projectDesk:['A Guangdong Electricity Purchasing Decision Desk','广东市场购电决策工作台'],
  tour:['Guided demo','跟随案例演示'], planOwn:['Build a plan','自主测算'], simulation:['Bill simulation','账单模拟'],
  days:['Seven-day forecast','七日预测'], markets:['25 commodity markets','25 种商品行情'],
  exploreCases:['Explore cases','探索案例'],history:['Guangdong market archive','广东电力市场历史回放'],
  caseTitle:['Historical purchasing scenarios','购电决策案例'],
  deskTitle:['Seven-day purchase plan','七日采购方案'], changeCase:['Browse cases','切换案例'],
  weeklyPlan:['View schedule ↓','逐日明细 ↓'],schedule:['Daily schedule','逐日采购明细'],
  estimate:['Simulation','模拟'],expectedCost:['Expected bill (¥)','预计账单（元）'],
  advance:['Day-ahead share','提前采购比例'],tail:['High-cost average','高成本情景均值'],
  tailHelp:['Average bill in the most expensive 5% of scenarios (CVaR 95). It is not a spending cap.','取模拟中账单最高的 5% 情景求平均，即 CVaR 95。实际账单可能更高。'],
  seeEvidence:['Inspect market evidence','查看市场依据'],backPlan:['Back to plan','返回方案'],
  evidenceTitle:['Market evidence','市场依据'],retry:['Retry','重试'],exit:['Exit demo','退出演示'],
  boundary:['Simulated estimates based on archived forecasts. Buyers review the plan and execute orders separately.','按历史预测与所填参数模拟。采购员审核方案后，在企业系统中执行交易。'],
  dirty:['Inputs changed. Recalculate to see the updated plan.','参数已修改，请重新计算方案。'],
  pending:['Loading the archive…','正在读取历史案例…'],
  noReview:['No settled comparison is available for this date.','该日期暂无交割对照记录。'],
  run:['Calculate plan','计算方案'],
  pause:['Pause animation','暂停动画'], play:['Resume animation','播放动画'],
  mcpIntro:['Use the dashboard or request the same results from enterprise software.','采购员在工作台上看方案，企业软件也可以直接读取同一份结果。'],
  mcpTitle:['Connect to the purchasing desk','对接企业系统'],
  navMcp:['Integration','系统接入'],
  mcpNote:['The demo exposes read-only HTTP endpoints. An MCP client can request the same data through the local MCP service.','以下为只读 HTTP 接口。企业也可通过本地 MCP 服务查询相同数据。'],
  daPoint:['Day-ahead price','日前预测价'],rtPoint:['Real-time estimate','实时估价'],
  risk:['Risk preference','风险偏好'],penalty:['Deviation fee (¥/MWh)','偏差费率（元/MWh）'],
  demand:['Daily demand (MWh)','每日用电量（MWh）'],band:['80% interval','80% 预测区间']
};
const examples = [
  {date:'2026-09-15',topic:'sources',title:['Which markets should I follow?','25 种行情，先看哪些？'],
    intro:['See why crude oil made the shortlist and trace its source.','从原油的评分出发，核对行情和当时能看到的来源。']},
  {date:'2026-04-14',topic:'risk',title:['When does a price alert trigger?','什么情况下要警惕高电价？'],
    intro:['Compare the alert thresholds with 60 similar days.','用 60 个历史相似日，判断高电价和大价差风险。']},
  {date:'2026-03-06',topic:'procurement',title:['Did the buying plan change?','筛选改变了采购比例吗？'],
    intro:['Compare the simulated bills after delivery.','回到交割日，核对两套方案的申报比例与模拟费用。']}
];
const steps = [
  ['desk',null,['Check demand and calculate the plan','确认用电量与七日预算'],['See shortlist','查看筛选']],
  ['evidence','ranking',['How 25 markets became three','从 25 种商品中选出 3 种'],['Verify oil quote','核对原油']],
  ['evidence','sources',['Check the oil quote and its date','核对报价与信息时点'],['Compare forecasts','对照预测']],
  ['evidence','forecast',['Compare the two next-day estimates','比较筛选前后的次日预测'],['Reveal actual price','揭示交割实价']],
  ['review','accuracy',['Check the forecast against delivery','用交割实价核对预测误差'],['Check bill','查看账单']],
  ['review','procurement',['Did the purchase or bill change?','检查采购比例和账单变化'],['Finish','完成演示']]
];
Object.assign(state,{page:'home',day:0,step:-1,example:0,busy:false,dirty:false,error:null});
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const money = val => '¥'+num(val,2);
const dateLabel = s => localText(new Date(s+'T00:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric'}),
  Number(s.slice(5,7))+'月'+Number(s.slice(8))+'日');
function updateCopy() {
  document.documentElement.lang=state.lang==='zh'?'zh-CN':'en';
  document.querySelectorAll('[data-i18n]').forEach(n=>n.textContent=t(n.dataset.i18n));
  $('language').textContent=localText('中文','EN');
  for (const op of $('risk').options) op.textContent=t(op.value);
  $('motion').title=$('motion').ariaLabel=t($('motion').ariaPressed==='true'?'play':'pause');
}
function updateNav() {
  for(const btn of document.querySelectorAll('.nav')){
    if(btn.dataset.page===state.page)btn.setAttribute('aria-current','page');
    else btn.removeAttribute('aria-current');
  }
  $('evidence-title').textContent=t(state.page==='review'?'review':'evidenceTitle');
  const here=state.page==='review'?'evidence':state.page;
  for(const page of document.querySelectorAll('main > .page')) page.classList.toggle('active',page.id===here);
  document.body.dataset.page=state.page;
  document.title=state.page==='home'
    ? t('projectLead')+localText(' ','')+t('projectFocus')+t('projectScope')
    : t({desk:'navDesk',mcp:'navMcp',evidence:'navEvidence',review:'review'}[state.page])+' · '+t('brand');
}
function writeRoute(push=false) {
  const url=new URL(location.href),q=url.searchParams;
  q.set('lang',state.lang);
  q.set('page',state.page);
  const origin=$('origin').value;
  if(origin)q.set('origin',origin);
  if(['review','evidence'].includes(state.page)) q.set('topic',explorer.planned||explorer.active);
  else q.delete('topic');
  if(q.get('topic')==='sources' && (state.plannedSymbol||screeningView.symbol))
    q.set('symbol',state.plannedSymbol||screeningView.symbol);
  else q.delete('symbol');
  if(state.step>=0)q.set('step',state.step); else q.delete('step');
  if(state.decision && !state.dirty && !state.busy && !state.error){
    q.set('demand',state.decision.demand_mwh_per_day);
    q.set('risk',state.decision.risk_preference);
    q.set('penalty',state.decision.penalty_rate_cny_per_mwh);
  }
  if(url.href!==location.href)history[push?'pushState':'replaceState'](null,'',url);
}
function focusTop(){
  window.scrollTo(0,0);
  document.querySelector('.page.active h1')?.focus({preventScroll:true});
}
function navigate(page,topic=null,{push=true,inTour=false}={}) {
  if(!inTour)state.step=-1;
  if(topic!=='sources')state.plannedSymbol=null;
  if(!['home','desk','evidence','review','mcp'].includes(page))page='home';
  if(!questions.has(topic))topic=page==='review'?'accuracy':'ranking';
  if(page==='evidence'&&questions.get(topic).phase==='after')page='review';
  if(page==='review'&&questions.get(topic).phase!=='after')topic='accuracy';
  if(state.dirty&&['review','evidence'].includes(page)&&$('origin').value!==state.context?.origin_date){
    navigate('desk');$('plan-inputs').reportValidity();return;
  }
  const previous=state.page;
  state.page=page;
  stopRanking(); invalidateExplorer();
  if(page==='evidence'||page==='review') {
    explorer.active=topic;
    planExplorerTopic(topic);
  } else planExplorerTopic(null);
  updateNav();
  if(page==='desk'&&state.decision&&!state.busy&&!state.dirty&&!state.error) renderDecision();
  if((page==='evidence'||page==='review')&&state.context&&!state.busy&&!state.error)renderContext();
  if(page==='home')buildCases();
  if(page==='mcp')renderInterface();
  if(previous!==page) showMotion(document.querySelector('.page.active'));
  syncStatus(); writeRoute(push); focusTop();
}
function showMotion(el) {
  if(el&&!reduced.matches)el.animate([{opacity:0.35,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:260,easing:'ease-out'});
}
function drawChart(rows) {
  const w=660,h=225;
  const values=rows.flatMap(r=>[r.pred_da_p10,r.pred_da_p90,r.pred_rt_p50,r.pred_da_p50]);
  const lo=Math.floor(Math.min(...values)/10)*10,hi=Math.ceil(Math.max(...values)/10)*10+1;
  const x=i=>55+i*(w-82)/6,y=v=>16+(hi-v)/(hi-lo)*(h-35);
  const line=k=>rows.map((r,i)=>(i?'L':'M')+x(i)+','+y(r[k])).join(' ');
  const band=line('pred_da_p90')+rows.map((_,i)=>'L'+x(6-i)+','+y(rows[6-i].pred_da_p10)).join(' ')+'Z';
  const grid=Array.from({length:5},(_,i)=>lo+i*(hi-lo)/4).map(v=>
    `<path d="M55 ${y(v)}H635" class="gridline"/><text x="41" y="${y(v)+5}" text-anchor="end">${Math.round(v)}</text>`).join('');
  $('forecast-chart').innerHTML=`<svg viewBox="0 0 660 225" width="100%" role="img" aria-label="${t('sevenForecast')}">
    <defs><linearGradient id="band-fill" x2="0" y2="1"><stop stop-color="#e4bf76" stop-opacity=".44"/><stop offset="1" stop-color="#efca83" stop-opacity=".08"/></linearGradient></defs>
    ${grid}<path d="${band}" fill="url(#band-fill)"/><path d="${line('pred_rt_p50')}" class="curve rt"/>
    <path d="${line('pred_da_p50')}" pathLength="1" class="curve da"/>
    ${rows.map((r,i)=>`<circle cx="${x(i)}" cy="${y(r.pred_da_p50)}" r="4"/>`).join('')}
    <g id="cursor"><path d="M0 8V214"/><circle id="spot" r="6.5"/></g></svg>`;
  $('day-ticks').replaceChildren(...rows.map((r,i)=>{
    const button=textNode('button',r.target_date.slice(5).replace('-','/'));
    button.onclick=()=>{
      pickDay(i);
      if(matchMedia('(max-width:860px)').matches)document.querySelector('.bill').scrollIntoView({block:'start'});
    };
    return button;
  }));
  $('forecast-chart').onclick=event=>{
    const rect=$('forecast-chart').getBoundingClientRect();
    pickDay(Math.max(0,Math.min(6,Math.round(((event.clientX-rect.left)*w/rect.width-55)*6/(w-82)))));
  };
  state.point=idx=>{ $('cursor').style.transform='translateX('+x(idx)+'px)';$('spot').style.transform='translateY('+y(rows[idx].pred_da_p50)+'px)';};
}
function pickDay(i) {
  const {daily_schedule:rows,demand_mwh_per_day:demand}=state.decision;
  const r=rows[i],ratio=r.recommended_da_ratio;
  state.day=i;state.point(i);
  $('delivery-day').textContent=dateLabel(r.target_date)+localText(' plan','采购方案');
  $('cost').textContent=money(r.recommended_expected_cost);
  $('tail').textContent=money(r.recommended_cvar_95);
  $('tomorrow-ratio').textContent=num(100*ratio,0)+'%';
  $('ratio-bar').firstElementChild.style.width=(100*ratio)+'%';
  $('ahead-volume').textContent=t('ahead')+' '+num(demand*ratio,2)+' MWh';
  $('spot-volume').textContent=t('spot')+' '+num(demand*(1-ratio),2)+' MWh';
  $('day-quote').textContent=localText('Day-ahead ','日前 ')+num(r.pred_da_p50,2)+'  /  '+localText('Real-time ','实时 ')+num(r.pred_rt_p50,2)+'  ·  '+t('band')+' '+num(r.pred_da_p10,2)+' – '+num(r.pred_da_p90,2)+localText(' CNY/MWh',' 元/MWh');
  Array.from($('day-ticks').children).forEach((node,k)=>node.setAttribute('aria-pressed',String(k===i)));
  Array.from($('schedule').rows).forEach((node,k)=>node.classList.toggle('selected',k===i));
  const previous=state.previous;
  $('change-copy').parentElement.hidden=!previous;
  if(previous){
    const before=previous.daily_schedule[i].recommended_expected_cost;
    const diff=r.recommended_expected_cost-before;
    const change=(diff>0?'+':diff<0?'−':'')+money(Math.abs(diff));
    $('change-copy').textContent=localText(
      dateLabel(r.target_date)+' · Previous estimate '+money(before)+' → '+money(r.recommended_expected_cost)+' ('+change+')',
      dateLabel(r.target_date)+'预计账单　上次 '+money(before)+' → 本次 '+money(r.recommended_expected_cost)+'（'+change+'）');
  }
  showMotion($('cost'));
}
function renderDecision() {
  const res=state.decision,rows=res.daily_schedule;
  const avg=key=>rows.reduce((total,r)=>total+r[key],0)/rows.length;
  $('update-meta').textContent=t('live')+'　'+rows[0].target_date+' – '+rows.at(-1).target_date;
  $('weekly-totals').textContent=t('avgCost')+' '+money(avg('recommended_expected_cost'))+'　'+t('avgRatio')+' '+num(100*avg('recommended_da_ratio'),1)+'%';
  $('schedule').replaceChildren(...rows.map((r,i)=>{
    const tr=document.createElement('tr');
    const date=textNode('button',r.target_date);
    tr.insertCell().append(date);
    tr.onclick=()=>{pickDay(i);document.querySelector('.decision').scrollIntoView({block:'start'});$('day-ticks').children[i].focus({preventScroll:true});};
    [num(r.pred_da_p50,2),num(r.pred_rt_p50,2),num(r.recommended_da_ratio*100,0)+'%',num(r.recommended_expected_cost,2),num(r.recommended_cvar_95,2)].forEach(v=>tr.insertCell().textContent=v);
    return tr;
  }));
  drawChart(rows);pickDay(state.day);
}

function syncStatus() {
  const locked=state.busy||!!state.error||!state.decision;
  $('run').disabled=state.busy || !state.dates.length;
  $('status').textContent=state.busy?t('loading'):state.dirty?t('dirty'):'';
  $('status').classList.toggle('pending',state.dirty);
  $('plan-results').hidden=locked||state.dirty;
  $('plan-inputs').setAttribute('aria-busy',String(state.busy));
  if(state.dirty||locked)$('update-meta').textContent=t('live');
  $('evidence').setAttribute('aria-busy',String(state.busy));
  $('evidence').classList.toggle('request-failed',!!state.error);
  if(locked)$('evidence-date').textContent=state.error?'':t('loading');
  $('origin').disabled=$('market-date').disabled=!state.dates.length;
  $('failure').hidden=!state.error;
  $('error-text').textContent=state.error||'';
  if(state.error){
    if(state.page==='home')$('to-cases').before($('failure'));
    else document.querySelector('.page.active .intro').after($('failure'));
  }
  $('start-tour').disabled=!state.dates.length;
  $('tour').hidden=state.step<0;
  document.body.classList.toggle('in-tour',state.step>=0);
  if(state.step>=0){
    const step=steps[state.step];
    $('tour-progress').textContent=(state.step+1)+' / '+steps.length;
    $('tour-hint').textContent=translated(step[2]);
    $('tour-prev').textContent=localText('Back','上一步');
    $('tour-prev').disabled=state.step===0;
    $('tour-next').textContent=translated(step[3]);
    $('tour-next').disabled=locked||state.dirty;
  }
}

function restorePrevious(){
  const prev=state.previous;
  if(!prev)return;
  $('demand').value=prev.demand_mwh_per_day;
  $('risk').value=prev.risk_preference;
  $('penalty').value=prev.penalty_rate_cny_per_mwh;
  run(false);
}
async function run(compare=false){
  if(!$('plan-inputs').reportValidity())return;
  const id=++state.requestId, origin=$('origin').value;
  const params=new URLSearchParams({origin,demand:$('demand').value,risk:$('risk').value,penalty:$('penalty').value});
  stopRanking();invalidateExplorer();
  state.error=null;state.busy=true;state.dirty=false;
  $('market-date').value=origin; syncStatus();
  try{
    const [decision,context,factors]=await Promise.all([
      getJSON('/api/decision?'+params),getJSON('/api/context?origin='+origin),getJSON('/api/factors?origin='+origin)
    ]);
    if(id!==state.requestId)return;
    const prev=state.decision;
    const sameDay=prev?.origin_date===origin;
    const different=sameDay && ['risk_preference','demand_mwh_per_day','penalty_rate_cny_per_mwh']
      .some(k=>decision[k]!==prev[k]);
    state.previous=compare&&different ? prev : null;
    Object.assign(state,{decision,context,factors,busy:false,day:compare&&sameDay?state.day:0});
    syncStatus();renderDecision();renderContext();
    if(state.page==='mcp') renderInterface();
    writeRoute();
  }catch(error){
    if(id!==state.requestId)return;
    state.error=error.message;state.busy=false;syncStatus();
    if(state.page==='mcp')renderInterface();
  }
}
function selectOrigin(date) {
  $('origin').value=date;
  $('market-date').value=date;
  state.plannedSymbol=null;
  state.step=-1;
  if(state.page==='review'){
    state.page='evidence';
    explorer.active='ranking';
    planExplorerTopic('ranking');
    updateNav();
  }
  if(!$('plan-inputs').checkValidity())navigate('desk');
  run();
}
function preset(date) {
  $('origin').value=date;
  $('demand').value=100;$('risk').value='balanced';$('penalty').value=50;
}
function guide(index) {
  if(index>=steps.length){navigate('desk');return}
  const [page,topic]=steps[index];
  state.step=index;
  if(topic==='sources'){screeningView.symbol='SC';state.plannedSymbol='SC'}
  navigate(page,topic,{push:index===0,inTour:true});
}
function startDemo(){
  if(!state.dates.includes(examples[0].date))return;
  preset(examples[0].date);
  run();guide(0);
}
function openCase(i){
  const item=examples[i];
  if(!state.dates.includes(item.date))return;
  preset(item.date);run();
  navigate('evidence',item.topic);
}
function buildCases(){
  $('examples').replaceChildren(...examples.map((item,i)=>{
    const b=questionButton('',i===state.example,()=>{state.example=i;buildCases();$('examples').children[i].focus({preventScroll:true})});
    b.append(textNode('small',item.date),textNode('strong',translated(item.title)),textNode('span',translated(item.intro)));
    return b;
  }));
  const item=examples[state.example],panel=$('case-preview');
  const view=textNode('div','','snapshot');
  view.append(textNode('div',item.date+'　/　'+t('simulation'),'meta'));
  const header=textNode('h3',translated(item.title));view.append(header);
  const facts=document.createElement('div');facts.className='case-facts';
  view.append(facts);
  const link=textNode('button',localText('Open case','打开案例')+'　↗','primary compact');
  link.onclick=()=>openCase(state.example);
  link.disabled=!state.dates.includes(item.date);
  if(link.disabled) link.textContent=t('pending');
  view.append(link);panel.replaceChildren(view);showMotion(view);
  if(!state.dates.length)return;
  const current=state.example;
  const addBar=(name,v,pct)=>{
    const row=textNode('div','','fact');const line=textNode('div','','meter');
    line.style.setProperty('--value',Math.max(0,Math.min(100,pct))+'%');
    row.append(textNode('span',name),textNode('b',v),line);facts.append(row);
  };
  getJSON('/api/context?origin='+item.date).then(c=>{
    if(!view.isConnected)return;
    if(current===0){
      header.textContent=localText('Priority markets','优先核查的商品');
      const kept=c.candidates.filter(x=>x.selected);
      const max=Math.max(...kept.map(k=>k.score),.01);
      kept.forEach(k=>addBar(localText(k.commodity_id,k.name),fmtValue(k.score,3),100*k.score/max));
      facts.append(textNode('div',localText('Expected drop in next-day error · CNY/MWh','预计减少的次日预测误差 · 元/MWh'),'hint'));
    }else if(current===1){
      const risk=c.risk;
      header.textContent=localText('High prices on similar days','相似日中的高价频率');
      addBar(localText('High real-time price','实时高价频率'),fmtPercent(risk.rt_prob_selected),100*risk.rt_prob_selected);
      addBar(localText('Alert threshold','提醒门槛'),fmtPercent(risk.rt_alert_probability),100*risk.rt_alert_probability);
      facts.append(textNode('div',localText('60 similar days · CNY/MWh ≥ ','60 个历史相似日 · 实时均价 ≥ ')+fmtValue(risk.rt_threshold),'hint'));
    }else{
      header.textContent=localText('Next-day estimates','次日电价预测');
      const {A,D}=c.team_da_replay;
      addBar(localText('Original','原预测'),fmtValue(A),100);
      addBar(localText('Screened','筛选后'),fmtValue(D),100*D/A);
      facts.append(textNode('div',localText('Independent next-day comparison · CNY/MWh','独立次日对照 · 元/MWh'),'hint'));
      link.textContent=localText('Reveal the simulated bill','查看交割后账单')+'　↗';
    }
  }).catch(()=>{if(view.isConnected)facts.textContent=localText('Case preview unavailable','案例预览暂不可用')});
}
function showCases(){
  navigate('home');
  $('casebook').scrollIntoView({block:'start',behavior:reduced.matches?'instant':'smooth'});
}
function restoreRoute(){
  const q=new URLSearchParams(location.search);
  state.lang=q.has('lang')?(q.get('lang')==='zh'?'zh':'en'):navigator.language.startsWith('zh')?'zh':'en';
  updateCopy();
  const page=q.get('page')||(q.has('topic')?'evidence':q.has('origin')?'desk':'home');
  state.plannedSymbol=q.get('symbol');
  preset(state.dates.includes(q.get('origin'))?q.get('origin'):state.defaultDate);
  if(['balanced','conservative','aggressive'].includes(q.get('risk')))$('risk').value=q.get('risk');
  for(const key of ['demand','penalty']){
    if(q.has(key)){
      $(key).value=q.get(key);
      if(!$(key).checkValidity())$(key).value=key==='demand'?100:50;
    }
  }
  const step=Number(q.get('step'));
  const touring=q.has('step')&&steps[step]&&steps[step][0]===page&&$('origin').value===examples[0].date;
  if(touring)state.step=step;
  run();navigate(page,touring?steps[step][1]:q.get('topic'),{push:false,inTour:touring});
}
async function loadDates(){
  state.busy=true;state.error=null;syncStatus();
  try{
    const data=await getJSON('/api/dates');
    state.dates=data.dates;state.defaultDate=data.default;
    for(const key of ['origin','market-date'])$(key).replaceChildren(...[...state.dates].reverse().map(d=>new Option(d,d)));
    restoreRoute();
  }catch(error){
    state.busy=false;state.error=error.message;syncStatus();
  }
}
function renderInterface(){
  const box=$('routes'),d=state.decision;
  const active=d && !state.busy && !state.dirty && !state.error;
  const actions=['/api/dates','/api/context?origin='+$('origin').value,'/api/forecast-study'];
  if(active){
    const path='/api/decision?'+new URLSearchParams({origin:d.origin_date,demand:d.demand_mwh_per_day,risk:d.risk_preference,penalty:d.penalty_rate_cny_per_mwh});
    const panel=document.createElement('details');
    panel.open=true;
    panel.append(textNode('summary',localText('Inspect current plan','查看当前方案的数据')));
    panel.append(textNode('div','GET '+path,'endpoint'));
    const r=d.daily_schedule[0];
    const sample={origin_date:d.origin_date,demand_mwh_per_day:d.demand_mwh_per_day,target_date:r.target_date,
      recommended_da_ratio:r.recommended_da_ratio,recommended_expected_cost:r.recommended_expected_cost};
    panel.append(textNode('div',localText('First delivery day · selected fields','首个交割日 · 部分返回字段'),'meta'));
    panel.append(textNode('pre',JSON.stringify(sample,null,2)));
    box.replaceChildren(panel);
  }else box.replaceChildren(textNode('p',state.error?'':state.dirty?t('dirty'):t('loading'),'hint'));
  box.append(...actions.map(path=>textNode('div','GET '+path,'endpoint')));
}
function init(){
  const q=new URLSearchParams(location.search);
  state.lang=q.has('lang')?(q.get('lang')==='zh'?'zh':'en'):navigator.language.startsWith('zh')?'zh':'en';
  updateCopy();
  state.page=['home','desk','evidence','review','mcp'].includes(q.get('page'))?q.get('page'):(q.has('origin')?'desk':'home');
  updateNav();
  document.querySelectorAll('button[data-page]').forEach(b=>b.onclick=()=>navigate(b.dataset.page));
  document.querySelector('.bill .primary').onclick=()=>state.step===0?guide(1):navigate('evidence');
  $('language').onclick=()=>{
    state.lang=state.lang==='zh'?'en':'zh';updateCopy();updateNav();syncStatus();
    if(state.decision&&!state.busy&&!state.error){
      if(!state.dirty)renderDecision();
      if(state.page==='evidence'||state.page==='review')renderContext();
    }
    if(state.page==='home')buildCases();
    if(state.page==='mcp')renderInterface();
    writeRoute();
  };
  $('restore-previous').onclick=restorePrevious;
  $('plan-inputs').onsubmit=e=>{e.preventDefault();run(true)};
  $('plan-inputs').oninput=e=>{
    if(e.target.id==='origin')return;
    state.dirty=true;state.busy=false;state.error=null;++state.requestId;
    syncStatus();
  };
  for(const k of ['origin','market-date'])$(k).onchange=e=>selectOrigin(e.target.value);
  $('schedule-link').onclick=()=>{$('week').scrollIntoView({block:'start'});$('week').querySelector('h2').focus({preventScroll:true})};
  $('start-tour').onclick=startDemo;
  $('tour-prev').onclick=()=>guide(state.step-1);
  $('tour-next').onclick=()=>guide(state.step+1);
  $('tour-close').onclick=()=>{state.step=-1;syncStatus();writeRoute()};
  $('retry').onclick=()=>state.dates.length?run():loadDates();
  $('to-cases').onclick=$('choose-case').onclick=showCases;
  window.addEventListener('keydown',e=>{if(e.key==='Escape'&&state.step>=0)$('tour-close').click()});
  window.addEventListener('popstate',()=>{if(state.dates.length)restoreRoute()});
  loadDates();
}
init();
