// Market-evidence view. All dated observations come from the frozen research outputs.
const screeningView = {day: null, symbol: null, expanded: false, timer: null, revealed: 0};
const localText = (en, zh) => state.lang === 'zh' ? zh : en;
const fmtValue = (v, digits = 2) => v == null ? '—' : num(v, digits);
const fmtPercent = v => v == null ? '—' : num(100 * v, 2) + '%';

function valuesList(items, className) {
  return '<dl class="' + className + '">' + items.map(([key, value]) =>
    '<div><dt>' + escapeHtml(key) + '</dt><dd>' + escapeHtml(value) + '</dd></div>'
  ).join('') + '</dl>';
}

function rankingRows(c) {
  return [...(c.ranking || [])].sort((a,b) =>
    (a.rank ?? Infinity) - (b.rank ?? Infinity) || a.code.localeCompare(b.code)
  );
}

function rankReason(row, rows) {
  if (row.reason === 'duplicate_sector') {
    const earlier = rows.find(other => other.selected && other.sector === row.sector && other.rank < row.rank);
    return earlier ? localText('Sector covered by ', '同板块已选 ') + earlier.code : localText('Repeated sector', '板块重复');
  }
  const labels = {
    selected: ['Selected','入选'], lower_rank: ['Outside shortlist','清单名额已满'],
    score_below_threshold: ['Below cutoff','分数未过门槛'], stale_quote: ['Quote too old','行情过期']
  };
  return labels[row.reason] ? localText(...labels[row.reason]) : row.reason;
}

function stopRanking() {
  clearInterval(screeningView.timer);
  screeningView.timer = null;
}

function renderRanking() {
  const c = state.context;
  if (!c) return;
  const rows = rankingRows(c);
  const selected = rows.filter(r => r.selected);
  const playing = screeningView.timer !== null;
  const usual = Math.min(rows.length, Math.max(5, ...selected.map(r => rows.indexOf(r) + 1)));
  const visible = playing ? screeningView.revealed : screeningView.expanded ? rows.length : usual;
  const table = $('rank-table');
  const head = [localText('Rank','原排名'),localText('Commodity','商品'),localText('Score¹','评分¹'),localText('Screening result','筛选决定')];
  table.tHead.innerHTML = '<tr>'+head.map(s=>'<th scope="col">'+s+'</th>').join('')+'</tr>';
  const body = table.tBodies[0];
  if (!playing || visible === 1) body.replaceChildren();
  for (const row of rows.slice(body.rows.length,visible)) {
    const tr = body.insertRow();
    tr.className = [row.selected ? 'kept' : '',playing ? 'arrive' : ''].join(' ');
    for (const value of [row.rank ?? '—', row.code+' · '+row.name,fmtValue(row.score,3),rankReason(row,rows)]) {
      tr.insertCell().textContent = value;
    }
    tr.lastChild.className = 'result';
  }
  $('rank-play').textContent = playing ? localText('Show final result','直接看结果') : localText('Replay screening','回放筛选过程');
  $('rank-play').disabled = !rows.length;
  $('rank-expand').textContent = screeningView.expanded ? localText('Collapse list','收起完整清单') : localText('Show all ','查看全部 ')+rows.length;
  $('rank-expand').disabled = playing || rows.length <= usual;
  $('rank-caption').textContent = selected.length
    ? localText('¹ Expected reduction in absolute price error (CNY/MWh). Score > −0.5; one per sector, up to three.','¹ 预计减少的次日电价绝对误差（元/MWh）。分数须高于 −0.5，每个板块最多一个，最多入选三个。')
    : localText('No eligible selection at this cutoff. The replay falls back to the baseline.','该截点没有商品入选，次日预测回退到基线。');
}

function playRanking() {
  if (screeningView.timer !== null) { stopRanking(); renderRanking(); return; }
  screeningView.expanded = false;
  const rows = rankingRows(state.context);
  const limit = Math.min(rows.length, Math.max(5,...rows.map((r,i)=>r.selected?i+1:0)));
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { renderRanking(); return; }
  screeningView.revealed = 1;
  screeningView.timer = setInterval(() => {
    if (screeningView.revealed >= limit) stopRanking();
    else screeningView.revealed++;
    renderRanking();
  },450);
  renderRanking();
}

