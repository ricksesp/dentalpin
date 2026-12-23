/**
 * Registers the professional payout rates page on the host settings registry
 * under the ``people`` category (``/settings/people/professional-rates``).
 */
import { registerSettingsPage } from '~~/app/composables/useSettingsRegistry'
import { PERMISSIONS } from '~~/app/config/permissions'

export default defineNuxtPlugin(() => {
  registerSettingsPage({
    path: 'professional-rates',
    category: 'people',
    labelKey: 'productionReport.rates',
    descriptionKey: 'productionReport.ratesDescription',
    icon: 'i-lucide-percent',
    permission: PERMISSIONS.reports.productionRead,
    component: () => import('../components/settings/ProfessionalRatesSettingsPage.vue'),
    searchKeywords: [
      'porcentajes',
      'porcentaje',
      'profesionales',
      'liquidacion',
      'payout',
      'rates',
      'percentage',
      'professionals'
    ],
    order: 20
  })
})
