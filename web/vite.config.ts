import { defineConfig } from 'vitest/config'

export default defineConfig({
  base: './', // the page is in a folder at GitHub, and at the top on this computer
  build: {
    assetsInlineLimit: 0, // no file is hidden inside another one, the CSP allows only real files
    modulePreload: { polyfill: false },
  },
  test: {
    environment: 'jsdom',
    css: true, // a test reads the colours
    env: { VITE_SERVICE: 'https://service.example' },
  },
})
