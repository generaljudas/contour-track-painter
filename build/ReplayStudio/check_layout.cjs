// Optional local layout and host-message checks. No game, helper or FFmpeg is invoked.
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');

const sizes = [[720, 550], [810, 548], [870, 670], [1024, 720], [1290, 825], [1366, 768], [1920, 1080]];

async function check() {
  const browser = await chromium.launch({channel:process.env.CONTOUR_TEST_CHANNEL || 'msedge', headless:true});
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.addInitScript(() => {
      window.ops = [];
      window.chrome.webview = {
        addEventListener(name, handler) { window.respond = data => handler({data}); },
        postMessage(msg) {
          window.ops.push(msg);
          queueMicrotask(() => {
            respond({busy:true});
            if (msg.action === 'doctor') respond({ffmpeg:'ffmpeg', audio:true, review:true});
            if (msg.action === 'roads') respond({roads:[{world:'DemoWorld',title:'Example road'}]});
            if (msg.action === 'testEncoder') respond({probe:{...msg, frames:45, signal:'BT.709 limited',
              codec:'h264_amf', max_miss_ms:.5, size:[1920,1080]}});
            if (msg.action === 'preview') respond({preview:{folder:'Test', world:msg.world, adds:['entry','enabled']}});
            if (msg.action === 'prepare') respond({ready:{folder:'Test',world:msg.world}});
            if (msg.action === 'status') respond({length:90, time:10, camera:'TvCamera', paused:false});
            respond({busy:false});
          });
        }
      };
    });
    await page.goto(pathToFileURL(path.join(__dirname,'desk.html')).href);
    await page.waitForFunction(() => window.readyForTest && !busy);
    const click = id => page.locator('#' + id).click();
    await page.selectOption('#roads','DemoWorld');
    await click('preview');
    await click('yes');
    assert.ok(await page.isDisabled('#probe'));
    await click('handoff');
    await click('probe');
    await click('bundle');
    await page.selectOption('#encoder','amd');
    await page.selectOption('#limit','60');
    await click('testEncoder');
    assert.equal(await page.textContent('#proofInfo'),'45 frames verified');
    await click('record');
    await click('yes');
    const roll = await page.evaluate(() => ops.find(r => r.action === 'roll'));
    assert.equal(roll.encoder,'amd');
    assert.equal(roll.capture_fps,60);
    assert.equal(roll.plan.shots.length,3);
    assert.equal(roll.handoff,true);
    await page.evaluate(() => {
      const shots = Array.from({length:100}, (_,i) => ({name:'roadside-camera-' + i, start:10.25, end:15.25,
        camera:['tv','sweep','crane','cockpit'][i%4], rate:i%4 === 0 ? 1 : .4}));
      respond({plan:{format:'contour-reel/1',world:'DemoWorld',length:90,shots}});
    });
    let cases = 0;
    for (const [width,height] of sizes) {
      await page.setViewportSize({width,height});
      for (const n of [0,25,98,99]) {
        await page.evaluate(n => select(n),n);
        const issues = await page.evaluate(n => {
          const problems = [];
          const area = $('roll').getBoundingClientRect();
          const selected = document.querySelector('#roll .current').getBoundingClientRect();
          if (selected.top<area.top-1 || selected.bottom>area.bottom+1) problems.push('lost selection');
          if (($('chart').clientHeight === 0) !== (n === 0 || n === 99)) problems.push('camera plot');
          if (document.body.scrollWidth>innerWidth || document.body.scrollHeight>innerHeight) problems.push('overflow');
          for (const el of document.querySelectorAll('main,main>.panel,#roll,#strip,button,select,label')) {
            if (el.clientWidth && el.scrollWidth>el.clientWidth+2) problems.push('width ' + (el.id||el.textContent));
          }
          for (const el of document.querySelectorAll('#roll button')) {
            if (el.scrollHeight>el.clientHeight+1) problems.push('height ' + el.textContent);
          }
          if (document.querySelector('main').getBoundingClientRect().bottom>document.querySelector('footer').getBoundingClientRect().top+1)
            problems.push('overlapping footer');
          return problems;
        },n);
        assert.deepEqual(issues, [], width+'×'+height+' shot '+n+' '+issues.join(', '));
        cases++;
      }
      for (const id of ['reviewTab','directTab','queueTab']) {
        await click(id);
        assert.equal(await page.getAttribute('#'+id,'aria-pressed'),'true');
        assert.equal(await page.evaluate(() => document.querySelector('main').scrollWidth <= innerWidth), true);
      }
    }
    assert.deepEqual(errors,[]);
    console.log(cases+' queue layouts, tab changes, encoder choice and mock recording handoff passed.');
  } finally { await browser.close(); }
}

check().catch(error => {console.error(error);process.exitCode=1;});
