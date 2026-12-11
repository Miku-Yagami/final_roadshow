const $ = id => document.getElementById(id);
const money = value => '¥' + Math.round(value).toLocaleString('en-US');
const price = value => '¥' + Number(value).toFixed(1);
const pct = value => Math.round(value * 100) + '%';
const deckMode = new URLSearchParams(location.search).has('deck');
let run = null;
let dayIndex = 0;
let availableDates = null;
const requestedLanguage = new URLSearchParams(location.search).get('lang');
let language = requestedLanguage === 'zh' || requestedLanguage === 'en' ? requestedLanguage : (localStorage.getItem('gd-demo-language') || 'en');
const zh = {
  'Purchasing Decision Desk':'购电决策台','Purchasing desk':'购电决策','MCP interface':'MCP 接口','Upstream factors':'上游因子',
  'Guangdong electricity market':'广东电力市场','Seven-day purchasing view':'未来七日购电分析',
  'Decision date':'决策日','Forecast demand (MWh/day)':'预计用电量（MWh/日）','Risk preference':'风险偏好',
  'Deviation charge (¥/MWh)':'偏差费用（元/MWh）','Update analysis':'更新分析',
  'Balanced':'均衡','Conservative':'保守','Aggressive':'积极',
  'Day-ahead forecast':'日前电价预测','Real-time forecast':'实时电价预测','Recommended ahead':'建议提前采购',
  'Expected total cost':'预计总成本','Price outlook':'电价走势','Cost & downside':'成本与下行风险',
  'Recommended purchase':'建议采购量','Expected cost':'预计成本','P95 cost':'成本 P95','CVaR-95 cost':'成本 CVaR-95',
  'Day-ahead':'日前电价','Real-time':'实时电价','80% interval':'80%预测区间',
  'System-to-system entry':'系统接口','Available tools':'可用工具','One question, structured answer':'请求与结构化结果',
  'Company system':'企业系统','MCP tool':'MCP 工具','Forecast + cost':'预测与成本',
  'REQUEST':'请求','RESPONSE EXCERPT':'返回结果',
  'Team research outputs':'团队研究结果','Factors for this forecast':'本次预测的相关因子',
  'Inputs used for this decision':'本次决策实际使用的输入',
  'Ziwei Xu · commodity prices':'Ziwei Xu · 商品价格','Jun Zhang · news factors':'Jun Zhang · 新闻因子',
  'Lutao Yan · information screening':'Lutao Yan · 信息筛选',
  'commodities':'种商品','IPCA factor selected':'个入选 IPCA 因子','High-exposure commodities':'高暴露商品',
  'Crude oil':'原油','Nickel':'镍','Ferrosilicon':'硅铁','Fuel oil':'燃料油','Zinc':'锌','Silicomanganese':'锰硅',
  'news channels':'类新闻信号','Price signal':'价格观点','Electricity demand':'用电需求',
  'Supply':'供应松紧','Policy uncertainty':'政策不确定性','Disruption':'供应中断',
  'Expectation gap':'预期分歧','Buyer intention':'买方意愿',
  'candidate commodities':'种候选商品','Selected for this decision date':'该日期筛出的相关领域',
  'Electricity price history':'历史电价','Calendar':'日历信息','RT–DA spread estimate':'实时－日前价差估计',
  'Commodity IPCA factor':'商品 IPCA 因子','Report-title proxy':'研报标题信号',
};
function translateStatic() {
  document.documentElement.lang = language === 'zh' ? 'zh-CN' : 'en';
  document.querySelector('.logo').firstChild.textContent = language === 'zh' ? '广东电力' : 'Guangdong Power';
  for (const el of document.querySelectorAll('body *')) {
    if (el.children.length || !el.textContent.trim()) continue;
    const original = el.dataset.enText || el.textContent.trim();
    if (Object.prototype.hasOwnProperty.call(zh, original)) {
      el.dataset.enText = original;
      el.textContent = language === 'zh' ? zh[original] : original;
    }
  }
  const legend = document.querySelectorAll('#desk .legend span');
  const legendText = language === 'zh' ? ['日前电价', '实时电价', '80%预测区间'] : ['Day-ahead', 'Real-time', '80% interval'];
  legend.forEach((item, index) => { if (item.lastChild) item.lastChild.textContent = legendText[index]; });
  $('lang-switch').textContent = language === 'zh' ? 'English' : '中文';
  $('lang-switch').setAttribute('aria-label', language === 'zh' ? 'Switch to English' : '切换到中文');
}
function relabelDates() {
  if (!availableDates) return;
  const selected = $('origin').value || availableDates.default;
  $('origin').innerHTML = availableDates.dates.map((value, index) => `<option value="${value}">${value === availableDates.published_origin ? (deckMode ? (language === 'zh' ? '最新更新' : 'Latest update') : (language === 'zh' ? '最新发布 · ' : 'Latest published · ') + value) : (deckMode ? (language === 'zh' ? '决策日 ' : 'Decision ') + (index + 1) : value)}</option>`).join('');
  $('origin').value = selected;
}
function setLanguage(next) {
  language = next;
  localStorage.setItem('gd-demo-language', next);
  const url = new URL(location.href);
  url.searchParams.set('lang', next);
  history.replaceState(null, '', url);
  translateStatic();
  relabelDates();
  if (run) { render(); updateFactors(run.origin_date); }
}
$('lang-switch').onclick = () => setLanguage(language === 'zh' ? 'en' : 'zh');
translateStatic();

