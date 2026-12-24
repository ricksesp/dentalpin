// Keeps the open patient file in step with the tablet reviews: the pending card
// reloads when a new submission arrives, and the file reloads after a review
// has written to the record.
export function usePatientIntakeRefresh(patientId: () => string | undefined) {
  const version = useState<number>('patient-intake:version', () => 0)
  const bump = () => {
    version.value++
  }

  async function afterReview(info: { changed: boolean, scope: 'admin' | 'clinical' }) {
    bump()
    if (!info.changed) return
    const id = patientId()
    // Contact data lives in the patient record; the medical history is read by its
    // own card, so a health review reloads the page to show the new entries.
    if (id) await refreshNuxtData(`patient:${id}`)
    if (info.scope === 'clinical') reloadNuxtApp({ persistState: false })
  }

  return { version, bump, afterReview }
}
