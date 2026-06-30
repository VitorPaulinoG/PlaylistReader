import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['tests/js/**/*.test.js'],
    coverage: {
      provider: 'v8',
      include: [
        'play_downloader/ui/web/js/manual-download.js',
        'play_downloader/ui/web/js/review-panel.js',
        'play_downloader/ui/web/js/review-playlist.js',
      ],
      reporter: ['text', 'json'],
      thresholds: {
        lines: 85,
        functions: 85,
        branches: 85,
      },
    },
  },
});
