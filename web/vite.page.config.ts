import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

/** Puts the script and the styles into the page, so that it is one file that works anywhere. */
const inline: Plugin = {
  name: 'inline',
  enforce: 'post',
  generateBundle(_, bundle) {
    for (const page of Object.values(bundle)) {
      if (page.type !== 'asset' || !page.fileName.endsWith('.html')) continue
      page.source = String(page.source).replace(
        /<script type="module"[^>]*><\/script>|<link rel="stylesheet"[^>]*>/g,
        (tag) => {
          const name = /assets\/[^"]+/.exec(tag)?.[0] ?? ''
          const file = bundle[name]
          delete bundle[name]
          // The browser would end the script early at this text, even within a string.
          return file?.type === 'chunk'
            ? `<script type="module">${file.code.replaceAll('</script', '<\\/script')}</script>`
            : `<style>${file?.source}</style>`
        },
      )
    }
  },
}

export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss(), inline],
  build: {
    rolldownOptions: { input: 'page.html' },
    // The Python package needs the page, because its users don't have Node.
    outDir: '../src/firstfault/live',
    emptyOutDir: false,
    copyPublicDir: false,
  },
})
