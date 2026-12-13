// Register a question with a phase, labels and a renderer. Only its answer is mounted.
const phases = {
  before: ['Before delivery', '决策前依据'],
  after: ['After delivery', '交割后复盘'],
  research: ['Research results', '跨日实验']
};
const questions = new Map();
const explorer = {active: 'ranking', planned: null, token: 0};

function registerQuestion(topic) {
  if (!phases[topic.phase] || questions.has(topic.id)) throw new Error('Invalid question: '+topic.id);
  questions.set(topic.id,topic);
}
function planExplorerTopic(id) { explorer.planned = questions.has(id) ? id : null; }
function invalidateExplorer() { explorer.token++; }
function translated(pair) { return localText(...pair); }
function textNode(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}
function answerLine(body, text) { body.append(textNode('p',text,'answer-line')); }
function questionButton(label, selected, action) {
  const btn = textNode('button',label);
  btn.type = 'button';
  btn.setAttribute('aria-pressed',String(selected));
  btn.onclick = action;
  return btn;
}
function openQuestion(id, moveFocus=true) {
  if (!questions.has(id) || $('evidence').getAttribute('aria-busy')==='true') return;
  stopRanking();
  const idx=steps.findIndex(step=>step[1]===id);
  if (state.step>=0) state.step=idx;
  state.page=questions.get(id).phase==='after'?'review':'evidence';
  explorer.active=id;
  updateNav(); syncStatus(); writeRoute(true);
  renderExplorer(false);
  if ($('explorer').getBoundingClientRect().top<0) $('explorer').scrollIntoView({block:'start'});
  if (moveFocus) {
    $('answer-title').focus({preventScroll:true});
    if (matchMedia('(max-width:780px)').matches) $('explorer').scrollIntoView({block:'start'});
  }
}
function renderExplorer(changed) {
  if (explorer.planned) {
    explorer.active=explorer.planned; explorer.planned=null;
  } else if (changed && questions.get(explorer.active)?.phase==='after') {
    explorer.active='ranking';
  }
  const topic=questions.get(explorer.active);
  const ctx=state.context;
  const token=++explorer.token;
  const current=()=>token===explorer.token && state.context?.origin_date===ctx.origin_date;
  const stages=$('explore-stages'),index=$('question-list'),body=$('answer-body'),follow=$('follow-ups');
  stages.replaceChildren();index.replaceChildren();body.replaceChildren();follow.replaceChildren();
  stages.setAttribute('aria-label',localText('Explore by phase','按阶段探索'));
  for (const [phase,label] of Object.entries(phases)) {
    const entries=[...questions.values()].filter(q=>q.phase===phase);
    if (!entries.length) continue;
    stages.append(questionButton(translated(label),topic.phase===phase,()=>openQuestion(entries[0].id)));
    if (phase!==topic.phase) continue;
    $('index-title').textContent=localText('Explore a question','选择问题');
    for (const q of entries) {
      const btn=questionButton(translated(q.short),topic===q,()=>openQuestion(q.id));
      btn.setAttribute('aria-controls','answer-body');
      index.append(btn);
    }
  }
  const active=index.querySelector('[aria-pressed=true]');
  if(active && index.scrollWidth>index.clientWidth)index.scrollLeft=active.offsetLeft-index.offsetLeft-8;
  $('answer-meta').textContent=translated(phases[topic.phase])+'　/　'+topic.owner;
  $('answer-title').textContent=translated(topic.title);
  for(const key of topic.related||[]) {
    const next=questions.get(key);
    if(next) follow.append(questionButton(translated(next.short)+'　→',false,()=>openQuestion(key)));
  }
  if (!$('evidence').classList.contains('active')) return;
  showMotion(body);
  Promise.resolve().then(()=>current() && topic.render(body,ctx,current)).catch(err=>{
    if (current()) body.replaceChildren(textNode('p',err.message,'hint'));
  });
}

