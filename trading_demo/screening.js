// Market-evidence view. All dated observations come from the frozen research outputs.
const commodityNames = {
  AL:'Aluminum',BU:'Asphalt',CU:'Copper',EG:'Ethylene glycol',FG:'Glass',FU:'Fuel oil',
  HC:'Hot-rolled coil',I:'Iron ore',J:'Coke',JM:'Coking coal',LU:'Low-sulfur fuel oil',
  MA:'Methanol',NI:'Nickel',PG:'LPG',PP:'Polypropylene',RB:'Rebar',RU:'Rubber',SA:'Soda ash',
  SC:'Crude oil',SF:'Ferrosilicon',SM:'Silicomanganese',TA:'PTA',UR:'Urea',V:'PVC',ZN:'Zinc'
};
function commodityLabel(code, name){
  const label=localText(commodityNames[code]||name,name);
  return code===label?code:code+' · '+label;
}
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
    for (const value of [row.rank ?? '—', commodityLabel(row.code,row.name),fmtValue(row.score,3),rankReason(row,rows)]) {
      tr.insertCell().textContent = value;
    }
    if(row.selected){
      const cell=tr.cells[1];
      const jump=textNode('button',cell.textContent+' ↗','pick');
      jump.onclick=()=>{screeningView.symbol=row.code;openQuestion('sources')};
      cell.replaceChildren(jump);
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
    button.textContent=commodityLabel(r.commodity_id,r.name);
    button.setAttribute('aria-pressed',String(r===item));
    button.onclick=()=>{screeningView.symbol=r.commodity_id;renderSource();writeRoute()};
    picks.append(button);
    if (focused && r===item) button.focus();
  }
  screeningView.symbol=item?.commodity_id||null;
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

function renderContext() {
  const c = state.context;
  if (!c) return;
  stopRanking();
  const changed = screeningView.day !== c.origin_date;
  if (changed) {
    screeningView.day = c.origin_date;
    screeningView.expanded = false;
    screeningView.symbol = c.origin_date === '2026-09-15' ? 'SC' : null;
  }
  if(state.plannedSymbol){
    if(c.candidates.some(r=>r.selected && r.commodity_id===state.plannedSymbol))screeningView.symbol=state.plannedSymbol;
    state.plannedSymbol=null;
  }
  $('market-date').value = c.origin_date;
  const cutoff=c.cutoff_time?.slice(11,16);
  $('evidence-date').textContent=c.origin_date+(cutoff?' '+cutoff+' (UTC+8)':'')+
    (c.target_date?'  →  '+c.target_date+localText(' delivery',' 交割'):'');
  renderExplorer(changed);
}
