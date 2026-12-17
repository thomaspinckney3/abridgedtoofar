// Run through test_account_ui.py: it supplies a throwaway server and accounts.
const {test, before, after, beforeEach, afterEach} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

const baseURL = process.env.FORAGE_UI_TEST_URL;
assert.equal(new URL(baseURL).hostname, '127.0.0.1');
const password = 'review-token-for-tests';
let browser, context, page, errors;

before(async () => {
  browser = await chromium.launch({
    executablePath: process.env.FORAGE_TEST_CHROME || undefined,
    args: ['--no-sandbox'],
  });
});
after(async () => { await browser?.close(); });
beforeEach(async () => {
  context = await browser.newContext({baseURL, viewport: {width: 1440, height: 900}});
  page = await context.newPage();
  errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/b/testbook?c=001');
  await page.locator('#p-0').waitFor();
});
afterEach(async () => {
  await context.close();
  assert.deepEqual(errors, []);
});

async function header(text, target = page) {
  await target.waitForFunction(text => document.getElementById('session-btn').textContent === text, text);
}
async function signin(username = 'alice', pass = password, target = page) {
  await target.locator('#session-btn').click();
  await target.locator('#signin-username').fill(username);
  await target.locator('#signin-password').fill(pass);
  await target.locator('#signin-submit').click();
}
async function signout(target = page) {
  await target.locator('#session-btn').click();
  await target.getByRole('dialog', {name: 'Your account', exact: true})
    .getByRole('button', {name: 'Sign out', exact: true}).click();
  await header('Sign in to comment', target);
}
async function returnToTab(target = page) {
  await target.evaluate(() => window.dispatchEvent(new Event('focus')));
}
async function blockSessionReads() {
  await page.route('**/api/session', route => route.request().method() === 'GET'
    ? route.abort() : route.continue());
}

test('login/logout update header and admin controls even if session reads fail', async () => {
  await blockSessionReads();
  let navigations = 0;
  page.on('framenavigated', () => navigations++);
  await signin('admin', 'admin-token-for-tests');
  await header('Admin · Administrator');
  assert(await page.locator('#users-btn').isVisible());
  await page.getByRole('button', {name: 'Export feedback', exact: true}).waitFor();
  assert.equal(await page.locator('#signin-password').inputValue(), '');
  await signout();
  assert.equal(await page.locator('#users-btn').isVisible(), false);
  await page.waitForFunction(() => !document.querySelector('.rail-tools')?.textContent.includes('Export feedback'));
  assert.equal(navigations, 0, 'Signing in or out should not reload the document');
});

test('incorrect credentials stay in sign-in; successful retry updates the header', async () => {
  await signin('alice', 'incorrect');
  await page.locator('#signin-error:not([hidden])').waitFor();
  assert.equal(await page.locator('#signin-error').textContent(), 'Incorrect username or password.');
  await header('Sign in to comment');
  await page.locator('#signin-password').fill(password);
  await page.locator('#signin-submit').click();
  await header('Reviewer · alice');
  assert.equal(await page.locator('#users-btn').isVisible(), false);
});

test('an unavailable startup session still allows reading and signing in', async () => {
  await blockSessionReads();
  await page.goto('/');
  await page.locator('.book-card').waitFor();
  await header('Sign in to comment');
  await page.getByText('Could not check your sign-in. Try signing in again.', {exact: true}).waitFor();
  await signin();
  await header('Reviewer · alice');
  await page.waitForFunction(() => {
    const intro = document.querySelector('.index-head');
    return intro && !intro.textContent.includes('Sign in when');
  });
});

test('failed sign-out keeps the account visible and allows retry', async () => {
  await signin();
  await header('Reviewer · alice');
  await page.route('**/api/session', route => route.request().method() === 'DELETE'
    ? route.fulfill({status: 503, json: {detail: 'Temporarily unavailable.'}}) : route.continue());
  await page.locator('#session-btn').click();
  const account = page.getByRole('dialog', {name: 'Your account', exact: true});
  await account.getByRole('button', {name: 'Sign out', exact: true}).click();
  await account.getByText('Temporarily unavailable.', {exact: true}).waitFor();
  await header('Reviewer · alice');
  await page.unroute('**/api/session');
  await account.getByRole('button', {name: 'Sign out', exact: true}).click();
  await header('Sign in to comment');
});