function showPage(name) {
  document.querySelectorAll('.tab,.page').forEach(item => item.classList.remove('active'));
  document.querySelector(`.tab[data-page="${name}"]`).classList.add('active');
  $(name).classList.add('active');
  location.hash = 'page=' + name;
}
document.querySelectorAll('.tab').forEach(tab => tab.onclick = () => showPage(tab.dataset.page));
const initialPage = new URLSearchParams(location.hash.slice(1)).get('page');
if (['mcp', 'factors'].includes(initialPage)) showPage(initialPage);

function drawChart(days) {
  const values = days.flatMap(day => [day.pred_da_p10, day.pred_da_p90, day.pred_rt_p50]);
  const low = Math.max(0, Math.floor((Math.min(...values) - 25) / 100) * 100);
  const high = Math.ceil((Math.max(...values) + 25) / 100) * 100;
  const x = index => 63 + index * 106;
  const y = value => 230 - (value - low) / (high - low) * 187;
  let svg = '';
  for (let value = low; value <= high; value += 100) {
    svg += `<line x1="47" y1="${y(value)}" x2="725" y2="${y(value)}" stroke="#e5edf2"/>`;
    svg += `<text x="2" y="${y(value) + 5}" fill="#163b53" font-size="18">${value}</text>`;
  }
  days.forEach((day, index) => {
    svg += `<line x1="${x(index)}" y1="${y(day.pred_da_p90)}" x2="${x(index)}" y2="${y(day.pred_da_p10)}" stroke="#d07a2b" stroke-width="12" opacity=".3"/>`;
    svg += `<text x="${x(index)}" y="254" text-anchor="middle" fill="#163b53" font-size="18">${deckMode ? 'D+' + (index + 1) : day.target_date.slice(5)}</text>`;
  });
  svg += `<polyline fill="none" stroke="#176c9c" stroke-width="4" points="${days.map((day, index) => x(index) + ',' + y(day.pred_da_p50)).join(' ')}"/>`;
  svg += `<polyline fill="none" stroke="#068b9a" stroke-width="4" points="${days.map((day, index) => x(index) + ',' + y(day.pred_rt_p50)).join(' ')}"/>`;
  days.forEach((day, index) => {
    svg += `<circle cx="${x(index)}" cy="${y(day.pred_da_p50)}" r="${index === dayIndex ? 8 : 5}" fill="${index === dayIndex ? '#073c63' : '#176c9c'}"/>`;
  });
  $('forecast-chart').innerHTML = svg;
}