// Plot only like-for-like, nonnegative measurements from a single experiment.
function compareBars(body, title, rows, suffix='', scale=null) {
  const plot=textNode('figure','','comparison');
  const max=scale ?? Math.max(...rows.map(([,x])=>Math.abs(x)),0.01);
  plot.append(textNode('figcaption',title));
  for (const [name,v] of rows) {
    const row=textNode('div','','fact');
    const meter=textNode('div','','meter');
    meter.style.setProperty('--value',Math.min(Math.abs(v)/max,1)*100+'%');
    row.append(textNode('span',name),textNode('b',fmtValue(v)+suffix),meter);
    plot.append(row);
  }
  body.append(plot);
}

function detail(body, label, markup) {
  const el=document.createElement('details');
  el.append(textNode('summary',label));
  const content=document.createElement('div');
  content.innerHTML=markup; el.append(content);body.append(el);
}

registerQuestion({
  id:'ranking', phase:'before', short:['Commodity shortlist','商品筛选'],
  title:['Which signals made the shortlist?','今天优先看哪些商品？'],owner:'Lutao Yan',related:['sources','forecast'],
  render(body,c) {
    const kept=c.candidates.filter(r=>r.selected);
    answerLine(body,kept.length
      ? localText(`The model shortlisted ${kept.map(r=>commodityNames[r.commodity_id]||r.commodity_id).join(', ')} from ${c.eligible_count} eligible markets.`,
                 `${c.eligible_count} 个合格品种中，入选 ${kept.map(r=>r.name).join('、')}。`)
      : localText('No commodity qualified. The model uses the baseline forecast.','本期无商品入选，预测回退到基线。'));
    body.lastElementChild.id='evidence-summary';
    const box=document.createElement('div');
    box.innerHTML='<div class="tablewrap"><table id="rank-table"><thead></thead><tbody></tbody></table></div><p id="rank-caption" class="hint" aria-live="polite"></p><div class="rank-actions"><button id="rank-play"></button><button id="rank-expand"></button></div>';
    box.prepend(box.querySelector('.rank-actions'));
    body.append(box);
    $('rank-play').onclick=playRanking;
    $('rank-expand').onclick=()=>{screeningView.expanded=!screeningView.expanded;renderRanking()};
    renderRanking();
  }
});
registerQuestion({
  id:'seven-day-study', phase:'research',
  short:['Seven-day forecast study','七日预测实验'],
  title:['How much did the seven-day forecast improve?','七日预测的误差改善了多少？'],
  owner:'Longhua Zou', related:['benchmark','factors'],
  async render(body,c,current) {
    const study=await getJSON('/api/forecast-study');
    if(!current()) return;
    const byId=Object.fromEntries(study.models.map(row=>[row.id,row]));
    const baseline=byId.last.test_budget, final=byId.ensemble.test_budget;
    const reduction=baseline-final;
    answerLine(body,localText(
      `Across ${study.scope.origins} decision dates, the final ensemble reduced mean absolute budget error by ${reduction.toFixed(2)} CNY per 100 MWh (${(100*reduction/baseline).toFixed(2)}%) against the last known price.`,
      `在 ${study.scope.origins} 个决策日中，最终组合相对最近披露价格使每 100 MWh 的平均绝对预算误差降低 ${reduction.toFixed(2)} 元（${(100*reduction/baseline).toFixed(2)}%）。`));
    const metrics=valuesList([
      [localText('Last known price','最近披露价格'),baseline.toFixed(2)],
      [localText('Price + calendar','价格与日历'),byId.price.test_budget.toFixed(2)],
      [localText('Price + IPCA K=2','价格与 IPCA K=2'),byId.ipca.test_budget.toFixed(2)],
      [localText('Price + formal SRF','价格与正式 SRF'),byId.srf.test_budget.toFixed(2)],
      [localText('Both factors','两类因子联合'),byId.joint.test_budget.toFixed(2)],
      [localText('Final ensemble','最终组合'),final.toFixed(2)]
    ],'compare-metrics');
    compareBars(body,localText('Average budget error · CNY per 100 MWh','平均预算误差 · 元/100 MWh'),[
      [localText('Last known price','最近披露价格'),baseline],[localText('Ensemble','最终组合'),final]
    ]);
    detail(body,localText('View model comparison · CNY per 100 MWh','查看模型对照 · 元/100 MWh'),metrics);
    body.append(textNode('p',localText(
      'This is the corrected aggregate experiment. Its daily forecasts and interval coverage have not been exported in the same version; the date-by-date purchase desk uses the archived output.',
      '这是勘误后的汇总实验。同版本逐日预测和区间覆盖率尚未导出；按日期操作的采购页面使用存档输出。'),'hint'));
  }
});
registerQuestion({
  id:'sources',phase:'before',short:['Source records','行情与原始证据'],
  title:['What evidence supports each selection?','这些商品有哪些决策前可查的依据？'],owner:'Lutao Yan',related:['ranking','forecast'],
  render(body) {
    body.innerHTML='<div class="focus-picks" id="evidence-cards"></div><div id="quote-detail"></div><div id="sources"></div>';
    renderSource();
  }
});
registerQuestion({
  id:'forecast',phase:'before',short:['Forecast comparison','预测变化'],
  title:['How did screening change the next-day forecast?','加入筛选信息，次日预测变了多少？'],owner:'Lutao Yan · Longhua Zou',related:['risk','accuracy'],
  render(body,c) {
    const r=c.team_da_replay;
    if (!r) return answerLine(body,localText('This date has no paired next-day forecast.','这个决策日没有次日预测对照。'));
    const delta=r.D-r.A;
    answerLine(body,localText(`The screened forecast is ${fmtValue(Math.abs(delta))} CNY/MWh ${delta<0?'below':'above'} the original.`,`筛选后预测从 ${fmtValue(r.A)} 变为 ${fmtValue(r.D)} 元/MWh，变化 ${delta>0?'+':''}${fmtValue(delta)} 元/MWh。`));
    compareBars(body,localText('Next-day trial · CNY/MWh','独立次日实验 · 元/MWh'),[
      [localText('Original','原组合'),r.A],[localText('Screened','筛选后'),r.D]
    ]);
    body.append(textNode('p',t('replayNote'),'hint'));
    const metrics=valuesList([[localText('Original A','原组合 A'),fmtValue(r.A)],[localText('All eligible B','全量 B'),fmtValue(r.B)],[localText('Rule C','规则 C'),fmtValue(r.C)],[localText('Screened D','筛选 D'),fmtValue(r.D)]],'compare-metrics');
    detail(body,localText('Compare the four forecasts · CNY/MWh','展开四组预测 · 元/MWh'),metrics+'<p class="hint">'+t('replayNote')+'</p>');
  }
});
registerQuestion({
  id:'risk',phase:'before',short:['Price alerts','价差与高价预警'],
  title:['Which risk thresholds were crossed?','起报时，哪些风险触发了预警？'],owner:'Lutao Yan',related:['accuracy','procurement'],
  render(body,c) {
    const r=c.risk;
    if (!r) return answerLine(body,localText('The risk study does not cover this date.','这个起报日未覆盖配对风险实验。'));
    const alerts=[];
    if(r.alert_selected) alerts.push(localText('wide spread','大正价差'));
    if(r.rt_alert_selected) alerts.push(localText('high real-time price','实时高价'));
    answerLine(body,alerts.length?localText('Alert for '+alerts.join(' and ')+'.',alerts.join('、')+'触发提醒。'):localText('Both frequencies are below their alert thresholds.','两项事件频率均低于提醒门槛。'));
    compareBars(body,localText('Frequency among 60 similar days','60 个历史相似日中的事件频率'),[
      [localText('Spread alert at ','大价差提醒门槛 ')+fmtPercent(r.alert_probability),100*r.prob_selected],
      [localText('High price alert at ','高价提醒门槛 ')+fmtPercent(r.rt_alert_probability),100*r.rt_prob_selected]
    ],'%',100);
    body.append(textNode('p',localText('Expected RT minus DA spread','预计实时减日前价差')+'　'+fmtValue(r.pred_selected)+' '+localText('CNY/MWh','元/MWh')));
    detail(body,localText('Inspect frequencies and alert thresholds','查看事件频率和提醒门槛'), valuesList([
      [localText('Spread ≥ ','价差 ≥ ')+fmtValue(r.threshold),fmtPercent(r.prob_selected)+' / '+fmtPercent(r.alert_probability)],
      [localText('RT price ≥ ','实时均价 ≥ ')+fmtValue(r.rt_threshold),fmtPercent(r.rt_prob_selected)+' / '+fmtPercent(r.rt_alert_probability)]
    ],'quote-metrics')+'<p class="hint">'+localText('Price thresholds in CNY/MWh. Each pair shows frequency among 60 similar days / alert threshold.','价格单位为元/MWh。两项百分数依次为 60 个历史相似日的事件频率、触发提醒的门槛。')+'</p>');
  }
});
registerQuestion({
  id:'factors',phase:'before',short:['Commodity factors','商品量价因子'],
  title:['Was the commodity factor available?','当日预测能用到哪个商品因子？'],owner:'Ziwei Xu',related:['forecast','sources'],
  render(body) {
    const zi=state.factors?.ziwei;
    if(!zi?.used_in_price_forecast) return answerLine(body,localText('No usable factor for this forecast.','此日预测没有可用的商品因子。'));
    answerLine(body,localText('The forecast uses the dated IPCA K=1 factor.','当日预测使用 IPCA K=1 商品因子。'));
    detail(body,localText('Inspect the dated input','查看因子日期与数值'),valuesList([
      [localText('Factor date','因子日期'),zi.factor_date],[localText('Factor value','因子值'),fmtValue(zi.factor_value,3)],
      [localText('Commodity panel','商品面板'),String(zi.panel_size)]
    ],'compare-metrics'));
  }
});
registerQuestion({
  id:'text',phase:'before',short:['News factors','新闻信号'],
  title:['Which text inputs reached the forecast?','新闻信号在这次预测中怎样使用？'],owner:'Jun Zhang · Longhua Zou',related:['sources','forecast'],
  async render(body,c,current) {
    const j=state.factors?.jun;
    if(j?.proxy_in_forecast) answerLine(body,localText(
      'The selected seven-day forecast has title-count input '+j.title_count+'. Explore Jun’s dated semantic evidence and volatility review below.',
      '所选七日预测的标题数量输入为 '+j.title_count+'。可查阅历史研报的语义评分和波动预测复盘。'));
    await window.renderJunNews(body,c,current);
  }
});

