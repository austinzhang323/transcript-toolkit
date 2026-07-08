import { expect, test } from '@playwright/test'

test('shows connected badge on load', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Transcript Toolkit' })).toBeVisible()
  await expect(page.getByText('Connected')).toBeVisible()
})
