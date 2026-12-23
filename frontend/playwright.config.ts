import { defineConfig } from '@playwright/test'

const python = process.env.PYTHON ?? '../.venv/bin/python'
const port = process.env.E2E_PORT ?? '8123'
export default defineConfig({
  testDir: './e2e', timeout: 30_000, workers: 4, fullyParallel: true, reporter: 'list',
  use: { baseURL: `http://127.0.0.1:${port}`, channel: process.env.CI ? undefined : 'chrome', viewport: { width: 1280, height: 900 } },
  webServer: {
    command: `${python} -m uvicorn app.main:app --app-dir ../backend --port ${port}`,
    url: `http://127.0.0.1:${port}/api/health`, reuseExistingServer: false,
  },
})
