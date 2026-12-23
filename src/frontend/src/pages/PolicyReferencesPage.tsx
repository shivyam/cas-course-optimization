import { useEffect, useState, type ChangeEvent } from 'react'
import PageHeader from '../components/layout/PageHeader.tsx'
import PolicySubNav from '../components/policy/PolicySubNav.tsx'
import {
  fetchPolicyReferences,
  uploadPolicyReferencePdf,
  uploadSessionalDatesPdf,
  type PolicyReference,
  type SessionalDatesReference,
} from '../types/policy.ts'

function PolicyReferencesPage() {
  const [policy, setPolicy] = useState<PolicyReference | null>(null)
  const [sessionalDates, setSessionalDates] = useState<SessionalDatesReference | null>(
    null,
  )
  const [loading, setLoading] = useState(true)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [uploadingPolicy, setUploadingPolicy] = useState(false)
  const [uploadingDates, setUploadingDates] = useState(false)

  useEffect(() => {
    let active = true
    fetchPolicyReferences()
      .then((data) => {
        if (!active) return
        setPolicy(data.policy)
        setSessionalDates(data.sessional_dates)
      })
      .catch((err: unknown) => {
        if (!active) return
        setErrorMessage(
          err instanceof Error ? err.message : 'Could not load reference documents.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  async function handlePolicyUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return

    setUploadingPolicy(true)
    setErrorMessage(null)
    setStatusMessage(null)
    try {
      const parsed = await uploadPolicyReferencePdf(file)
      setPolicy(parsed)
      setStatusMessage(`Parsed and stored policy rules from ${parsed.source_filename}.`)
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to parse policy PDF.')
    } finally {
      setUploadingPolicy(false)
    }
  }

  async function handleSessionalUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return

    setUploadingDates(true)
    setErrorMessage(null)
    setStatusMessage(null)
    try {
      const parsed = await uploadSessionalDatesPdf(file)
      setSessionalDates(parsed)
      setStatusMessage(
        `Parsed and stored ${parsed.academic_year} sessional dates from ${parsed.source_filename}.`,
      )
    } catch (err: unknown) {
      setErrorMessage(
        err instanceof Error ? err.message : 'Failed to parse sessional dates PDF.',
      )
    } finally {
      setUploadingDates(false)
    }
  }

  return (
    <section>
      <PageHeader
        eyebrow="Administration"
        title="Policy compliance & CEAB"
        description="Upload and parse the McMaster Undergraduate Course Management Policy and Sessional Dates PDFs. Parsed rules are stored on the backend and used for deterministic outline checks."
      />

      <PolicySubNav />

      {statusMessage ? (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {statusMessage}
        </div>
      ) : null}

      {errorMessage ? (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {errorMessage}
        </div>
      ) : null}

      {loading ? (
        <p className="text-sm text-cas-muted">Loading stored reference documents…</p>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Undergraduate Course Management Policy */}
            <article className="rounded-lg border border-cas-border bg-white p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-cas-ink">
                    Undergraduate Course Management Policy
                  </h2>
                  <p className="mt-1 text-xs text-cas-muted">
                    {policy
                      ? `Source: ${policy.source_filename}${policy.approved_date ? ` · Approved ${policy.approved_date}` : ''}`
                      : 'No policy PDF parsed yet.'}
                  </p>
                </div>
                <label className="inline-flex h-9 shrink-0 cursor-pointer items-center justify-center rounded-md bg-mcmaster-maroon px-3 text-xs font-semibold text-white hover:bg-mcmaster-maroon/90">
                  {uploadingPolicy ? 'Parsing…' : 'Upload new PDF'}
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    className="sr-only"
                    disabled={uploadingPolicy}
                    onChange={handlePolicyUpload}
                  />
                </label>
              </div>

              {policy ? (
                <div className="mt-4 space-y-4">
                  <dl className="grid grid-cols-2 gap-3 text-sm">
                    <div className="rounded-md border border-cas-border bg-cas-surface p-3">
                      <dt className="text-xs text-cas-muted">Required total weight</dt>
                      <dd className="mt-0.5 text-lg font-semibold text-cas-ink">
                        {policy.rules.weight_total_percent}%
                      </dd>
                    </div>
                    <div className="rounded-md border border-cas-border bg-cas-surface p-3">
                      <dt className="text-xs text-cas-muted">Max single assessment</dt>
                      <dd className="mt-0.5 text-lg font-semibold text-cas-ink">
                        ≤ {policy.rules.max_single_weight_percent}%
                      </dd>
                    </div>
                    <div className="rounded-md border border-cas-border bg-cas-surface p-3">
                      <dt className="text-xs text-cas-muted">Test & Exam Ban limit</dt>
                      <dd className="mt-0.5 text-lg font-semibold text-cas-ink">
                        &gt; {policy.rules.ban_weight_limit_percent}% (last{' '}
                        {policy.rules.ban_class_days} days)
                      </dd>
                    </div>
                    <div className="rounded-md border border-cas-border bg-cas-surface p-3">
                      <dt className="text-xs text-cas-muted">Early feedback minimum</dt>
                      <dd className="mt-0.5 text-lg font-semibold text-cas-ink">
                        L1–2: {policy.rules.early_feedback_level_1_2_percent}% · L3+:{' '}
                        {policy.rules.early_feedback_level_3_plus_percent}%
                      </dd>
                    </div>
                  </dl>

                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-cas-muted">
                      Required outline components (Appendix A)
                    </h3>
                    <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
                      {policy.rules.required_components.map((comp) => (
                        <li
                          key={comp.key}
                          className="rounded border border-cas-border bg-cas-faint px-2.5 py-1.5 text-xs text-cas-ink"
                        >
                          {comp.label}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              ) : null}
            </article>

            {/* Sessional Dates */}
            <article className="rounded-lg border border-cas-border bg-white p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-cas-ink">
                    Sessional Dates ({sessionalDates?.academic_year ?? 'Not loaded'})
                  </h2>
                  <p className="mt-1 text-xs text-cas-muted">
                    {sessionalDates
                      ? `Source: ${sessionalDates.source_filename}`
                      : 'No sessional dates PDF parsed yet.'}
                  </p>
                </div>
                <label className="inline-flex h-9 shrink-0 cursor-pointer items-center justify-center rounded-md bg-mcmaster-maroon px-3 text-xs font-semibold text-white hover:bg-mcmaster-maroon/90">
                  {uploadingDates ? 'Parsing…' : 'Upload new PDF'}
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    className="sr-only"
                    disabled={uploadingDates}
                    onChange={handleSessionalUpload}
                  />
                </label>
              </div>

              {sessionalDates ? (
                <div className="mt-4 space-y-4">
                  {Object.entries(sessionalDates.terms).map(([termName, dates]) => (
                    <div
                      key={termName}
                      className="rounded-md border border-cas-border bg-cas-surface p-3"
                    >
                      <h3 className="text-sm font-semibold text-mcmaster-maroon">
                        {termName}
                      </h3>
                      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
                        <div>
                          <dt className="text-cas-muted">Classes</dt>
                          <dd className="font-medium text-cas-ink">
                            {dates.classes_begin ?? '—'} → {dates.classes_end ?? '—'}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-cas-muted">Withdraw without failure</dt>
                          <dd className="font-medium text-cas-ink">
                            {dates.withdraw_without_failure ?? '—'}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-cas-muted">Test & Exam Ban</dt>
                          <dd className="font-medium text-cas-ink">
                            {dates.test_exam_ban
                              ? `${dates.test_exam_ban.start} → ${dates.test_exam_ban.end}`
                              : '—'}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-cas-muted">Final Examinations</dt>
                          <dd className="font-medium text-cas-ink">
                            {dates.final_exams
                              ? `${dates.final_exams.start} → ${dates.final_exams.end}`
                              : '—'}
                          </dd>
                        </div>
                        <div className="col-span-2">
                          <dt className="text-cas-muted">Mid-term recess</dt>
                          <dd className="font-medium text-cas-ink">
                            {dates.midterm_recess.length > 0
                              ? dates.midterm_recess
                                  .map((r) => `${r.start} → ${r.end}`)
                                  .join(', ')
                              : '—'}
                          </dd>
                        </div>
                        {dates.no_class_days.length > 0 ? (
                          <div className="col-span-2">
                            <dt className="text-cas-muted">No-class holidays</dt>
                            <dd className="font-medium text-cas-ink">
                              {dates.no_class_days
                                .map((h) => `${h.name} (${h.date})`)
                                .join(', ')}
                            </dd>
                          </div>
                        ) : null}
                      </dl>
                    </div>
                  ))}
                </div>
              ) : null}
            </article>
          </div>
        </div>
      )}
    </section>
  )
}

export default PolicyReferencesPage
