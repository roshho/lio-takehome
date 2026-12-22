import { defineConfig } from '@playwright/test';

// Concurrent runs must not share one folder: each deletes the other's traces mid-test.
const out = process.env.LIO_BENCHMARK_ARTIFACTS || '../artifacts/benchmark';

export default defineConfig({
  testDir: '.',
  timeout: 150_000,
  expect: { timeout: 8_000 },
  workers: 1,
  retries: 0,
  outputDir: `${out}/results`,
  reporter: [
    ['list'],
    ['html', { outputFolder: `${out}/report`, open: 'never' }],
    ['json', { outputFile: `${out}/results.json` }],
  ],
  use: {
    baseURL: process.env.LIO_BENCHMARK_URL || 'http://localhost:3200',
    channel: process.env.LIO_BENCHMARK_BROWSER || undefined,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    actionTimeout: 10_000,
    navigationTimeout: 15_000,
  },
});
