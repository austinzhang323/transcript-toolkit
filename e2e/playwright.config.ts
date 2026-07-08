import { existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig, devices } from '@playwright/test'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(__dirname, '..')
const fixtureProject = path.join(repoRoot, 'tests/fixtures/minimal-project')
const venvPython = path.join(repoRoot, '.venv/bin/python')
const python =
  process.env.PYTHON ?? (existsSync(venvPython) ? venvPython : 'python3')

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'html',
  use: {
    baseURL: 'http://127.0.0.1:8000',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: {
    command: `bash -c "cd ${path.join(repoRoot, 'web/frontend')} && npm run build && cd ${repoRoot} && ${python} run_web.py --port 8000"`,
    url: 'http://127.0.0.1:8000/api/health',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      TRANSCRIPT_TOOLKIT_PROJECT: fixtureProject,
    },
  },
})