function render() {
  if (!run) return;
  const days = run.daily_schedule;
  const day = days[dayIndex];
  $('days').innerHTML = days.map((item, index) => `<button class="day ${index === dayIndex ? 'active' : ''}" data-i="${index}">${deckMode ? (language === 'zh' ? '第' + (index + 1) + '天' : 'Day ' + (index + 1)) : item.target_date.slice(5)}</button>`).join('');
  document.querySelectorAll('.day').forEach(button => button.onclick = () => {
    dayIndex = Number(button.dataset.i);
    render();
    updateFactors(run.origin_date);
  });
  $('price').innerHTML = price(day.pred_da_p50) + '<small> / MWh</small>';
  $('rt-price').innerHTML = price(day.pred_rt_p50) + '<small> / MWh</small>';
  $('ratio').textContent = pct(day.recommended_da_ratio);
  $('expected').textContent = money(day.recommended_expected_cost);
  $('quality').textContent = run.run_kind === 'published_week'
    ? (day.upstream_meta.factor_age_days > 10 ? 'Published · factor fallback' : 'Published run')
    : (day.quality_status === 'cutoff_applied' ? 'Decision cutoff applied' : (day.quality_status === 'ok' ? 'Inputs accepted' : 'Input warning'));
  const spreadText = `${day.pred_spread >= 0 ? '+' : '−'}¥${Math.abs(day.pred_spread).toFixed(1)}/MWh`;
  $('message').textContent = `${deckMode ? 'Day ' + (dayIndex + 1) : 'Delivery date ' + day.target_date}: predicted real-time minus day-ahead spread ${spreadText}. Day-ahead 80% interval: ${price(day.pred_da_p10)}–${price(day.pred_da_p90)}.`;
  $('cutoff').textContent = `${deckMode ? 'Data update cutoff' : 'Market data through ' + run.meta.data_update_date + ' · forecast issued ' + run.cutoff_time} · cost: calculated on request`;
  $('plans').innerHTML = `<div class="plan active"><b>Recommended purchase</b><strong>${Math.round(run.demand_mwh_per_day * day.recommended_da_ratio)} MWh</strong><span>${pct(day.recommended_da_ratio)} of forecast demand day-ahead</span></div>`;
  $('selected-expected').textContent = money(day.recommended_expected_cost);
  $('selected-p95').textContent = money(day.recommended_p95_cost);
  $('selected-cvar').textContent = money(day.recommended_cvar_95);
  document.querySelector('.stamp').textContent = `${run.demand_mwh_per_day} MWh per day · CNY`;
  drawChart(days);
  $('request-code').textContent = JSON.stringify({tool: 'get_purchase_plan', arguments: {origin_date: deckMode ? 'YYYY-MM-DD' : run.origin_date, target_date: deckMode ? 'YYYY-MM-DD' : day.target_date}}, null, 2);
  $('response-code').textContent = JSON.stringify({target_date: deckMode ? 'YYYY-MM-DD' : day.target_date, cutoff_time: deckMode ? 'decision cutoff' : run.cutoff_time, recommended_da_ratio: day.recommended_da_ratio, expected_cost_cny: Math.round(day.recommended_expected_cost), cvar95_cost_cny: Math.round(day.recommended_cvar_95), rule_version: run.meta.rule_version}, null, 2);
  translateStatic();
}

