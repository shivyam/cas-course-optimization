import { useEffect, useMemo, useState, type ChangeEvent } from 'react'
import { useSearchParams } from 'react-router'
import OutlinePdfViewer from '../components/OutlinePdfViewer.tsx'
import PageHeader from '../components/layout/PageHeader.tsx'
import PolicySubNav from '../components/policy/PolicySubNav.tsx'
import {
  fetchSampleOutlines,
  runOutlinePolicyCheck,
  type CheckStatus,
  type PolicyCheckItem,
  type PolicyCheckResult,
  type SampleOutlineSummary,
} from '../types/policy.ts'

type FilterTab = 'all' | CheckStatus

const statusStyles: Record<
  CheckStatus,
  { badge: string; label: string; card: string; selectedCard: string }
> = {
  fail: {
    badge: 'bg-red-100 text-red-800',
    label: 'Error',
    card: 'border-red-200 bg-red-50/40',
    selectedCard: 'border-mcmaster-maroon bg-cas-tint',
  },
  warning: {
    badge: 'bg-mcmaster-gold/70 text-cas-ink',
    label: 'Warning',
    card: 'border-cas-warning bg-cas-warning/40',
    selectedCard: 'border-mcmaster-maroon bg-cas-tint',
  },
  pass: {
    badge: 'bg-emerald-100 text-emerald-800',
    label: 'Passed',
    card: 'border-emerald-200 bg-emerald-50/40',
    selectedCard: 'border-emerald-700 bg-emerald-50',
  },
}

