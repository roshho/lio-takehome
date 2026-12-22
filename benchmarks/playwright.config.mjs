import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  timeout: 150_000,
  expect: { timeout: 8_000 },
  workers: 1,
  retries: 0,
  outputDir: '../artifacts/benchmark/results',
  reporter: [
    ['list'],
    ['html', { outputFolder: '../artifacts/benchmark/report', open: 'never' }],
    ['json', { outputFile: '../artifacts/benchmark/results.json' }],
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