async function reviewRecord(body,c,current) {
  if(!c.team_da_replay){
    answerLine(body,t('noReview'));
    const example=textNode('button',localText('Review September 15','查看 9 月 15 日的复盘'),'secondary');
    example.onclick=()=>{
      const topic=explorer.active;
      preset('2026-09-15');
      run();
      navigate('review',topic);
    };
    body.append(example);
    return;
  }
  const pending=textNode('p',localText('Loading settlement…','正在读取交割记录…'),'hint');
  body.append(pending);
  const r=await getJSON('/api/after?origin='+encodeURIComponent(c.origin_date));
  if(!current())return;
  pending.remove();
  if(!r.available || r.origin_date!==c.origin_date || r.target_date!==c.target_date) {
    answerLine(body,localText('No matching delivery record.','没有日期匹配的交割记录。'));
    return;
  }
  return r;
}
registerQuestion({
  id:'accuracy',phase:'after',short:['Forecast errors','实价与预测误差'],
  title:['Was the screened forecast closer to the actual price?','交割后看，筛选预测更准了吗？'],owner:'Lutao Yan · Longhua Zou',related:['procurement','benchmark'],
  async render(body,c,current) {
    const r=await reviewRecord(body,c,current);if(!r || !current())return;
    const gain=r.abs_error_A-r.abs_error_D, amount=fmtValue(Math.abs(gain));
    const answer=Math.abs(gain)<1e-9?localText('Both forecasts have the same absolute error.','两组预测的绝对误差相同。'):
      localText(`Screening ${gain>0?'reduced':'increased'} absolute error by ${amount} CNY/MWh.`,`筛选使次日绝对误差${gain>0?'减少':'增加'} ${amount} 元/MWh。`);
    answerLine(body,answer);
    compareBars(body,localText('Absolute error · actual price ','绝对误差对照 · 实际日前电价 ')+fmtValue(r.actual_da)+localText(' CNY/MWh',' 元/MWh'),[
      [localText('Original error','原组合误差'),r.abs_error_A],[localText('Screened error','筛选后误差'),r.abs_error_D]
    ]);
    detail(body,localText('View settlement and errors · CNY/MWh','查看交割实价和两组误差 · 元/MWh'),valuesList([
      [localText('Actual DA','实际日前均价'),fmtValue(r.actual_da)],[localText('Actual RT','实际实时均价'),fmtValue(r.actual_rt)],
      [localText('Original error','原组合绝对误差'),fmtValue(r.abs_error_A)],[localText('Screened error','筛选版绝对误差'),fmtValue(r.abs_error_D)]
    ],'compare-metrics'));
  }
});
registerQuestion({
  id:'procurement',phase:'after',short:['Purchase decision','申报比例与费用'],
  title:['Did the recommended purchase change?','这次筛选改变了申报比例或费用吗？'],owner:'Lutao Yan · Jiaang Du',related:['accuracy','risk'],
  async render(body,c,current) {
    const r=await reviewRecord(body,c,current);if(!r || !current())return;
    answerLine(body,localText('Archived trial with 100 MWh daily demand and a 50 CNY/MWh deviation fee.','本次为固定参数的历史实验，日用电量 100 MWh，偏差费率 50 元/MWh。'));
    compareBars(body,localText('Day-ahead share · archived 100 MWh trial','日前申报比例 · 固定 100 MWh 回放'),[
      [localText('Original','原方案'),100*r.ratio_original],[localText('Screened','筛选后'),100*r.ratio_selected]
    ],'%',100);
    body.append(textNode('p',localText('Simulated savings','模拟节省')+'　'+fmtValue(r.simulated_saving)+' '+localText('CNY','元')));
    detail(body,localText('How is this calculated?','查看采购实验条件'),'<p>'+localText('Expected use is 100 MWh and the deviation charge is 50 CNY/MWh. This archived comparison keeps the original day-ahead forecast and changes the expected spread.','固定实验按预计用电 100 MWh、偏差费率 50 元/MWh 模拟，保留原日前预测，改变预期价差。金额取自当日归档实验。')+'</p>');
  }
});
registerQuestion({
  id:'benchmark',phase:'research',short:['Forecast accuracy','预测精度'],
  title:['Does screening improve forecast accuracy across dates?','放到全部测试日，筛选能降低多少误差？'],owner:'Lutao Yan',related:['workload','forecast'],
  render(body) {
    answerLine(body,localText('Across 335 test days, screening cut MAE by 6.34% versus all eligible commodities. Electricity alone had the lowest MAE.','335 个测试日里，相对全量商品，筛选使 MAE 降低 6.34%；其中仅电力模型误差最低。'));
    detail(body,localText('Compare four independent models · CNY/MWh','展开四组独立实验 · MAE，元/MWh'),valuesList([
      [localText('Electricity only','仅电力'),'53.16'],[localText('All eligible','全量商品'),'58.99'],
      [localText('Rule shortlist','规则筛选'),'53.17'],['DeepFM','55.25']
    ],'compare-metrics')+'<p class="hint">'+localText('All four methods use the same test dates. Lower is better.','四种方法采用相同测试日，误差越低越好。')+'</p>');
  }
});
registerQuestion({
  id:'workload',phase:'research',short:['Review list size','信息清单规模'],
  title:['How many commodities need priority review?','每天要优先检查的商品有多少？'],owner:'Lutao Yan',related:['benchmark','ranking'],
  render(body) {
    answerLine(body,localText('The average review list fell from 24.63 to 2.91 commodities per day.','优先清单从日均 24.63 个商品缩短到 2.91 个。'));
    detail(body,localText('How is the 88.18% reduction calculated?','88.18% 是怎样计算的？'),'<p>'+localText('For the same 335 test days, divide mean selected count by mean eligible count and subtract from one. Counts measure list size.','使用相同的 335 个测试日，以 1 减去日均入选数与日均合格数的比值。88.18% 按未四舍五入的数量计算，衡量清单长度。')+'</p>');
  }
});
