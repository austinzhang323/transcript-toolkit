import { expect, test } from '@playwright/test'

test('runs validate-only pipeline and shows log output', async ({ page }) => {
  await page.goto('/')

  await page.getByRole('checkbox', { name: /Convert SRT/ }).uncheck()
  await page.getByRole('checkbox', { name: /Apply corrections/ }).uncheck()
  await page.getByRole('checkbox', { name: /Regenerate corrected/ }).uncheck()
  await expect(page.getByRole('checkbox', { name: /Validate source/ })).toBeChecked()

  await page.getByRole('button', { name: 'Run All' }).click()

  const logScroll = page.locator('.log-scroll')
  await expect(logScroll).not.toContainText('Output appears here when a job runs.', {
    timeout: 30_000,
  })
  await expect(logScroll.locator('.log-line').first()).toBeVisible({ timeout: 30_000 })
})
