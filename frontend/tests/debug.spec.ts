import { test, expect } from '@playwright/test';

test('debug document cookie', async ({ page, context }) => {
  await context.setExtraHTTPHeaders({ cookie: 'lattice_session=HKl-_xF-hxoK51f1ro9PKii7hIJeARyBJJGZMOkxADc' });
  await page.goto('http://127.0.0.1:8081/');
  const me = await page.waitForResponse('**/api/v1/auth/me');
  console.log('ME', me.status(), await me.text());
  console.log('URL', page.url());
  await page.screenshot({ path: 'debug-auth.png', fullPage: true });
  console.log('BODY', (await page.locator('body').innerText()).slice(0, 500));
  await expect(page.getByRole('heading', { name: /CONTROL PLANE \/ OVERVIEW/ })).toBeVisible();
});
