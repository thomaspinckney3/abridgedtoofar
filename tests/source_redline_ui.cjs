// Uses the real chapter API on a throwaway loopback server, with no provider calls.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

test('whole paragraph cuts are visible, red, searchable, and linkable', async () => {
  const baseURL = process.env.FORAGE_UI_TEST_URL;
  assert.equal(new URL(baseURL).hostname, '127.0.0.1');
  const browser = await chromium.launch({
    executablePath: process.env.FORAGE_TEST_CHROME || undefined,
    args: ['--no-sandbox'],
  });
  try {
    const page = await browser.newPage({baseURL, viewport: {width: 1440, height: 1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('/b/testbook?c=001&s=1');
    const cut = page.locator('[data-source-para="1"]');
    await cut.waitFor();
    assert.equal(await cut.count(), 1);
    assert(await cut.isVisible());
    assert.equal(await cut.locator('del').count(), 2);
    assert.equal(await cut.locator('ins').count(), 0);
    assert((await cut.innerText()).includes('another car'));
    assert.equal(await cut.locator('xpath=ancestor::details').count(), 0);
    await page.waitForFunction(() => document.activeElement.dataset.sourcePara === '1');
    const indices = await page.locator('#p-1 [data-source-para]').evaluateAll(
      nodes => nodes.map(n => n.dataset.sourcePara));
    assert.deepEqual(indices, ['1', '2', '3']);
    assert.equal(await page.locator('[data-source-para="2"] del').count(), 0);
    assert.equal(await page.locator('[data-source-para="3"] script').count(), 0);
    assert((await page.locator('[data-source-para="3"] del').first().textContent()).includes('<script>'));
    const deletionStyle = node => {
      const style = getComputedStyle(node);
      return [style.color, style.backgroundColor, style.textDecorationLine];
    };
    assert.deepEqual(await cut.locator('del').first().evaluate(deletionStyle),
      await page.locator('.diff-legend del').evaluate(deletionStyle));
    await page.locator('#chapter-search').fill('another car');
    assert.equal(await page.locator('.blocks > .block').count(), 1);
    assert(await cut.isVisible());
    await page.locator('#chapter-search').fill('');
    if (process.env.FORAGE_TEST_SCREENSHOT) {
      await page.screenshot({path: process.env.FORAGE_TEST_SCREENSHOT, fullPage: true});
    }
    await page.setViewportSize({width: 390, height: 844});
    assert(await cut.isVisible());
    assert.equal(await cut.locator('del').count(), 2);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
