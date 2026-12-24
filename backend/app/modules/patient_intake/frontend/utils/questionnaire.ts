// Health questionnaire adapted from the COEM model (COVID block left out on purpose).
// Labels live in the i18n files under ``patientIntake.items.<key>``.

export interface QuestionnaireItem {
  key: string
  /** "Other, specify": the patient writes the name of the condition. */
  other?: boolean
}

export interface QuestionnaireGroup {
  key: string
  /** Stored in ``patients_clinical_systemic_disease.type``. */
  type: string
  items: QuestionnaireItem[]
}

export const DISEASE_GROUPS: QuestionnaireGroup[] = [
  { key: 'cardiovascular', type: 'cardiovascular', items: [
    { key: 'hypertension' }, { key: 'heart' }, { key: 'valve' }, { key: 'pacemaker' }, { key: 'rheumaticFever' }
  ] },
  { key: 'hematologic', type: 'hematologic', items: [{ key: 'coagulation' }, { key: 'hematologicOther', other: true }] },
  { key: 'endocrine', type: 'endocrine', items: [{ key: 'diabetes' }, { key: 'thyroid' }, { key: 'endocrineOther', other: true }] },
  { key: 'digestive', type: 'digestive', items: [{ key: 'stomach' }, { key: 'liver' }, { key: 'digestiveOther', other: true }] },
  { key: 'respiratory', type: 'respiratory', items: [
    { key: 'respiratoryFailure' }, { key: 'asthma' }, { key: 'tuberculosis' }, { key: 'respiratoryOther', other: true }
  ] },
  { key: 'renal', type: 'renal', items: [{ key: 'kidneyFailure' }, { key: 'dialysis' }, { key: 'renalOther', other: true }] },
  { key: 'ent', type: 'ent', items: [{ key: 'sinusitis' }, { key: 'entOther', other: true }] },
  { key: 'infectious', type: 'infectious', items: [{ key: 'hepatitis' }, { key: 'hiv' }, { key: 'herpes' }] },
  { key: 'rheumatic', type: 'rheumatic', items: [
    { key: 'arthritis' }, { key: 'arthrosis' }, { key: 'jointProsthesis' }, { key: 'osteoporosis' }
  ] },
  { key: 'neurologic', type: 'neurologic', items: [
    { key: 'cognitive' }, { key: 'motor' }, { key: 'epilepsy' }, { key: 'adhd' }
  ] },
  { key: 'psychiatric', type: 'psychiatric', items: [{ key: 'depression' }, { key: 'anxiety' }, { key: 'conduct' }] }
]

export const ALLERGY_KINDS = ['medication', 'food', 'metal', 'environmental', 'other'] as const
export type AllergyKind = typeof ALLERGY_KINDS[number]

export type YesNo = boolean | null

export interface ItemAnswer {
  value: YesNo
  detail: string
}

export interface Questionnaire {
  checkups: YesNo
  diseases: Record<string, ItemAnswer>
  medications: string
  surgery: ItemAnswer
  allergies: Record<AllergyKind, ItemAnswer>
  anesthesia: ItemAnswer
  smoker: ItemAnswer
  alcohol: YesNo
  substances: YesNo
  exercise: YesNo
  mouthguard: YesNo
  pregnant: YesNo
  lactating: YesNo
}

const blank = (): ItemAnswer => ({ value: null, detail: '' })

export function emptyQuestionnaire(): Questionnaire {
  const diseases: Record<string, ItemAnswer> = {}
  for (const group of DISEASE_GROUPS) for (const item of group.items) diseases[item.key] = blank()
  return {
    checkups: null,
    diseases,
    medications: '',
    surgery: blank(),
    allergies: Object.fromEntries(ALLERGY_KINDS.map(kind => [kind, blank()])) as Record<AllergyKind, ItemAnswer>,
    anesthesia: blank(),
    smoker: blank(),
    alcohol: null,
    substances: null,
    exercise: null,
    mouthguard: null,
    pregnant: null,
    lactating: null
  }
}

