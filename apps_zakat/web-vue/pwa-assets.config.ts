import { defineConfig, minimal2023Preset } from '@vite-pwa/assets-generator/config'

// Generate ulang ikon (sekali, tidak dipasang sebagai dependency):
//   npm i --no-save @vite-pwa/assets-generator@^2 && npx pwa-assets-generator
// Hasil PNG di-commit ke public/.
export default defineConfig({
  headLinkOptions: { preset: '2023' },
  preset: {
    ...minimal2023Preset,
    maskable: { ...minimal2023Preset.maskable, padding: 0, resizeOptions: { background: '#FFFFFF', fit: 'contain' } },
    apple: { ...minimal2023Preset.apple, padding: 0, resizeOptions: { background: '#FFFFFF', fit: 'contain' } },
  },
  images: ['public/pwa-icon-source.svg'],
})
