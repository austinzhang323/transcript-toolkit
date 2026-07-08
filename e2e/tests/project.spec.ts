import { expect, test } from '@playwright/test'

test('shows valid project with SRT count', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText(/Loaded — \d+ \.srt file\(s\) under interviews\//)).toBeVisible()
})
