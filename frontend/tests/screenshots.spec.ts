import { expect, test, type BrowserContext, type Page } from '@playwright/test';

const base = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8081';
const OUT = '../docs/screenshots';

async function authenticate(page: Page, context: BrowserContext) {
  const email = 'screenshot-' + Date.now() + '-' + Math.floor(Math.random() * 10000) + '@example.com';
  await page.request.post(base + '/api/v1/auth/register', {
    data: { email: email, password: 'Screenshot-secure-123' },
  });
  const login = await page.request.post(base + '/api/v1/auth/login', {
    data: { email: email, password: 'Screenshot-secure-123' },
  });
  const cookie = login.headers()['set-cookie'].split(';')[0];
  await context.setExtraHTTPHeaders({ cookie: cookie });
}

async function waitForClick(context: BrowserContext, shortCode: string) {
  for (let i = 0; i < 20; i++) {
    const analytics = await context.request.get(base + '/api/v1/analytics/urls/' + shortCode);
    if ((await analytics.json()).total_clicks >= 1) return;
    await new Promise(r => setTimeout(r, 500));
  }
}

test('screenshots', async ({ page, context }) => {
  await authenticate(page, context);
  await page.goto(base);

  await page.screenshot({ path: OUT + '/dashboard.png', fullPage: true });

  await page.getByRole('link', { name: 'Shorten', exact: true }).click();
  const shotAlias = 'screenshot-link-' + Date.now();
  await page.getByLabel('Destination URL').fill('https://example.com/docs/distributed-systems');
  await page.getByLabel(/Custom alias/).fill(shotAlias);
  await page.getByRole('button', { name: /Generate short link/ }).click();
  const createResp = await page.waitForResponse('**/api/v1/urls');
  console.log('SCREENSHOT_CREATE', createResp.status(), await createResp.text());
  await expect(page.getByText('LINK DEPLOYED')).toBeVisible({ timeout: 10000 });
  await page.screenshot({ path: OUT + '/shorten-success.png', fullPage: true });

  const link = await page.getByRole('link', { name: '/' + shotAlias }).getAttribute('href');
  const shortCode = new URL(link!).pathname.slice(1);
  await page.request.get(base + '/' + shortCode);
  await waitForClick(context, shortCode);

  await page.getByRole('link', { name: 'View analytics' }).click();
  await expect(page).toHaveURL(new RegExp('/analytics/' + shortCode + '$'));
  await page.screenshot({ path: OUT + '/analytics.png', fullPage: true });

  await page.getByRole('link', { name: 'Links', exact: true }).click();
  await expect(page.getByText('/screenshot-link')).toBeVisible();
  await page.screenshot({ path: OUT + '/links.png', fullPage: true });

  await page.goto(base + '/api/docs');
  await page.screenshot({ path: OUT + '/api-docs.png', fullPage: true });
});
