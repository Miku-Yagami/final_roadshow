// Run with Playwright installed and a local preview already running.
// ROADSHOW_URL=http://127.0.0.1:8767 node tests/desk-flow.cjs
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const base = process.env.ROADSHOW_URL || 'http://127.0.0.1:8767';
(async () => {
  const browser = await chromium.launch(process.env.CHROME_BIN ? {executablePath: process.env.CHROME_BIN} : {});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const errors = [], reviews = [];
    page.setDefaultTimeout(5000);
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', r => { if (r.url().includes('/api/after?')) reviews.push(r.url()); });
    await page.goto(base+'/?lang=zh');
    await page.getByRole('button',{name:'跟随案例演示'}).click();
    await page.waitForFunction(() => document.querySelector('#origin').value === '2026-09-15'
      && document.querySelector('#schedule').rows.length===7);
    await page.fill('#demand','150');
    assert.match(await page.innerText('#status'),/未计算|待计算|重新计算/);
    assert.equal(await page.locator('#plan-results').isVisible(),false);
    await page.click('#run');
    await page.waitForFunction(()=>document.getElementById('ahead-volume').textContent.includes('150'));
    assert.equal(await page.locator('#plan-results').isVisible(),true);
    assert.equal(reviews.length,0);
    assert.match(await page.innerText('#change-copy'), /45,810.64/);
    await page.getByRole('button',{name:'恢复上次参数'}).click();
    await page.waitForFunction(()=>document.getElementById('cost').textContent==='¥45,810.64');
    assert.equal(await page.inputValue('#demand'),'100');
    await page.locator('#day-ticks button').nth(2).click();
    assert.match(await page.innerText('#delivery-day'), /9月18日/);
    await page.click('#tour-next');
    await page.getByRole('button',{name:/SC.*原油/}).click();
    assert.match(await page.innerText('#quote-detail'), /4.35%/);
    assert.equal(new URL(page.url()).searchParams.get('topic'),'sources');
    assert.equal(new URL(page.url()).searchParams.get('symbol'),'SC');
    await page.getByRole('button',{name:'对照预测',exact:true}).click();
    await page.waitForSelector('#answer-body .comparison');
    assert.equal(reviews.length,0);
    await page.click('#tour-next');
    await page.waitForSelector('#answer-body .comparison');
    assert.equal(reviews.length,1);
    assert.match(await page.innerText('#answer-body'),/26.66[\s\S]*10.75/);
    await page.click('#tour-next');
    await page.waitForSelector('#answer-body .comparison');
    assert.match(await page.innerText('#answer-body'),/100 MWh/);
    await page.click('#tour-prev');
    await page.click('#tour-close');
    await page.selectOption('#market-date','2026-04-14');
    await page.waitForSelector('#rank-table');
    assert.equal(await page.locator('#answer-body .comparison').count(),0);
    await page.getByRole('button',{name:'新闻信号',exact:true}).click();
    await page.waitForSelector('#jun-source-tab');
    assert.match(await page.innerText('#jun-source-tab'),/语义/);
    await page.click('#language');
    await page.waitForSelector('#jun-source-tab');
    assert.match(await page.innerText('#jun-source-tab'),/Scores/);
    await page.setViewportSize({width:390,height:844});
    await page.emulateMedia({ reducedMotion:'reduce' });
    for (const view of ['home','desk','evidence','review','mcp']) {
      await page.click('.nav[data-page="'+view+'"]');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth),true, view);
    }
    assert.deepEqual(errors,[]);
    console.log('Purchase flow passed');
  } finally { await browser.close(); }
})().catch(err=>{console.error(err); process.exitCode=1;});