function quoteChart(history) {
  if (!history || history.length < 2 || history.some(row => !Number.isFinite(row.ret))) return '';
  const levels = [100];
  for (const row of history) levels.push(levels[levels.length - 1] * (1 + row.ret));
  const low = Math.min(...levels) - 0.5, high = Math.max(...levels) + 0.5;
  const y = level => 10 + (high - level) * 65 / (high - low);
  const points = levels.map((level, index) => [2 + index * 396 / history.length, y(level)]);
  const path = points.map(([x, v], i) => (i ? 'L' : 'M') + x.toFixed(1)+' '+v.toFixed(1)).join(' ');
  const end = points[points.length - 1], last = levels[levels.length - 1];
  const label = localText('Return index · base 100','累计收益指数 · 起点 100');
  return `<figure class="quote-plot"><figcaption>${label}<strong>${num(last,2)}</strong></figcaption>
    <svg viewBox="0 0 400 82" role="img" aria-label="${label} · ${num(last,2)}">
      <path d="${path} L398 80 H2 Z" fill="#eee6d7"/>
      <path d="M2 ${y(100)} H398" stroke="#a8a296" stroke-dasharray="4 4"/>
      <path d="${path}" pathLength="1" class="trace" fill="none" stroke="#91703a" stroke-width="2.6"/>
      <circle cx="${end[0]}" cy="${end[1]}" r="3.3" fill="#5b4523"/></svg>
    <div><span>${escapeHtml(history[0].date)}</span><span>${escapeHtml(history[history.length-1].date)}</span></div></figure>`;
}

function renderSource() {
  const c=state.context;
  const kept=(c.candidates||[]).filter(r=>r.selected);
  const item=kept.find(r=>r.commodity_id===screeningView.symbol) || kept[0];
  const picks=$('evidence-cards');
  // Preserve focus when choosing a different commodity by keyboard.
  const focused=picks.contains(document.activeElement);
  picks.replaceChildren();
  for (const r of kept) {
    const button=document.createElement('button');
    button.textContent=r.commodity_id+' · '+r.name;
    button.setAttribute('aria-pressed',String(r===item));
    button.onclick=()=>{screeningView.symbol=r.commodity_id;renderSource()};
    picks.append(button);
    if (focused && r===item) button.focus();
  }
  $('sources').replaceChildren();
  if (!item) { $('quote-detail').textContent=t('noSignals'); return; }
  const q=item.quote||{};
  $('quote-detail').innerHTML='<p>'+escapeHtml(item.interpretation||item.channel||'')+'</p>'+quoteChart(item.history)+
    valuesList([[localText('Daily return','单日收益'),fmtPercent(q.ret_1d)],[localText('5-day momentum','五日动量'),fmtPercent(q.momentum)],[localText('Volatility','波动率'),fmtPercent(q.volatility)]],'quote-metrics')+
    '<p class="hint">'+localText('Trade date','行情日期')+'　'+escapeHtml(item.trade_date||'—')+'</p>';
  const refs=new Map((c.sources||[]).map(r=>[r.evidence_id,r]));
  const docs=(item.evidence_ids||[]).map(id=>refs.get(id)).filter(Boolean)
    .sort((a,b)=>['quote','official_event','report_title'].indexOf(a.kind)-['quote','official_event','report_title'].indexOf(b.kind));
  const sourceLine=r=>{
    const block=document.createElement('div');block.className='source';
    let link=document.createElement('span');
    if (/^https?:\/\//i.test(r.url||'')) {
      link=document.createElement('a');link.href=r.url;link.target='_blank';link.rel='noopener noreferrer';
    }
    link.textContent=r.title;
    const stamp=document.createElement('small');
    stamp.textContent=(r.source||'')+' · '+localText('Available','可用时间')+' '+(r.available_at||'—');
    block.append(link,stamp);return block;
  };
  docs.slice(0,2).forEach(r=>$('sources').append(sourceLine(r)));
  if (docs.length>2) {
    const more=document.createElement('details'),summary=document.createElement('summary');
    summary.textContent=localText('More sources','其他来源')+' ('+(docs.length-2)+')';
    more.append(summary,...docs.slice(2).map(sourceLine));$('sources').append(more);
  }
  if (!docs.length) $('sources').textContent=t('noSources');
}