const commodityNames = {AL:'Aluminium',BU:'Bitumen',CU:'Copper',EG:'Ethylene glycol',FG:'Glass',FU:'Fuel oil',HC:'Hot-rolled steel',I:'Iron ore',J:'Coke',JM:'Coking coal',LU:'Low-sulfur fuel oil',MA:'Methanol',NI:'Nickel',PG:'LPG',PP:'Polypropylene',RB:'Rebar',RU:'Rubber',SA:'Soda ash',SC:'Crude oil',SF:'Ferrosilicon',SM:'Silicomanganese',TA:'PTA',UR:'Urea',V:'PVC',ZN:'Zinc'};
const sectorAreas = {'有色金属':'Metals and manufacturing','能源化工':'Chemical production','燃料':'Fuel market','钢材':'Steel and industrial demand','煤焦':'Steelmaking and industrial demand','建材及其他':'Building materials','其他':'Industrial activity'};
async function updateFactors(origin) {
  $('factor-date').textContent = language === 'zh'
    ? `决策日 ${origin} · 交割日 ${run.daily_schedule[dayIndex].target_date}`
    : `Decision ${origin} · delivery ${run.daily_schedule[dayIndex].target_date}`;
  try {
    const response = await fetch('/api/factors?origin=' + encodeURIComponent(origin), {cache:'no-store'});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Factor data unavailable');
    if (data.origin_date !== run.origin_date) return;
    const active = ['Electricity price history', 'Calendar', 'RT–DA spread estimate'];
    if (data.ziwei.used_in_price_forecast) active.push('Commodity IPCA factor');
    if (data.jun.title_proxy_evidence) active.push('Report-title proxy');
    $('active-inputs').replaceChildren(...active.map(label => {
      const tag = document.createElement('b');
      tag.textContent = language === 'zh' ? (zh[label] || label) : label;
      return tag;
    }));
    $('ziwei-status').textContent = data.ziwei.used_in_price_forecast
      ? (language === 'zh' ? `本次预测使用 IPCA K=1 因子 ${data.ziwei.factor_value.toFixed(4)}，因子日期 ${data.ziwei.factor_date}。` : `IPCA K=1: ${data.ziwei.factor_value.toFixed(4)} from ${data.ziwei.factor_date}; used in this price forecast.`)
      : (language === 'zh' ? `本次未使用 IPCA 因子；最近因子距决策日 ${data.ziwei.factor_age_days} 天。` : `IPCA factor not used on this date; latest factor is ${data.ziwei.factor_age_days} days old.`);
    $('jun-status').textContent = data.jun.native_factor_used
      ? (language === 'zh' ? '本次预测有可用的新闻因子评分。' : 'A scored news factor was available for this forecast.')
      : (language === 'zh' ? '本次电价预测未使用 Jun 的正式新闻因子。' : 'No scored Jun factor entered this price forecast.');
    const list = $('selected-domains');
    list.replaceChildren();
    for (const item of (dayIndex === 0 ? data.lutao.selected : [])) {
      const row = document.createElement('div');
      row.className = 'factor-item';
      const name = document.createElement('b');
      name.textContent = language === 'zh' ? item.name : (commodityNames[item.code] || item.code);
      const area = document.createElement('span');
      area.textContent = language === 'zh' ? item.sector : (sectorAreas[item.sector] || item.sector);
      row.append(name, area);
      list.append(row);
    }
    if (dayIndex > 0 || !data.lutao.selected.length) {
      const row = document.createElement('div');
      row.className = 'factor-item';
      row.textContent = dayIndex > 0
        ? (language === 'zh' ? '该交割日没有匹配的筛选结果。' : 'No matched screening result for this delivery day.')
        : (language === 'zh' ? '该决策日没有筛出商品。' : 'No commodity selected for this decision date.');
      list.append(row);
    }
    $('lutao-status').textContent = dayIndex > 0
      ? (language === 'zh' ? '筛选结果仅对应次日；该交割日没有匹配结果。' : 'Screening output covers D+1 only; no matched screening result for this later delivery day.')
      : (data.lutao.screening_available
          ? (language === 'zh' ? '这些领域提供相关背景，未直接进入本次电价预测。' : 'Screening applies to the next delivery day. It provides related context, not a direct input to this price forecast.')
          : (language === 'zh' ? '该决策日没有筛选结果。' : 'No screening result is available for this decision date.'));
  } catch (error) {
    $('ziwei-status').textContent = error.message;
    $('jun-status').textContent = '';
    $('lutao-status').textContent = '';
  }
}

async function updateAnalysis() {
  const button = $('update-analysis');
  const demand = Number($('demand').value);
  const penalty = Number($('penalty').value);
  if (!Number.isFinite(demand) || demand < 1 || demand > 10000) {
    $('load-status').textContent = language === 'zh' ? '请输入 1 至 10,000 MWh 的预计用电量。' : 'Enter demand between 1 and 10,000 MWh.';
    return;
  }
  if (!Number.isFinite(penalty) || penalty < 0 || penalty > 500) {
    $('load-status').textContent = language === 'zh' ? '请输入 0 至 500 元/MWh 的偏差费用。' : 'Enter a deviation charge between 0 and 500.';
    return;
  }
  const query = new URLSearchParams({origin: $('origin').value, demand: String(demand), risk: $('risk').value, penalty: String(penalty)});
  button.disabled = true;
  $('load-status').textContent = language === 'zh' ? '正在计算七日采购方案…' : 'Calculating seven purchase plans…';
  try {
    const response = await fetch('/api/decision?' + query.toString(), {cache: 'no-store'});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'The calculation failed');
    run = result;
    dayIndex = 0;
    $('origin-window').textContent = deckMode
      ? 'Latest published result and earlier decision dates'
      : (run.run_kind === 'published_week'
          ? `Market data through ${run.meta.data_update_date} · forecast to ${run.daily_schedule[6].target_date}`
          : `Seven forecast days after ${run.origin_date}`);
    render();
    updateFactors(run.origin_date);
    $('load-status').textContent = '';
  } catch (error) {
    $('load-status').textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

$('origin').onchange = updateAnalysis;
$('update-analysis').onclick = updateAnalysis;
fetch('/api/dates', {cache: 'no-store'}).then(response => response.json()).then(data => {
  availableDates = data;
  relabelDates();
  return updateAnalysis();
}).catch(error => {
  $('load-status').textContent = (language === 'zh' ? '无法加载日期：' : 'Could not load dates: ') + error.message;
});
