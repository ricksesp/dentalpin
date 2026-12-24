export default defineNuxtConfig({
  components: [
    { path: './components', pathPrefix: false }
  ],
  i18n: {
    locales: [
      { code: 'en', file: 'patient-intake-en.json' },
      { code: 'es', file: 'patient-intake-es.json' }
    ],
    langDir: 'locales'
  }
})