function renderStudy() {
  const c=state.context, r=c.team_da_replay, risk=c.risk;
  $('replay-before').innerHTML=r?valuesList([
    [localText('Original','原组合 A'),fmtValue(r.A)], [localText('All eligible','全量 B'),fmtValue(r.B)],
    [localText('Rule shortlist','规则 C'),fmtValue(r.C)], [localText('DeepFM shortlist','筛选 D'),fmtValue(r.D)]
  ],'compare-metrics'):'<p class="hint">'+localText('Only screening records are available at this cutoff.','此截点有商品筛选记录，次日联合对照未覆盖。')+'</p>';
  $('risk-flags').innerHTML=risk?'<p><strong>'+localText('Risk at the cutoff','起报时风险判断')+'</strong></p>'+
    valuesList([[localText('Expected RT − DA (CNY/MWh)','预计实时减日前（元/MWh）'),fmtValue(risk.pred_selected)],
      [localText('Spread ≥ '+risk.threshold,'价差 ≥ '+risk.threshold),fmtPercent(risk.prob_selected)+' · '+alertText(risk.alert_selected)],
      [localText('RT ≥ '+fmtValue(risk.rt_threshold),'实时均价 ≥ '+fmtValue(risk.rt_threshold)),fmtPercent(risk.rt_prob_selected)+' · '+alertText(risk.rt_alert_selected)]],'quote-metrics')+
    '<p class="hint">'+localText('Frequencies among 60 similar days. Alert cutoffs: ','60 个历史相似日的事件频率。两项提醒门槛依次为 ')+fmtPercent(risk.alert_probability)+' / '+fmtPercent(risk.rt_alert_probability)+'</p>':'';
  $('show-after').disabled=!r;
  $('after-panel').style.display='none';$('after-panel').replaceChildren();
  $('research-results').innerHTML='<h2>'+localText('Does screening help across dates?','放到全部测试日，筛选有用吗？')+'</h2>'+
    '<p>'+localText('335 test days · 24.63 eligible commodities per day → 2.91 selected. The priority list shrank by 88.18%.','个人独立实验覆盖 335 个测试日，每日平均 24.63 个合格商品，入选 2.91 个，优先清单缩短 88.18%。')+'</p>'+
    valuesList([[localText('Electricity only','仅电力'), '53.16'],[localText('All eligible','全量商品'),'58.99'],[localText('Rule shortlist','规则筛选'),'53.17'],[localText('DeepFM shortlist','DeepFM 筛选'),'55.25']],'quote-metrics')+
    '<small>'+localText('Next-day price MAE (CNY/MWh), lower is better. Screening improved on all inputs by 6.34%. Electricity alone had the lowest error.','次日电价 MAE（元/MWh），越低越好。相对全量输入，筛选后误差降低 6.34%；仅电力基线误差最低。')+'</small>';
}

function alertText(flag) {return flag?localText('Alert','触发'):localText('Below threshold','低于门槛')}

function renderContext() {
  const c=state.context;if(!c)return;
  stopRanking();
  if (screeningView.day!==c.origin_date) {
    screeningView.day=c.origin_date;screeningView.expanded=false;
    screeningView.symbol=c.origin_date==='2026-09-15'?'SC':null;
  }
  $('market-date').value=c.origin_date;
  $('evidence-date').textContent=c.origin_date+'　→　'+c.target_date+'　·　'+t('cutoff')+' '+(c.cutoff_time||'—');
  $('evidence-summary').innerHTML='<strong>'+fmtValue(c.eligible_count,0)+'</strong><span>'+t('eligible')+'</span> → <strong>'+(c.candidates||[]).filter(r=>r.selected).length+'</strong><span>'+t('selectedCount')+'</span>';
  renderRanking();renderSource();renderStudy();
}

async function showAfter(){
  const origin=$('origin').value, after=await getJSON('/api/after?origin='+encodeURIComponent(origin));
  if(origin!==$('origin').value || state.context?.origin_date!==origin)return;
  const panel=$('after-panel');panel.style.display='block';
  if(!after.available){panel.textContent=t('noAfter');return}
  panel.innerHTML=valuesList([[t('actual')+' (¥/MWh)',fmtValue(after.actual_da)],[localText('Real-time price','实时价')+' (¥/MWh)',fmtValue(after.actual_rt)],
    [localText('Original → screened absolute error','原版 → 筛选版绝对误差')+' (¥/MWh)',fmtValue(after.abs_error_A)+' → '+fmtValue(after.abs_error_D)]],'compare-metrics')+
    '<h3>'+localText('Procurement replay · fixed assumptions','采购模拟 · 固定实验参数')+'</h3>'+
    valuesList([[localText('Original → screened day-ahead share','日前比例：原方案 → 筛选方案'),fmtPercent(after.ratio_original)+' → '+fmtPercent(after.ratio_selected)],
    [localText('Simulated saving (CNY)','模拟节省（元）'),fmtValue(after.simulated_saving)]],'compare-metrics')+
    '<small>'+localText('Archived experiment, 100 MWh expected demand and 50 CNY/MWh deviation charge. It keeps the original DA forecast and shifts the spread center.','该实验按预计用电 100 MWh、偏差费率 50 元/MWh 回放，固定原日前预测，调整价差中心。')+'</small>';
}
