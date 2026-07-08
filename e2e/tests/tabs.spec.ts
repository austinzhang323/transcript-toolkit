import { expect, test } from '@playwright/test'

const TABS = ['Pipeline', 'Convert', 'Correct', 'Validate'] as const

test('switches between main tabs', async ({ page }) => {
  await page.goto('/')

  for (const tab of TABS) {
    await page.getByRole('button', { name: tab, exact: true }).click()
    await expect(page.getByRole('navigation')).toContainText(tab)
  }

  await page.getByRole('button', { name: 'Convert', exact: true }).click()
  await expect(page.getByRole('heading', { name: /Convert/i })).toBeVisible()

  await page.getByRole('button', { name: 'Validate', exact: true }).click()
  await expect(page.getByRole('heading', { name: /Validate/i })).toBeVisible()
})