test('repeated submit cannot create overlapping login requests', async () => {
  let release, requests = 0;
  const gate = new Promise(resolve => { release = resolve; });
  await page.route('**/api/session', async route => {
    if (route.request().method() !== 'POST') return route.continue();
    requests++;
    await gate;
    await route.continue();
  });
  await signin();
  await page.evaluate(() => {
    const form = document.getElementById('signin-form');
    form.dispatchEvent(new SubmitEvent('submit', {bubbles: true, cancelable: true}));
  });
  assert(await page.locator('#signin-submit').isDisabled());
  release();
  await header('Reviewer · alice');
  assert.equal(requests, 1);
});

test('a delayed anonymous session response cannot undo a successful login', async () => {
  let release, captured;
  const gate = new Promise(resolve => { release = resolve; });
  const waiting = new Promise(resolve => { captured = resolve; });
  await page.route('**/api/session', async route => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    captured();
    await gate;
    await route.fulfill({response});
  });
  await returnToTab();
  await waiting;
  await signin();
  await header('Reviewer · alice');
  release();
  await page.evaluate(async () => { await returningSession; });
  await header('Reviewer · alice');
  assert.equal((await (await context.request.get('/api/session')).json()).role, 'reviewer');
});

test('a delayed authenticated session response cannot undo sign-out', async () => {
  await signin();
  await header('Reviewer · alice');
  let release, captured;
  const gate = new Promise(resolve => { release = resolve; });
  const waiting = new Promise(resolve => { captured = resolve; });
  await page.route('**/api/session', async route => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    captured();
    await gate;
    await route.fulfill({response});
  });
  await returnToTab();
  await waiting;
  await signout();
  release();
  await page.evaluate(async () => { await returningSession; });
  await header('Sign in to comment');
});

test('returning tabs notice shared-cookie login/logout and preserve unsent notes', async () => {
  const other = await context.newPage();
  await other.goto('/');
  await other.locator('.book-card').waitFor();
  await signin('alice', password, other);
  await header('Reviewer · alice', other);
  await returnToTab();
  await header('Reviewer · alice');
  await page.getByRole('button', {name: 'Chapter note', exact: true}).click();
  const draft = page.locator('.scope-composer textarea');
  await draft.fill('Keep my unfinished review.');
  await signout(other);
  await returnToTab();
  await header('Sign in to comment');
  assert.equal(await draft.inputValue(), 'Keep my unfinished review.');
  await page.getByText('Your sign-in changed. Your unsent text is still here.', {exact: true}).waitFor();
});

test('terms refresh also updates the header after a different tab signs out', async () => {
  await signin();
  await header('Reviewer · alice');
  await page.getByRole('button', {name: 'Chapter note', exact: true}).click();
  const draft = page.locator('.scope-composer textarea');
  await draft.fill('Retain this review after session expiry.');
  assert.equal((await context.request.delete('/api/session')).status(), 200);
  await page.locator('.scope-composer').getByRole('button', {name: 'Add note', exact: true}).click();
  await header('Sign in to comment');
  assert.equal(await draft.inputValue(), 'Retain this review after session expiry.');
});

test('account choices, password validation/change, keyboard and mobile layouts', async () => {
  await signin();
  await header('Reviewer · alice');
  await page.locator('#session-btn').click();
  const account = page.getByRole('dialog', {name: 'Your account', exact: true});
  assert.equal(await account.locator('input[type=password]').count(), 0);
  assert.match(await account.textContent(), /alice · Reviewer/);
  for (const colorScheme of ['light', 'dark']) {
    await page.emulateMedia({colorScheme});
    for (const width of [320, 390, 768, 1440]) {
      await page.setViewportSize({width, height: 900});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      const bounds = await account.boundingBox();
      assert(bounds.x >= 0 && bounds.x + bounds.width <= width);
    }
  }
  await account.getByRole('button', {name: 'Change password', exact: true}).click();
  const change = page.getByRole('dialog', {name: 'Change password', exact: true});
  await change.getByLabel('Current password', {exact: true}).fill(password);
  const nextPassword = 'temporary browser test password';
  await change.getByLabel('New password', {exact: true}).fill(nextPassword);
  await change.getByLabel('Confirm new password', {exact: true}).fill('a mismatched test password');
  await change.getByRole('button', {name: 'Change password', exact: true}).click();
  await change.getByText('Passwords do not match.', {exact: true}).waitFor();
  await change.getByLabel('Confirm new password', {exact: true}).fill(nextPassword);
  await change.getByRole('button', {name: 'Change password', exact: true}).click();
  await change.waitFor({state: 'detached'});
  await header('Reviewer · alice');
  await signout();
  await signin('alice', nextPassword);
  await header('Reviewer · alice');
  await page.locator('#session-btn').click();
  await page.keyboard.press('Escape');
  await account.waitFor({state: 'detached'});
  assert.equal(await page.evaluate(() => document.activeElement.id), 'session-btn');
});