function PolicyChecksSubpage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [samples, setSamples] = useState<SampleOutlineSummary[]>([])
  const [selectedSampleId, setSelectedSampleId] = useState<string>(
    searchParams.get('sample') ?? '',
  )
  const [result, setResult] = useState<PolicyCheckResult | null>(null)
  const [loadedSampleId, setLoadedSampleId] = useState<string>('')
  const [selectedCheckId, setSelectedCheckId] = useState<string | null>(null)
  const [filter, setFilter] = useState<FilterTab>('all')
  const [falsePositives, setFalsePositives] = useState<Set<string>>(() => new Set())
  const [uploadingJson, setUploadingJson] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const loading =
    uploadingJson || (Boolean(selectedSampleId) && loadedSampleId !== selectedSampleId)

  useEffect(() => {
    let active = true
    fetchSampleOutlines()
      .then((list) => {
        if (!active) return
        setSamples(list)
        if (!selectedSampleId && list.length > 0) {
          const withPdf = list.find((item) => item.pdf_url) ?? list[0]
          setSelectedSampleId(withPdf.id)
        }
      })
      .catch((err: unknown) => {
        if (!active) return
        setError(err instanceof Error ? err.message : 'Could not load course outlines.')
      })
    return () => {
      active = false
    }
  }, [selectedSampleId])

  useEffect(() => {
    if (!selectedSampleId) return
    let active = true
    runOutlinePolicyCheck({ sampleId: selectedSampleId })
      .then((data) => {
        if (!active) return
        setResult(data)
        setError(null)
        setLoadedSampleId(selectedSampleId)
        setFalsePositives(new Set())
        const firstCheck =
          data.checks.find((c) => c.status === 'fail') ?? data.checks[0] ?? null
        setSelectedCheckId(firstCheck?.id ?? null)
      })
      .catch((err: unknown) => {
        if (!active) return
        setLoadedSampleId(selectedSampleId)
        setError(err instanceof Error ? err.message : 'Could not run policy checks.')
      })
    return () => {
      active = false
    }
  }, [selectedSampleId])

  async function handleJsonUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return

    setUploadingJson(true)
    setError(null)
    try {
      const text = await file.text()
      const parsed = JSON.parse(text) as Record<string, unknown>
      const data = await runOutlinePolicyCheck({ outline: parsed })
      setResult(data)
      setFalsePositives(new Set())
      const firstCheck =
        data.checks.find((c) => c.status === 'fail') ?? data.checks[0] ?? null
      setSelectedCheckId(firstCheck?.id ?? null)
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not parse or check the uploaded outline JSON.',
      )
    } finally {
      setUploadingJson(false)
    }
  }

  const filteredChecks = useMemo(() => {
    if (!result) return []
    if (filter === 'all') return result.checks
    return result.checks.filter((check) => check.status === filter)
  }, [result, filter])

  const selectedCheck: PolicyCheckItem | null = useMemo(() => {
    if (!result) return null
    return (
      result.checks.find((c) => c.id === selectedCheckId) ??
      filteredChecks[0] ??
      result.checks[0] ??
      null
    )
  }, [result, selectedCheckId, filteredChecks])

  function toggleFalsePositive(checkId: string) {
    setFalsePositives((current) => {
      const next = new Set(current)
      if (next.has(checkId)) next.delete(checkId)
      else next.add(checkId)
      return next
    })
  }

  const activeErrors =
    result?.checks.filter((c) => c.status === 'fail' && !falsePositives.has(c.id))
      .length ?? 0
  const activeWarnings =
    result?.checks.filter((c) => c.status === 'warning' && !falsePositives.has(c.id))
      .length ?? 0
  const passedCount = result?.summary.passed ?? 0

  return (
    <section>
      <PageHeader
        eyebrow="Administration · Full Check Audit"
        title="All deterministic policy checks"
        description="Inspect every error, warning, and verified passing check from the extracted course outline JSON directly alongside the outline PDF."
      />

      <PolicySubNav />

      <div className="mb-5 flex flex-col gap-3 rounded-lg border border-cas-border bg-cas-surface px-4 py-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <label className="sr-only" htmlFor="checks-outline-select">
            Course outline
          </label>
          <select
            id="checks-outline-select"
            className="h-10 rounded-md border border-cas-border bg-white px-3 text-sm text-cas-ink"
            value={selectedSampleId}
            onChange={(e) => {
              setSelectedSampleId(e.target.value)
              setSearchParams({ sample: e.target.value })
            }}
          >
            {samples.map((sample) => (
              <option key={sample.id} value={sample.id}>
                {sample.course_code}
                {sample.instructor ? ` — ${sample.instructor}` : ''}
                {sample.term.length > 0 ? ` (${sample.term.join(', ')})` : ''}
              </option>
            ))}
          </select>

          <label className="inline-flex h-10 cursor-pointer items-center justify-center rounded-md border border-cas-border bg-white px-3 text-xs font-semibold text-cas-ink hover:border-mcmaster-maroon">
            Upload outline JSON
            <input
              type="file"
              accept="application/json,.json"
              className="sr-only"
              onChange={handleJsonUpload}
            />
          </label>

          {result?.matched_sessional_term ? (
            <span className="rounded bg-white px-2.5 py-1 text-xs font-medium text-cas-muted">
              Sessional dates: {result.matched_sessional_term}
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs font-semibold">
          <span className="rounded-full bg-red-100 px-2.5 py-1 text-red-800">
            {activeErrors} errors
          </span>
          <span className="rounded-full bg-mcmaster-gold/70 px-2.5 py-1 text-cas-ink">
            {activeWarnings} warnings
          </span>
          <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-emerald-800">
            {passedCount} passed
          </span>
        </div>
      </div>

      {error ? (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[minmax(320px,0.95fr)_minmax(0,1.3fr)]">
        <article className="rounded-lg border border-cas-border bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold text-cas-ink">
              Checks ({filteredChecks.length})
            </h2>
            <div
              className="flex flex-wrap gap-1.5"
              role="tablist"
              aria-label="Filter checks"
            >
              {(
                [
                  ['all', `All (${result?.summary.total ?? 0})`],
                  ['fail', `Errors (${result?.summary.failed ?? 0})`],
                  ['warning', `Warnings (${result?.summary.warnings ?? 0})`],
                  ['pass', `Passed (${passedCount})`],
                ] as [FilterTab, string][]
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={filter === key}
                  onClick={() => setFilter(key)}
                  className={
                    filter === key
                      ? 'rounded-md bg-mcmaster-maroon px-2.5 py-1 text-xs font-semibold text-white'
                      : 'rounded-md border border-cas-border bg-cas-surface px-2.5 py-1 text-xs font-medium text-cas-ink hover:border-mcmaster-maroon/50'
                  }
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <p className="mt-6 text-sm text-cas-muted">Running deterministic checks…</p>
          ) : (
            <div
              className="mt-4 max-h-[68vh] space-y-3 overflow-y-auto pr-1"
              style={{ scrollbarGutter: 'stable' }}
            >
              {filteredChecks.map((check) => {
                const isSelected = selectedCheck?.id === check.id
                const overridden = falsePositives.has(check.id)
                const style = statusStyles[check.status]
                return (
                  <div
                    key={check.id}
                    className={`rounded-lg border px-3 py-3 ${
                      overridden
                        ? 'border-cas-border bg-cas-faint'
                        : isSelected
                          ? style.selectedCard
                          : style.card
                    }`}
                  >
                    <button
                      type="button"
                      onMouseDown={(event) => {
                        if (event.button === 0) event.preventDefault()
                      }}
                      onClick={() => setSelectedCheckId(check.id)}
                      aria-pressed={isSelected}
                      className="w-full text-left"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p
                          className={
                            overridden
                              ? 'text-sm font-semibold text-cas-soft line-through'
                              : 'text-sm font-semibold text-cas-ink'
                          }
                        >
                          {check.title}
                        </p>
                        <div className="flex shrink-0 items-center gap-1.5">
                          {overridden ? (
                            <span className="rounded bg-cas-border px-1.5 py-0.5 text-[11px] font-semibold text-cas-muted">
                              False positive
                            </span>
                          ) : null}
                          <span
                            className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${style.badge}`}
                          >
                            {style.label}
                          </span>
                        </div>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-cas-muted">
                        {check.source_page ? `Page ${check.source_page}: ` : ''}
                        {check.message}
                      </p>
                      <p className="mt-1 text-[11px] text-cas-soft">
                        {check.rule_reference}
                      </p>
                    </button>

                    {check.status !== 'pass' ? (
                      <div className="mt-2 flex justify-end">
                        <button
                          type="button"
                          onClick={() => toggleFalsePositive(check.id)}
                          className="text-[11px] font-semibold text-cas-muted hover:text-mcmaster-maroon hover:underline"
                        >
                          {overridden ? 'Restore check' : 'Mark as false positive'}
                        </button>
                      </div>
                    ) : null}
                  </div>
                )
              })}
            </div>
          )}
        </article>

        <article className="rounded-lg border border-cas-border bg-white p-5 lg:sticky lg:top-4 lg:self-start">
          <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h2 className="text-lg font-semibold text-cas-ink">
                Outline PDF verification
              </h2>
              <p className="mt-1 text-xs text-cas-muted">
                {result?.course_code ?? 'Course outline'}
                {selectedCheck ? ` · ${selectedCheck.title}` : ''}
              </p>
            </div>
            {result?.pdf_url ? (
              <a
                href={`${result.pdf_url}#page=${selectedCheck?.source_page ?? 1}`}
                target="_blank"
                rel="noreferrer"
                className="text-sm font-semibold text-mcmaster-maroon hover:underline"
              >
                Open PDF in new tab →
              </a>
            ) : null}
          </div>

          {result?.pdf_url ? (
            <div className="h-[min(75vh,52rem)]">
              <OutlinePdfViewer
                url={result.pdf_url}
                page={selectedCheck?.source_page ?? 1}
                hasPageLocation={Boolean(selectedCheck?.source_page)}
                highlights={
                  selectedCheck && !falsePositives.has(selectedCheck.id)
                    ? (selectedCheck.highlights ?? [])
                    : []
                }
                variant={
                  selectedCheck?.status === 'pass'
                    ? 'pass'
                    : selectedCheck?.status === 'warning'
                      ? 'warning'
                      : 'error'
                }
                focusLabel={selectedCheck?.title}
                pageWidth={selectedCheck?.page_width}
                pageHeight={selectedCheck?.page_height}
              />
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-cas-border bg-cas-surface px-6 py-12 text-center">
              <p className="text-sm font-semibold text-cas-ink">
                No bundled PDF for this outline JSON
              </p>
              <p className="mt-1 text-xs text-cas-muted">
                All deterministic JSON checks still ran above. Select COMPSCI 2C03 to
                inspect highlights directly on the rendered PDF.
              </p>
              {selectedCheck?.source_text ? (
                <blockquote className="mx-auto mt-4 max-w-lg rounded border border-cas-border bg-white px-3 py-2 text-left text-xs text-cas-ink">
                  <span className="font-semibold text-cas-muted">
                    Page {selectedCheck.source_page ?? '?'} quote:{' '}
                  </span>
                  {selectedCheck.source_text}
                </blockquote>
              ) : null}
            </div>
          )}
        </article>
      </div>
    </section>
  )
}

export default PolicyChecksSubpage
