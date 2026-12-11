const $ = id => document.getElementById(id);
const state = {lang:'en', dates:[], decision:null, context:null, factors:null, requestId:0};
const words = {
  en:{brand:'Guangdong Electricity Purchasing Desk',navDesk:'Purchase decision',navEvidence:'Market evidence',navMcp:'MCP interface',live:'LIVE DECISION DESK',deskTitle:'Plan a week of electricity purchases',date:'Decision date',demand:'Daily demand · MWh',risk:'Risk preference',penalty:'Deviation charge · ¥/MWh',run:'Calculate plan',caseEvidence:'Oil evidence · Sep 15',caseChange:'Plan change · Mar 6',caseAlert:'Risk alert · Apr 14',meanForecast:'Next-day day-ahead price',avgRatio:'Seven-day average advance purchase',avgCost:'Seven-day daily average expected cost',sevenForecast:'Seven-day price forecast',daPoint:'Day-ahead forecast',band:'80% interval',rtPoint:'Estimated real-time price',plan:"Tomorrow's purchasing plan",planMeaning:'The advance share is bought day ahead. The remainder is exposed to real-time settlement.',boundary:'The buyer reviews and executes the trade. The desk does not submit orders.',weeklyPlan:'Seven-day purchase schedule',delivery:'Delivery',daPrice:'Day-ahead ¥/MWh',rtPrice:'Real-time estimate ¥/MWh',advance:'Advance share',expectedCost:'Expected cost ¥',downside:'CVaR-95 ¥',sourceTitle:'MARKET INTELLIGENCE',evidenceTitle:'What was known at the decision cutoff?',teamInputs:'Team inputs for this date',selected:'Selected market signals',sources:'Source records',replay:'Independent next-day comparison',replayNote:"Lutao's screening replay is a separate next-day experiment. It does not replace the published seven-day forecast above.",showAfter:'Show after-delivery review',mcpTitle:'One result, two ways to read it',mcpIntro:'The dashboard serves people. The interface serves enterprise software.',readOnly:'Read-only result interface',mcpNote:'The server reads published forecasts and available evidence, then runs the cost calculation for the selected date and inputs. It does not refresh market feeds when the page opens.',permissions:'Company-controlled execution',privacy:'A company can read the forecast and purchasing plan through the interface while keeping its own trading system and private records separate.',execution:"People approve and place orders in the company's system. This project does not place trades.",mcpBoundary:'The HTTP demo exposes the same read-only contract. MCP tooling can wrap these calls for approved clients.',balanced:'Balanced',conservative:'Conservative',aggressive:'Cost focused',loading:'Calculating forecast and plan…',ready:'Plan calculated from the selected date and inputs.',notAvailable:'No screening replay for this decision date.',noAfter:'No after-delivery result for this date.',cutoff:'Decision cutoff',eligible:'eligible signals',selectedCount:'selected',score:'score',dayAhead:'Day-ahead',realTime:'Real-time',ahead:'day-ahead',spot:'real-time',replayA:'Original forecast',replayD:'With selected signals',actual:'Actual day-ahead',errorA:'Original absolute error',errorD:'Selected absolute error',saving:'Simulated saving',published:'Published forecast',evaluated:'Evaluation date',noSources:'No source records for this date.',noSignals:'No selected signal for this date.'},
  zh:{brand:'广东电力采购决策台',navDesk:'采购决策',navEvidence:'市场依据',navMcp:'MCP 接口',live:'实时决策台',deskTitle:'制定未来七天购电方案',date:'决策日',demand:'每日用电量 · MWh',risk:'风险偏好',penalty:'偏差费用 · 元/MWh',run:'计算方案',caseEvidence:'原油证据 · 9月15日',caseChange:'方案变化 · 3月6日',caseAlert:'风险预警 · 4月14日',meanForecast:'次日日前预测价',avgRatio:'七日平均提前采购比例',avgCost:'七日平均每日预期成本',sevenForecast:'七日电价预测',daPoint:'日前预测价',band:'80% 区间',rtPoint:'实时价格估计',plan:'次日采购方案',planMeaning:'提前采购部分按日前价格购买，其余部分暴露于实时结算价格。',boundary:'采购人员审核并执行交易；本页面不提交订单。',weeklyPlan:'七日采购计划',delivery:'交割日',daPrice:'日前价格 元/MWh',rtPrice:'实时估价 元/MWh',advance:'提前采购比例',expectedCost:'预期成本 元',downside:'CVaR-95 元',sourceTitle:'市场信息',evidenceTitle:'决策截止时，已知哪些信息？',teamInputs:'该日期的团队输入',selected:'入选市场信号',sources:'原始来源',replay:'独立次日对照实验',replayNote:'Lutao 的筛选回放是独立的次日实验，不替代上页正式七天预测。',showAfter:'查看交割后复盘',mcpTitle:'同一结果，两种读取方式',mcpIntro:'页面供人使用，接口供企业软件读取。',readOnly:'只读结果接口',mcpNote:'服务器读取已发布预测和可用证据，并根据所选日期与参数计算成本；打开页面不会刷新市场数据。',permissions:'企业掌控交易执行',privacy:'企业可通过接口读取预测和采购方案，同时将自身交易系统和内部数据分开保存。',execution:'人员在企业系统中批准和下单，本项目不执行交易。',mcpBoundary:'HTTP 演示提供相同的只读数据规约；获批的客户端可通过 MCP 工具封装调用。',balanced:'均衡',conservative:'保守',aggressive:'偏重成本',loading:'正在计算预测与方案…',ready:'已按所选决策日和参数计算。',notAvailable:'该决策日没有筛选回放。',noAfter:'该日期暂无交割后结果。',cutoff:'决策截止',eligible:'个合格信号',selectedCount:'个入选',score:'评分',dayAhead:'日前',realTime:'实时',ahead:'日前采购',spot:'实时结算',replayA:'原预测',replayD:'加入筛选信号',actual:'实际日前价格',errorA:'原预测绝对误差',errorD:'筛选后绝对误差',saving:'模拟节省',published:'已发布预测',evaluated:'评估日期',noSources:'该日期没有来源记录。',noSignals:'该日期没有入选信号。'}
};
Object.assign(words.en, {rankingTitle:'Which market signals deserve attention?',evidenceDetail:'Inspect a selected commodity',replay:'Next-day forecast comparison · CNY/MWh'});
Object.assign(words.zh, {live:'历史市场回放',rankingTitle:'当天优先看哪些商品？',evidenceDetail:'核查入选商品',replay:'次日预测对照 · 元/MWh'});
const t = key => words[state.lang][key] || key;
const num = (x,d=1) => Number(x).toLocaleString(state.lang==='zh'?'zh-CN':'en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const escapeHtml = x => String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function getJSON(path) {
  if (window.roadshowRequest) return window.roadshowRequest(path);
  const response = await fetch(path, {cache: 'no-store'});
  const data = await response.json();
  if (!response.ok) throw Error(data.error || response.statusText);
  return data;
}
function setLanguage(lang){state.lang=lang;document.documentElement.lang=lang;document.querySelectorAll('[data-i18n]').forEach(el=>{el.textContent=t(el.dataset.i18n)});$('language').textContent=lang==='en'?'中文':'English';$('risk').options[0].text=t('balanced');$('risk').options[1].text=t('conservative');$('risk').options[2].text=t('aggressive');renderDecision();renderContext();renderTeamInputs()}
function showPage(page){if(page!=='evidence')stopRanking();document.querySelectorAll('.page').forEach(el=>el.classList.toggle('active',el.id===page));document.querySelectorAll('.nav').forEach(el=>el.classList.toggle('active',el.dataset.page===page));}
function linePath(vals,min,max,w,h,x0=45,y0=18){return vals.map((v,i)=>`${i?'L':'M'}${x0+(w-80)*i/Math.max(1,vals.length-1)},${y0+(h-54)*(max-v)/(max-min)}`).join(' ')}
function drawChart(rows){const w=760,h=280,all=rows.flatMap(x=>[x.pred_da_p10,x.pred_da_p90,x.pred_rt_p50]),min=Math.floor(Math.min(...all)/25)*25,max=Math.ceil(Math.max(...all)/25)*25+1;const x=i=>45+(w-80)*i/6,y=v=>18+(h-54)*(max-v)/(max-min);const upper=rows.map((r,i)=>`${i?'L':'M'}${x(i)},${y(r.pred_da_p90)}`).join(' '),lower=rows.map((r,i)=>`L${x(6-i)},${y(rows[6-i].pred_da_p10)}`).join(' ');let grid='';for(let k=0;k<4;k++){let val=min+(max-min)*k/3,yy=y(val);grid+=`<line x1="45" y1="${yy}" x2="725" y2="${yy}" stroke="#e1e7e0"/><text x="37" y="${yy+4}" text-anchor="end" fill="#53635c" font-size="13">${Math.round(val)}</text>`}rows.forEach((r,i)=>grid+=`<text x="${x(i)}" y="270" text-anchor="middle" fill="#53635c" font-size="13">${r.target_date.slice(5)}</text>`);$('forecast-chart').innerHTML=`<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" width="100%" height="100%" role="img" aria-label="Seven-day forecast and 80 percent interval">${grid}<path d="${upper} ${lower} Z" fill="#ead9ad" opacity=".65"/><path d="${linePath(rows.map(r=>r.pred_da_p50),min,max,w,h)}" fill="none" stroke="#173d32" stroke-width="3"/><path d="${linePath(rows.map(r=>r.pred_rt_p50),min,max,w,h)}" fill="none" stroke="#7b9a8b" stroke-width="2.5" stroke-dasharray="7 5"/>${rows.map((r,i)=>`<circle cx="${x(i)}" cy="${y(r.pred_da_p50)}" r="4" fill="#173d32"/>`).join('')}</svg>`}
function renderDecision(){const result=state.decision;if(!result)return;const rows=result.daily_schedule;const avg=(key)=>rows.reduce((s,r)=>s+Number(r[key]),0)/rows.length;const first=rows[0],demand=Number(result.demand_mwh_per_day),ratio=Number(first.recommended_da_ratio);$('next-price').textContent=num(first.pred_da_p50);$('avg-ratio').textContent=num(avg('recommended_da_ratio')*100,0);$('avg-cost').textContent=num(avg('recommended_expected_cost'),0);$('tomorrow-ratio').textContent=num(ratio*100,0)+'%';$('ratio-bar').firstElementChild.style.width=(ratio*100)+'%';$('ahead-volume').textContent=`${t('ahead')}: ${num(demand*ratio,0)} MWh`;$('spot-volume').textContent=`${t('spot')}: ${num(demand*(1-ratio),0)} MWh`;$('schedule').innerHTML=rows.map(r=>`<tr><td>${escapeHtml(r.target_date)}</td><td>${num(r.pred_da_p50)}</td><td>${num(r.pred_rt_p50)}</td><td>${num(r.recommended_da_ratio*100,0)}%</td><td>${num(r.recommended_expected_cost,0)}</td><td>${num(r.recommended_cvar_95,0)}</td></tr>`).join('');drawChart(rows);$('status').textContent=t('ready');$('update-meta').textContent=`${result.run_kind==='published_week'?t('published'):t('evaluated')} · ${result.origin_date} · ${result.date_range}`}
function renderTeamInputs(){const f=state.factors;if(!f)return;const zh=state.lang==='zh';let zi=f.ziwei||{},ju=f.jun||{},lu=f.lutao||{};let cards=[
  {name:'Ziwei Xu',title:zh?'价格因子':'Price factors',body:zi.used_in_price_forecast?`${zh?'21种商品 · IPCA K=1 · 因子日':'21 commodities · IPCA K=1 · factor date'} ${escapeHtml(zi.factor_date)} · ${zh?'因子值':'value'} ${num(zi.factor_value,3)}`:`${zh?'商品因子未用于该日预测；最近因子日':'Commodity factor not used for this forecast; last factor date'} ${escapeHtml(zi.factor_date||'—')}`},
  {name:'Jun Zhang',title:zh?'新闻因子':'News factors',body:`${zh?'语料检查':'Corpus checks'}: 6,659 / 6,780; ${zh?'全来源视图有值因子格':'nonempty all-source factor cells'}: 5,680. ${ju.proxy_in_forecast?(zh?'当日标题数量代理':'Headline-count proxy for this day')+': '+escapeHtml(ju.title_count)+'. ':''}${zh?'原生语义因子未进入正式预测。':'Native semantic factors are not in the published forecast.'}`},
  {name:'Lutao Yan',title:zh?'信息筛选':'Information screening',body:lu.screening_available?`${lu.selected.length} ${zh?'个入选商品，来源与评分见上方':'selected commodities; see sources and scores above'}`:(zh?'该日没有筛选结果。':'No screening result for this date.')}
];$('team-inputs').innerHTML=cards.map(c=>`<div class="evidence-card"><strong>${c.name}</strong><div class="hint" style="margin-top:5px">${c.title}</div><p>${c.body}</p></div>`).join('')}
async function run() {
  const origin = $('origin').value;
  const requestId = ++state.requestId;
  const params = new URLSearchParams({
    origin, demand: $('demand').value, risk: $('risk').value, penalty: $('penalty').value
  });
  stopRanking();
  $('evidence').classList.remove('request-failed');
  $('run').disabled = true;
  $('market-date').value = origin;
  $('evidence').setAttribute('aria-busy','true');
  $('evidence-date').textContent = origin + ' · ' + t('loading');
  $('status').textContent = t('loading');
  try {
    const [decision,context,factors] = await Promise.all([
      getJSON('/api/decision?' + params),
      getJSON('/api/context?origin=' + encodeURIComponent(origin)),
      getJSON('/api/factors?origin=' + encodeURIComponent(origin))
    ]);
    if (requestId !== state.requestId) return;
    Object.assign(state,{decision,context,factors});
    renderDecision();
    renderContext();
    renderTeamInputs();
    $('evidence').removeAttribute('aria-busy');
  } catch (error) {
    if (requestId !== state.requestId) return;
    $('status').textContent = error.message;
    $('evidence-date').textContent = origin + ' · ' + error.message;
    $('evidence').setAttribute('aria-busy','false');
    $('evidence').classList.add('request-failed');
  } finally {
    if (requestId === state.requestId) $('run').disabled = false;
  }
}
async function init(){const query=new URLSearchParams(location.search);document.querySelectorAll('.nav').forEach(el=>el.addEventListener('click',()=>showPage(el.dataset.page)));$('language').addEventListener('click',()=>setLanguage(state.lang==='en'?'zh':'en'));$('run').addEventListener('click',run);$('show-after').addEventListener('click',()=>showAfter().catch(e=>{$('after-panel').style.display='block';$('after-panel').textContent=e.message}));$('rank-play').onclick=playRanking;
$('rank-expand').onclick=()=>{screeningView.expanded=!screeningView.expanded;renderRanking()};
$('market-date').onchange=e=>{$('origin').value=e.target.value;run()};
document.querySelectorAll('.case').forEach(el=>el.addEventListener('click',()=>{if(state.dates.includes(el.dataset.date)){$('origin').value=el.dataset.date;run();showPage('evidence')}}));$('origin').addEventListener('change',run);try{const data=await getJSON('/api/dates');state.dates=data.dates;$('origin').innerHTML=data.dates.slice().reverse().map(x=>`<option value="${x}">${x}</option>`).join('');$('market-date').innerHTML=$('origin').innerHTML;$('origin').value=state.dates.includes(query.get('origin'))?query.get('origin'):data.default;if(query.get('lang')==='zh')setLanguage('zh');await run();if(['desk','evidence','mcp'].includes(query.get('page')))showPage(query.get('page'))}catch(err){$('status').textContent=err.message}}
init();
