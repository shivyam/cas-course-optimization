import type { PdfHighlight } from '../components/OutlinePdfViewer.tsx'

export type CheckStatus = 'pass' | 'fail' | 'warning'

export type PolicyCheckItem = {
  id: string
  category: string
  title: string
  status: CheckStatus
  message: string
  rule_reference: string
  source_page?: number | null
  source_text?: string | null
  field_path?: string | null
  marker?: string | null
  highlights?: PdfHighlight[]
  page_width?: number
  page_height?: number
}

export type PolicyCheckSummary = {
  total: number
  passed: number
  failed: number
  warnings: number
}

export type DateRange = {
  start: string
  end: string
}

export type TermDates = {
  classes_begin: string | null
  drop_add_deadline: string | null
  withdraw_without_failure: string | null
  midterm_recess: DateRange[]
  no_class_days: { name: string; date: string }[]
  test_exam_ban: DateRange | null
  classes_end: string | null
  final_exams: DateRange | null
  deferred_exams: DateRange | null
}

export type PolicyRules = {
  weight_total_percent: number
  max_single_weight_percent: number
  ban_class_days: number
  ban_weight_limit_percent: number
  early_feedback_level_1_2_percent: number
  early_feedback_level_3_plus_percent: number
  outline_lead_time_weeks: number
  no_due_dates_in_recess: boolean
  no_term_work_after_classes_with_final: boolean
  required_components: { key: string; label: string; required: boolean }[]
}

export type PolicyReference = {
  policy_title: string
  approved_date: string | null
  source_filename: string
  parsed_at: string
  rules: PolicyRules
}

export type SessionalDatesReference = {
  academic_year: string
  source_filename: string
  parsed_at: string
  terms: Record<string, TermDates>
}

export type PolicyReferencesResponse = {
  policy: PolicyReference | null
  sessional_dates: SessionalDatesReference | null
}

export type SampleOutlineSummary = {
  id: string
  course_code: string
  course_title: string | null
  term: string[]
  instructor: string | null
  filename: string | null
  pdf_url: string | null
}

export type PolicyCheckResult = {
  course_code: string | null
  course_title: string | null
  term: string[]
  matched_sessional_term: string | null
  course_outline_filename: string | null
  pdf_url: string | null
  summary: PolicyCheckSummary
  checks: PolicyCheckItem[]
  policy_rules_used: Partial<PolicyRules>
  term_dates_used: TermDates | null
}

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? '/api'

export async function fetchPolicyReferences(): Promise<PolicyReferencesResponse> {
  const response = await fetch(`${apiBaseUrl}/policy/references`)
  if (!response.ok) {
    throw new Error('Could not load policy reference documents.')
  }
  return (await response.json()) as PolicyReferencesResponse
}

export async function uploadPolicyReferencePdf(file: File): Promise<PolicyReference> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await fetch(`${apiBaseUrl}/policy/references/policy-pdf`, {
    method: 'POST',
    body: formData,
  })
  const body = (await response.json().catch(() => ({}))) as { detail?: string }
  if (!response.ok) {
    throw new Error(body.detail ?? 'Could not parse policy PDF.')
  }
  return body as unknown as PolicyReference
}

export async function uploadSessionalDatesPdf(
  file: File,
): Promise<SessionalDatesReference> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await fetch(`${apiBaseUrl}/policy/references/sessional-dates-pdf`, {
    method: 'POST',
    body: formData,
  })
  const body = (await response.json().catch(() => ({}))) as { detail?: string }
  if (!response.ok) {
    throw new Error(body.detail ?? 'Could not parse sessional dates PDF.')
  }
  return body as unknown as SessionalDatesReference
}

export async function fetchSampleOutlines(): Promise<SampleOutlineSummary[]> {
  const response = await fetch(`${apiBaseUrl}/policy/sample-outlines`)
  if (!response.ok) {
    throw new Error('Could not load sample course outlines.')
  }
  const body = (await response.json()) as { outlines?: SampleOutlineSummary[] }
  return body.outlines ?? []
}

export async function runOutlinePolicyCheck(payload: {
  sampleId?: string
  outline?: Record<string, unknown>
}): Promise<PolicyCheckResult> {
  const response = await fetch(`${apiBaseUrl}/policy/check`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      sample_id: payload.sampleId,
      outline: payload.outline,
    }),
  })
  const body = (await response.json().catch(() => ({}))) as { detail?: string }
  if (!response.ok) {
    throw new Error(body.detail ?? 'Could not run policy checks.')
  }
  return body as unknown as PolicyCheckResult
}
