/* Jun's factor evidence and paired volatility forecasts inside the shared desk. */
(() => {
  const panel = document.createElement('div');
  panel.id = 'jun-news-content';
  let activeCurrent = () => false;
  let activeView = 'source';
  let catalogData;
  let requestVersion = 0;
  let factorVersion = 0;
  let revealed = false;
  let factorRecord;
  const selected = {date: '2026-09-17', station: '东莞则徐站', model: 'har_weather', factor: '2025-08-08', domain: 'crude_oil', channel: 'price_outlook'};
  const el = id => document.getElementById(id);
  const zh = () => document.documentElement.lang.startsWith('zh');
  const tr = (cn, en) => zh() ? cn : en;
  const safe = value => escapeHtml(value);
  const number = value => Number(value).toLocaleString(zh() ? 'zh-CN' : 'en-US', {maximumFractionDigits: 2});
  const domains = {electricity:'电力',thermal_coal:'动力煤',natural_gas:'天然气',crude_oil:'原油',primary_aluminium:'电解铝',steel:'钢材'};
  const channels = {price_outlook:'价格预期',demand_outlook:'需求预期',supply_tightness:'供应松紧',policy_uncertainty:'政策不确定性',supply_disruption_risk:'供应中断风险',market_disagreement:'观点分歧',buyer_participation:'买方意愿'};
  const options = (values, chosen) => values.map(value => `<option value="${safe(value)}" ${value === chosen ? 'selected' : ''}>${safe(value)}</option>`).join('');

  function displayFactor() {
    if (!factorRecord || !activeCurrent()) return;
    const record = factorRecord;
    const key = selected.domain + '.' + selected.channel;
    const value = record.fields[key];
    const label = (group, name) => zh() ? group[name] || name : name.replaceAll('_',' ');
    const observed = Object.values(record.fields).filter(v => v !== null).length;
    el('news-factor-summary').textContent = `${record.target_date} · ${tr('六领域 × 七通道','Six domains × seven channels')} · ${observed}/42 ${tr('项有评分','scored fields')}`;
    const rows = Object.entries(record.fields).filter(([field]) => field.startsWith(selected.domain + '.')).map(([field, score]) => {
      const channel = field.split('.')[1];
      return `<tr${field === key ? ' style="background:#f3ead7;font-weight:bold"' : ''}><td>${safe(label(channels,channel))}</td><td>${score === null ? '—' : number(score)}</td></tr>`;
    }).join('');
    el('news-fields').innerHTML = `<div class="tablewrap"><table><thead><tr><th>${tr('通道','Channel')}</th><th>${tr('评分','Score')}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    const missing = record.evidence.missing_reasons?.[key];
    const absent = tr('该日该信号没有合格评分。','This signal has no eligible score on this date.');
    el('news-source').innerHTML = `<h3>${safe(label(domains,selected.domain))} / ${safe(label(channels,selected.channel))}</h3><div style="font-size:36px;font-weight:bold;color:#a27c2c">${value === null ? '—' : number(value)}</div><p>${value === null ? absent : tr('归一化语义评分，无量纲','Normalized semantic score, unitless')}</p>`;
    const oil = record.oil_case;
    if (oil && key === 'crude_oil.price_outlook') {
      const source = oil['原文来源'];
      const url = /^https?:\/\//.test(source['原文链接']) ? source['原文链接'] : '';
      el('news-source').innerHTML += `<blockquote>${safe(oil['原句'])}</blockquote><p>${tr('等级 −1 × 权重 1 ÷ 2 = −0.50','Grade −1 × weight 1 ÷ 2 = −0.50')}</p><details><summary>${tr('展开原文及时间依据','Source and time evidence')}</summary><p>${safe(source['标题'])}</p><p>${tr('研报署期','Report date')} ${safe(source['署期'])}</p><p>${tr('存档副本时间','Archived copy timestamp')} ${safe(source['现存版本可证时间'])}</p><p>${tr('历史版本未经验证，日度值使用回放时间约定。','Historical source availability is unverified; the daily value follows the replay timing convention.')}</p>${url ? `<a href="${safe(url)}" target="_blank" rel="noopener noreferrer">${tr('打开原文','Open report')}</a>` : ''}</details>`;
    } else {
      const count = (record.evidence.member_version_ids || []).length;
      el('news-source').innerHTML += `<p>${tr('当日证据索引包含','The dated evidence index contains')} ${count} ${tr('个文档版本','document versions')} · ${tr('该领域和通道的原文段落尚未随包提供。','The handoff does not include a passage for this selected field.')}</p>`;
    }
    const metadata = [record.metadata.factor_date, record.metadata.assumed_available_at].filter(Boolean).map(safe).join(' · ');
    el('news-source').innerHTML += `<details><summary>${tr('查看日期与证据索引','Date and evidence index')}</summary><p>${metadata}</p>${missing ? `<p>${safe(missing)}</p>` : ''}<pre style="white-space:pre-wrap;overflow-wrap:anywhere">${safe(JSON.stringify(record.evidence.member_version_ids || [],null,2))}</pre></details>`;
  }

  function renderReplay(record) {
    const rows = [[tr('无文本基线','Without text'), record.baseline], [tr('加入文本','With text'), record.text]];
    if (record.revealed) rows.push([tr('实测波动','Observed volatility'), record.actual]);
    const maximum = Math.max(...rows.map(row => row[1]), 1);
    el('news-chart').innerHTML = rows.map(([label,value]) => `<div style="margin:22px 0"><div style="display:flex;justify-content:space-between;margin-bottom:8px"><b>${label}</b><b>${number(value)} ${tr('元/MWh','CNY/MWh')}</b></div><div style="height:24px;background:#f1efeb"><div style="width:${100*value/maximum}%;height:100%;background:${label === tr('实测波动','Observed volatility') ? '#a27c2c' : '#2c4053'}"></div></div></div>`).join('');
    el('news-cutoff').textContent = `${record.city} / ${record.station} · ${record.date} · ${tr('信息截点','Input cutoff')} ${record.cutoff}`;
    el('news-errors').innerHTML = record.revealed ? `<h3>${tr('绝对预测误差','Absolute forecast error')}</h3><p>${tr('基线','Baseline')} ${number(record.baseline_error)} / ${tr('加入文本','With text')} ${number(record.text_error)} ${tr('元/MWh','CNY/MWh')}</p><p>${record.text_error <= record.baseline_error ? tr('误差减少','Error reduced by') : tr('误差增加','Error increased by')} ${number(Math.abs(record.baseline_error-record.text_error))} ${tr('元/MWh','CNY/MWh')}</p>` : '';
    el('news-reveal').disabled = record.revealed;
  }

  async function fetchReplay() {
    const version = ++requestVersion;
    el('news-chart').innerHTML = '';
    el('news-errors').innerHTML = '';
    el('news-cutoff').textContent = tr('读取预测记录…','Loading forecast record…');
    el('news-reveal').disabled = true;
    try {
      const query = new URLSearchParams({date:selected.date,station:selected.station,model:selected.model,reveal:String(revealed)});
      const record = await getJSON('/api/news/replay?' + query);
      if (version === requestVersion && activeCurrent()) renderReplay(record);
    } catch (error) {
      if (version === requestVersion && activeCurrent()) el('news-cutoff').textContent = error.message;
    }
  }

  async function fetchFactors() {
    const version = ++factorVersion;
    factorRecord = null;
    el('news-fields').innerHTML = '';
    el('news-source').innerHTML = '';
    try {
      const record = await getJSON('/api/news/factors?date=' + selected.factor);
      if (version !== factorVersion || !activeCurrent()) return;
      factorRecord = record;
      displayFactor();
    } catch (error) {
      if (version === factorVersion && activeCurrent()) el('news-source').textContent = error.message;
    }
  }

  function render() {
    if (!catalogData || !panel.isConnected || !activeCurrent()) return;
    panel.innerHTML = `<div class="cases" style="margin-bottom:20px"><button class="secondary" id="jun-source-tab">${tr('语义评分与原文','Scores and source evidence')}</button><button class="secondary" id="jun-replay-tab">${tr('波动预测与复盘','Volatility forecast review')}</button></div>
      <div class="grid" style="grid-template-columns:1fr"><div class="box"><h2>${tr('语义因子与原文','Semantic factors and source evidence')}</h2><p>${tr('2025年日度语义档案，可切换365个目标日、六个领域和七个通道。','2025 daily semantic archive: 365 target dates, six domains and seven channels.')}</p><div class="controls"><label>${tr('因子目标日','Factor target date')}<select id="news-factor-date">${options(catalogData.factor_dates,selected.factor)}</select></label><label>${tr('领域','Domain')}<select id="news-domain">${Object.keys(domains).map(key=>`<option value="${key}" ${key===selected.domain?'selected':''}>${safe(zh()?domains[key]:key.replaceAll('_',' '))}</option>`).join('')}</select></label><label>${tr('通道','Channel')}<select id="news-channel">${Object.keys(channels).map(key=>`<option value="${key}" ${key===selected.channel?'selected':''}>${safe(zh()?channels[key]:key.replaceAll('_',' '))}</option>`).join('')}</select></label></div><p id="news-factor-summary"></p><div id="news-source" style="margin:22px 0"></div><div id="news-fields"></div><p>${tr('0表示已观测评分，—表示该字段缺少合格证据。','Zero is an observed score; — means no eligible evidence for the field.')}</p></div>
      <div class="box"><h2>${tr('波动预测复盘','Volatility forecast review')}</h2><div class="controls"><label>${tr('交割日','Delivery date')}<select id="news-date">${options(catalogData.dates,selected.date)}</select></label><label>${tr('物理站','Station')}<select id="news-station">${options(catalogData.stations,selected.station)}</select></label><label>${tr('模型设置','Model setting')}<select id="news-model">${options(catalogData.models,selected.model)}</select></label></div><p id="news-cutoff"></p><div id="news-chart"></div><button id="news-reveal" class="primary">${tr('揭示实测波动','Reveal observed volatility')}</button><div id="news-errors" aria-live="polite"></div><p>${tr('历史日内波动预测与实测记录，单位为元/MWh。','Reads frozen forecasts and observed records from Jun’s handoff. This view measures intraday volatility in CNY/MWh.')}</p></div></div>`;
    const boxes = panel.querySelectorAll('.grid > .box');
    function selectView(view) {
      activeView = view;
      boxes[0].style.display = view === 'source' ? '' : 'none';
      boxes[1].style.display = view === 'replay' ? '' : 'none';
      el('jun-source-tab').setAttribute('aria-pressed', String(view === 'source'));
      el('jun-replay-tab').setAttribute('aria-pressed', String(view === 'replay'));
    }
    el('jun-source-tab').onclick = () => selectView('source');
    el('jun-replay-tab').onclick = () => selectView('replay');
    selectView(activeView);
    el('news-factor-date').onchange = event => {selected.factor = event.target.value; fetchFactors();};
    el('news-domain').onchange = event => {selected.domain = event.target.value; displayFactor();};
    el('news-channel').onchange = event => {selected.channel = event.target.value; displayFactor();};
    for (const [id,key] of [['news-date','date'],['news-station','station'],['news-model','model']]) {
      el(id).onchange = event => {selected[key]=event.target.value;revealed=false;fetchReplay();};
    }
    el('news-reveal').onclick = () => {revealed=true;fetchReplay();};
    fetchFactors();
    fetchReplay();
  }
  window.renderJunNews = async (body, context, current) => {
    activeCurrent = current;
    requestVersion++;
    factorVersion++;
    revealed = false;
    body.append(panel);
    if (!catalogData) catalogData = await getJSON('/api/news/catalog');
    if (current()) render();
  };
})();
