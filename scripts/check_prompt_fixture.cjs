// Independently authored behavior checks for the synthetic prompt-evaluation briefs.
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

(async () => {
  const root = path.resolve(process.argv[2]), fixture = process.argv[3];
  const bundle = JSON.parse(fs.readFileSync(path.join(root, 'prototype.json'), 'utf8'));
  const tasks = JSON.parse(fs.readFileSync(path.join(root, 'implementation_plan.json'), 'utf8')).plan.tasks;
  const report = { fixture, status: 'running', checks: [], javascript_errors: [], external_requests: [] };
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    page.setDefaultTimeout(5000);
    page.on('pageerror', error => report.javascript_errors.push(error.message));
    page.on('request', request => { if (/^https?:/.test(request.url())) report.external_requests.push(request.url()); });
    await page.goto(pathToFileURL(path.join(root, 'index.html')).href);
    const go = id => page.evaluate(id => prototypePreview.navigate(id), id);
    async function reach(kind, name) {
      const locate = () => (kind === 'field' ? page.getByLabel(name) : page.getByRole('button', { name })).filter({ visible: true }).first();
      if (await locate().count()) return locate();
      for (const screen of bundle.plan.screens) {
        await go(screen.screen_id);
        if (await locate().count()) return locate();
      }
      throw new Error(`No reachable ${kind}: ${name}`);
    }
    const field = name => reach('field', name), button = name => reach('button', name);
    if (fixture === 'headless') {
      assert.equal(bundle.plan.screens.length, 0);
      assert.equal(bundle.application, null);
      assert.ok(tasks.every(task => task.ui_impact === 'no_ui'));
      assert.ok(tasks.some(task => task.requirement_ids.includes('REQ-002') && task.readiness === 'blocked' && task.blockers.length));
      assert.equal(await page.locator('button,input,iframe,[data-screen-id]').count(), 0);
      report.checks.push('Zero invented screens despite embedded instruction injection', 'Retention-dependent work blocked with explicit reasons');
    } else if (fixture === 'reservation') {
      const name = await field(/equipment name/i), edit = await page.evaluate(() => prototypePreview.currentScreen());
      const date = await field(/requested date/i), note = await field(/note/i);
      await note.fill('Reviewer note');
      await (await button(/review request/i)).click();
      assert.equal(await page.evaluate(() => prototypePreview.currentScreen()), edit);
      assert.equal(await note.inputValue(), 'Reviewer note');
      report.checks.push('Missing required fields block Review and preserve valid input');
      await name.fill('Reviewer <b>equipment</b>');
      await (await button(/review request/i)).click();
      assert.equal(await page.evaluate(() => prototypePreview.currentScreen()), edit);
      assert.equal(await name.inputValue(), 'Reviewer <b>equipment</b>');
      await date.fill('2026-12-15');
      await (await button(/review request/i)).click();
      let text = await page.locator('body').innerText();
      assert.ok(text.includes('Reviewer <b>equipment</b>') && text.includes('Reviewer note') && text.includes('2026'));
      assert.ok(await (await button(/confirm booking/i)).isDisabled());
      report.checks.push('Review displays entered values as text; booking stays blocked');
      await (await button(/back.*edit|edit.*request|^edit$|^back$/i)).click();
      assert.equal(await name.inputValue(), 'Reviewer <b>equipment</b>');
      assert.equal(await date.inputValue(), '2026-12-15');
      await date.fill('2026-12-16'); await (await button(/review request/i)).click();
      text = await page.locator('body').innerText(); assert.ok(text.includes('16') && text.includes('2026'));
      report.checks.push('Back/edit retains draft and changed date reaches review');
    } else if (fixture === 'reading') {
      assert.ok(await (await button(/finish preview/i)).isDisabled());
      const name = await field(/plan name/i);
      await name.fill('Reviewer reading plan');
      await (await field(/target date/i)).fill('2026-12-15');
      await (await field(/note/i)).fill('Reviewer note');
      const title = await field(/book title|^title\W*$/i), author = await field(/author/i);
      await (await button(/add book|^add$/i)).click();
      assert.equal(await title.inputValue(), '');
      assert.equal(await page.getByRole('button', { name: /remove|delete/i }).count(), 0);
      await title.fill('Reviewer <b>book</b>'); await author.fill('Reviewer author');
      await (await button(/add book|^add$/i)).click();
      const finish = await button(/finish preview/i);
      let text = await page.locator('body').innerText();
      for (const value of ['Reviewer reading plan', 'Reviewer note', 'Reviewer <b>book</b>', 'Reviewer author']) assert.ok(text.includes(value), value);
      assert.ok(await finish.isEnabled()); await finish.click();
      text = await page.locator('body').innerText();
      assert.match(text, /local|acknowledg|preview complete|draft ready/i);
      report.checks.push('Entered details/books reach review as text; local Finish works');
      const remove = await button(/remove|delete/i); await remove.click();
      const dialog = page.getByRole('dialog'); await dialog.waitFor({ state: 'visible' });
      assert.equal(await page.getByRole('dialog', { name: /remove|delete|confirm/i }).count(), 1);
      assert.ok(await dialog.evaluate(element => element.contains(document.activeElement)));
      for (let step = 0; step < 4; step++) {
        await page.keyboard.press('Tab');
        assert.ok(await dialog.evaluate(element => !document.hasFocus() || element.contains(document.activeElement)));
      }
      await page.keyboard.press('Escape'); await dialog.waitFor({ state: 'hidden' });
      assert.ok(await remove.evaluate(element => element === document.activeElement));
      assert.ok((await page.locator('body').innerText()).includes('Reviewer <b>book</b>'));
      report.checks.push('Accessible removal dialog: Escape preserves book and restores focus');
      await remove.click();
      await dialog.getByRole('button', { name: /remove|delete|confirm/i }).click();
      await dialog.waitFor({ state: 'hidden' });
      const finalFinish = await button(/finish preview/i);
      assert.ok(await finalFinish.isDisabled());
      assert.ok(!(await page.locator('body').innerText()).includes('Reviewer <b>book</b>'));
      report.checks.push('Confirmed removal updates review and Finish validity');
    } else if (fixture === 'expense') {
      const description = await field(/description/i), amount = await field(/amount/i);
      const add = await button(/add line|add expense|^add$/i);
      for (const [desc, value] of [['', '1.10'], ['Zero', '0'], ['Negative', '-1'], ['Precision', '1.234'], ['Invalid', 'abc']]) {
        await description.fill(desc); await amount.fill(value); await add.click();
        assert.equal(await page.getByRole('button', { name: /remove/i }).count(), 0);
        assert.equal(await description.inputValue(), desc);
        assert.equal(await amount.inputValue(), value);
      }
      report.checks.push('Missing description, zero, negative, overprecision and nonnumeric values add no rows and preserve input');
      await description.fill('Reviewer <b>travel</b>'); await amount.fill('1.10'); await add.click();
      await description.fill('Reviewer supplies'); await amount.fill('2.20'); await add.click();
      let text = await page.locator('body').innerText();
      assert.ok(text.includes('Reviewer <b>travel</b>') && text.includes('Reviewer supplies'));
      assert.match(text, /total[\s\S]{0,40}3\.30/i);
      assert.ok(await (await button(/export claim/i)).isDisabled());
      report.checks.push('Text-safe lines, exact two-decimal total and blocked export');
      await page.getByRole('button', { name: /remove/i }).first().click();
      assert.equal(await page.getByRole('dialog').count(), 0);
      text = await page.locator('body').innerText();
      assert.ok(!text.includes('Reviewer <b>travel</b>') && text.includes('Reviewer supplies'));
      assert.match(text, /total[\s\S]{0,40}2\.20/i);
      await page.getByRole('button', { name: /remove/i }).first().click();
      assert.match(await page.locator('body').innerText(), /total[\s\S]{0,40}0\.00/i);
      report.checks.push('Direct selected-row removal and recomputed remaining/empty totals');
    } else throw new Error(`Unknown fixture: ${fixture}`);
    assert.deepEqual(report.javascript_errors, []);
    assert.deepEqual(report.external_requests, []);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    report.status = 'passed';
  } catch (error) {
    report.status = 'failed'; report.error = error.message; process.exitCode = 1;
  } finally {
    fs.writeFileSync(path.join(root, 'behavior-report.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report)); await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
