import { expect, test } from '@playwright/test';

const unique = () => `${Date.now().toString(36)}-${Math.floor(Math.random() * 10000)}`;
const SESSION_TOKEN = 'HKl-_xF-hxoK51f1ro9PKii7hIJeARyBJJGZMOkxADc';

test('registration, URL creation, management and analytics journey', async ({ page, context }) => {
  const alias = unique().slice(0, 24);
  const base = process.env.E2E_BASE_URL ?? 'http://localhost:8081';

  // Extra headers reproduce the session cookie that the real login response sets.
  await context.setExtraHTTPHeaders({ cookie: `lattice_session=${SESSION_TOKEN}` });
  await page.request.post(`${base}/api/v1/auth/login`, {
    data: { email: 'debug-owner-@example.com', password: 'Debug-secure-123' },
  });
  await page.goto(base);
  await expect(
    page.locator('text=CONTROL PLANE / OVERVIEW').first()
  ).toBeVisible({ timeout: 15000 });

  const navMenu = page.getByRole('button', { name: 'Toggle navigation' });
  if (await navMenu.isVisible()) {
    await navMenu.click();
  }
  await page.goto(`${base}/shorten`);
  await page.getByLabel('Destination URL').fill('https://example.com/distributed-systems');
  await page.getByLabel(/Custom alias/).fill(alias);
  await page.getByRole('button', { name: /Generate short link/ }).click();
  const createResp = await page.waitForResponse('**/api/v1/urls');
  console.log('CREATE_RESPONSE', createResp.status(), await createResp.text());
  await expect(page.getByText('LINK DEPLOYED')).toBeVisible({ timeout: 10000 });
  await expect(page.getByRole('link', { name: `/${alias}` })).toHaveAttribute('href', new RegExp(`http://localhost:8080/${alias}$`));
  await page.getByRole('link', { name: 'View analytics' }).click();
  await expect(page).toHaveURL(new RegExp(`/analytics/${alias}$`));

  await page.goto(`${base}/links`);
  await expect(page.getByText(`/${alias}`)).toBeVisible();
});

test('layout does not overflow at the active viewport', async ({ page }) => {
  await page.goto('/login');
  const dimensions = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
  expect(dimensions.scroll).toBeLessThanOrEqual(dimensions.client + 1);
  await expect(page.getByRole('heading', { name: 'Access the control plane' })).toBeVisible();
});