const clip = (value: string, max: number) => value.trim().slice(0, max)

/** Turns the form into the ``health`` block the backend stages for the clinician. */
export function buildHealth(q: Questionnaire, label: (key: string) => string) {
  const diseases: Array<Record<string, string>> = []
  for (const group of DISEASE_GROUPS) {
    for (const item of group.items) {
      const answer = q.diseases[item.key]
      if (answer?.value !== true) continue
      const name = clip(item.other && answer.detail.trim() ? answer.detail : label(item.key), 100)
      const row: Record<string, string> = { name, type: group.type }
      if (answer.detail.trim() && !item.other) row.treatment = clip(answer.detail, 500)
      diseases.push(row)
    }
  }
  const allergies = ALLERGY_KINDS.flatMap((kind) => {
    const answer = q.allergies[kind]
    if (answer.value !== true) return []
    return [{ name: clip(answer.detail.trim() || label(`allergy.${kind}`), 100), type: kind }]
  })
  const medications = q.medications.split('\n').map(line => clip(line, 100)).filter(Boolean).slice(0, 50).map(name => ({ name }))
  const surgeries = q.surgery.value === true && q.surgery.detail.trim()
    ? [{ procedure: clip(q.surgery.detail, 200) }]
    : []
  const context: Record<string, unknown> = {}
  const coagulation = q.diseases.coagulation
  if (coagulation?.value !== null && coagulation?.value !== undefined) {
    context.is_on_anticoagulants = coagulation.value
    if (coagulation.value && coagulation.detail.trim()) context.anticoagulant_medication = clip(coagulation.detail, 100)
  }
  if (q.smoker.value !== null) {
    context.is_smoker = q.smoker.value
    if (q.smoker.value && q.smoker.detail.trim()) context.smoking_frequency = clip(q.smoker.detail, 100)
  }
  if (q.alcohol === true) context.alcohol_consumption = 'Habitual'
  if (q.pregnant !== null) context.is_pregnant = q.pregnant
  if (q.lactating !== null) context.is_lactating = q.lactating
  if (q.anesthesia.value !== null) {
    context.adverse_reactions_to_anesthesia = q.anesthesia.value
    if (q.anesthesia.value && q.anesthesia.detail.trim()) context.anesthesia_reaction_details = clip(q.anesthesia.detail, 500)
  }
  const extras: Record<string, unknown> = {}
  // Yes rows become record entries; keep explicit "No" apart from "not answered".
  const answeredNo: string[] = []
  const notAnswered: string[] = []
  const track = (value: YesNo, name: string) => {
    if (value === false) answeredNo.push(clip(name, 100))
    else if (value === null) notAnswered.push(clip(name, 100))
  }
  for (const group of DISEASE_GROUPS) {
    for (const item of group.items) track(q.diseases[item.key]?.value ?? null, label(item.key))
  }
  for (const kind of ALLERGY_KINDS) track(q.allergies[kind].value, label(`allergy.${kind}`))
  track(q.surgery.value, label('surgery'))
  track(q.anesthesia.value, label('anesthesia'))
  track(q.smoker.value, label('smoker'))
  if (answeredNo.length) extras.answered_no = answeredNo.slice(0, 100)
  if (notAnswered.length) extras.not_answered = notAnswered.slice(0, 100)
  const asAnswer = (v: YesNo) => (v === null ? undefined : v)
  if (q.checkups !== null) extras.periodic_checkups = q.checkups
  if (asAnswer(q.substances) !== undefined) extras.substances = q.substances
  if (asAnswer(q.exercise) !== undefined) extras.exercise = q.exercise
  if (asAnswer(q.mouthguard) !== undefined) extras.mouthguard = q.mouthguard
  return { context, allergies, medications, diseases, surgeries, extras }
}
