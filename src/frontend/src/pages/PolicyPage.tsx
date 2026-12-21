import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import OutlinePdfViewer from '../components/OutlinePdfViewer.tsx'
import type { PdfHighlight } from '../components/OutlinePdfViewer.tsx'
import PageHeader from '../components/layout/PageHeader.tsx'
import PolicySubNav from '../components/policy/PolicySubNav.tsx'
import {
  fetchSampleOutlines,
  runOutlinePolicyCheck,
  type PolicyCheckItem,
  type PolicyCheckResult,
  type SampleOutlineSummary,
} from '../types/policy.ts'

const demoCourse = {
  code: 'COMPSCI 2C03',
  title: 'Data Structures and Algorithms',
  instructor: 'Vincent Maccio',
  term: 'Fall 2026',
  outlineUrl: '/demo/COMPSCI2C03-VincentMaccio_Fall2026.pdf',
}

/** Visible rows before the check list scrolls. */
const visibleChecks = 3

type FallbackGap = {
  id: string
  page: number
  label: string
  detail: string
  marker?: string
  highlights: PdfHighlight[]
  category: 'policy' | 'ceab'
}

const fallbackGaps: FallbackGap[] = [
  {
    id: 'ta-c01',
    page: 1,
    label: 'Teaching Assistants (C01)',
    detail: 'Listed as “? TBD” — TA names and contact details are incomplete.',
    marker: '? TBD',
    highlights: [
      { x0: 136.82, y0: 588.9, x1: 141.16, y1: 598.86 },
      { x0: 144.07, y0: 588.9, x1: 162.86, y1: 598.86 },
    ],
    category: 'policy',
  },
  {
    id: 'tutorial-t05',
    page: 2,
    label: 'Tutorial T05 location',
    detail: 'Room is marked “?” (Monday 11:30AM–12:20PM).',
    marker: '?',
    highlights: [{ x0: 281.93, y0: 124.38, x1: 286.26, y1: 134.34 }],
    category: 'policy',
  },
  {
    id: 'tutorial-t06',
    page: 2,
    label: 'Tutorial T06 location',
    detail: 'Room is marked “?” (Tuesday 9:30AM–10:20PM).',
    marker: '?',
    highlights: [{ x0: 277.71, y0: 140.32, x1: 282.04, y1: 150.28 }],
    category: 'policy',
  },
  {
    id: 'office-hours',
    page: 2,
    label: 'Office hours',
    detail: 'Listed as “? TBD” instead of a concrete time and place.',
    marker: '? TBD',
    highlights: [
      { x0: 136.82, y0: 168.22, x1: 141.16, y1: 178.18 },
      { x0: 144.07, y0: 168.22, x1: 162.86, y1: 178.18 },
    ],
    category: 'policy',
  },
  {
    id: 'ta-extra',
    page: 2,
    label: 'Teaching Assistants',
    detail: 'An additional TA entry is left as “TBD”.',
    marker: 'TBD',
    highlights: [{ x0: 136.53, y0: 243.93, x1: 155.32, y1: 253.89 }],
    category: 'policy',
  },
  {
    id: 'missing-ga',
    page: 2,
    label: 'Graduate Attributes section missing',
    detail:
      'This outline has no CEAB graduate-attribute mapping to compare against the Master Course Sheet.',
    highlights: [],
    category: 'ceab',
  },
]

function markFalsePositive(overrides: ReadonlySet<string>, checkId: string): Set<string> {
  const next = new Set(overrides)
  next.add(checkId)
  return next
}

function clearFalsePositive(
  overrides: ReadonlySet<string>,
  checkId: string,
): Set<string> {
  const next = new Set(overrides)
  next.delete(checkId)
  return next
}

function PolicyPage() {
  const [samples, setSamples] = useState<SampleOutlineSummary[]>([])
  const [selectedSampleId, setSelectedSampleId] = useState<string>('')
  const [liveResult, setLiveResult] = useState<PolicyCheckResult | null>(null)
  const [selectedId, setSelectedId] = useState<string>(fallbackGaps[0].id)
  const [falsePositives, setFalsePositives] = useState<Set<string>>(() => new Set())

  useEffect(() => {
    let active = true
    fetchSampleOutlines()
      .then((list) => {
        if (!active || list.length === 0) return
        setSamples(list)
        const preferred = list.find((item) => item.pdf_url) ?? list[0]
        setSelectedSampleId(preferred.id)
      })
      .catch(() => {
        // Offline / unit-test fallback: keep built-in COMPSCI 2C03 demo checks.
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!selectedSampleId) return
    let active = true
    runOutlinePolicyCheck({ sampleId: selectedSampleId })
      .then((data) => {
        if (!active) return
        setLiveResult(data)
        setFalsePositives(new Set())
        const firstFlag = data.checks.find((c) => c.status !== 'pass') ?? data.checks[0]
        if (firstFlag) setSelectedId(firstFlag.id)
      })
      .catch(() => {
        // Keep fallback if backend is unavailable.
      })
    return () => {
      active = false
    }
  }, [selectedSampleId])

  const policyItems: PolicyCheckItem[] = useMemo(() => {
    if (liveResult) {
      return liveResult.checks.filter((c) => c.category !== 'ceab' && c.status !== 'pass')
    }
    return fallbackGaps
      .filter((g) => g.category === 'policy')
      .map((g) => ({
        id: g.id,
        category: 'placeholders',
        title: g.label,
        status: 'fail',
        message: g.detail,
        rule_reference: 'UCMP Appendix A',
        source_page: g.page,
        marker: g.marker,
        highlights: g.highlights,
      }))
  }, [liveResult])

  const ceabItems: PolicyCheckItem[] = useMemo(() => {
    if (liveResult) {
      return liveResult.checks.filter((c) => c.category === 'ceab')
    }
    return fallbackGaps
      .filter((g) => g.category === 'ceab')
      .map((g) => ({
        id: g.id,
        category: 'ceab',
        title: g.label,
        status: 'warning',
        message: g.detail,
        rule_reference: 'CEAB Graduate Attribute Mapping',
        source_page: g.page,
        highlights: g.highlights,
      }))
  }, [liveResult])

  const allDisplayed = useMemo(
    () => [...policyItems, ...ceabItems],
    [policyItems, ceabItems],
  )
  const selectedCheck = useMemo(
    () => allDisplayed.find((item) => item.id === selectedId) ?? allDisplayed[0] ?? null,
    [allDisplayed, selectedId],
  )

  const activePolicyCount = policyItems.filter(
    (item) => item.status !== 'pass' && !falsePositives.has(item.id),
  ).length
  const activeCeabCount = ceabItems.filter(
    (item) => item.status !== 'pass' && !falsePositives.has(item.id),
  ).length
  const gapCount = activePolicyCount + activeCeabCount
  const passedCount = liveResult?.summary.passed ?? 0
  const selectedIsFalsePositive = selectedCheck
    ? falsePositives.has(selectedCheck.id)
    : false
  const pdfUrl = liveResult ? liveResult.pdf_url : demoCourse.outlineUrl
  const courseCode = liveResult?.course_code ?? demoCourse.code

  return (
    <section>
      <PageHeader
        eyebrow="Administration"
        title="Policy compliance & CEAB"
        description="Review course policy checks and learning-outcome mappings against the Master Course Sheet and McMaster's Undergraduate Course Management Policy."
      />

      <PolicySubNav />

      <div className="mb-5 flex flex-col gap-3 rounded-lg border border-cas-border bg-cas-surface px-4 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
          <label className="sr-only" htmlFor="policy-course">
            Course
          </label>
          {samples.length > 0 ? (
            <select
              id="policy-course"
              className="h-10 rounded-md border border-cas-border bg-white px-3 text-sm text-cas-ink"
              value={selectedSampleId}
              onChange={(event) => setSelectedSampleId(event.target.value)}
            >
              {samples.map((sample) => (
                <option key={sample.id} value={sample.id}>
                  {sample.course_code}
                  {sample.instructor ? ` — ${sample.instructor}` : ''}
                  {sample.term.length > 0 ? ` (${sample.term.join(', ')})` : ''}
                </option>
              ))}
            </select>
          ) : (
            <select
              id="policy-course"
              className="h-10 rounded-md border border-cas-border bg-white px-3 text-sm text-cas-ink"
              defaultValue={demoCourse.code}
            >
              <option value={demoCourse.code}>
                {demoCourse.code} — {demoCourse.instructor} ({demoCourse.term})
              </option>
            </select>
          )}
          <p className="text-sm text-cas-muted">
            Click a check to highlight it in the outline, or inspect all passed &amp;
            failed checks in the audit subpage.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm font-semibold text-mcmaster-maroon">
            {gapCount} active policy gaps
            {falsePositives.size > 0 ? (
              <span className="ml-2 font-normal text-cas-muted">
                ({falsePositives.size} overridden)
              </span>
            ) : null}
          </p>
          <Link
            to={
              selectedSampleId
                ? `/admin/policy/checks?sample=${encodeURIComponent(selectedSampleId)}`
                : '/admin/policy/checks'
            }
            className="inline-flex h-9 items-center rounded-md border border-mcmaster-maroon px-3 text-xs font-semibold text-mcmaster-maroon hover:bg-cas-tint"
          >
            View all checks{passedCount > 0 ? ` (${passedCount} passed)` : ''} →
          </Link>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(280px,0.9fr)_minmax(0,1.35fr)]">
        <div className="space-y-6">
          <CheckListCard
            title="McMaster policy checks"
            description={`Deterministic policy & sessional-date flags for ${courseCode}.`}
            visibleCount={visibleChecks}
            totalCount={policyItems.length}
            activeCount={activePolicyCount}
          >
            {policyItems.length === 0 ? (
              <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-4 text-xs text-emerald-900">
                All deterministic McMaster policy checks passed for this outline.
              </p>
            ) : (
              policyItems.map((gap) => (
                <CheckRow
                  key={gap.id}
                  selected={selectedCheck?.id === gap.id}
                  overridden={falsePositives.has(gap.id)}
                  status={gap.status}
                  label={gap.title}
                  badge={gap.marker ?? undefined}
                  detail={
                    gap.source_page
                      ? `Page ${gap.source_page}: ${gap.message}`
                      : gap.message
                  }
                  onSelect={() => setSelectedId(gap.id)}
                  onMarkFalsePositive={() =>
                    setFalsePositives((cur) => markFalsePositive(cur, gap.id))
                  }
                  onClearFalsePositive={() =>
                    setFalsePositives((cur) => clearFalsePositive(cur, gap.id))
                  }
                />
              ))
            )}
          </CheckListCard>

          <CheckListCard
            title="CEAB Graduate Attribute mapping"
            description="Compare outline outcomes with the Master Course Sheet before confirming."
            visibleCount={visibleChecks}
            totalCount={ceabItems.length}
            activeCount={activeCeabCount}
          >
            {ceabItems.map((gap) => (
              <CheckRow
                key={gap.id}
                selected={selectedCheck?.id === gap.id}
                overridden={falsePositives.has(gap.id)}
                status={gap.status}
                label={gap.title}
                detail={gap.message}
                onSelect={() => setSelectedId(gap.id)}
                onMarkFalsePositive={() =>
                  setFalsePositives((cur) => markFalsePositive(cur, gap.id))
                }
                onClearFalsePositive={() =>
                  setFalsePositives((cur) => clearFalsePositive(cur, gap.id))
                }
              />
            ))}
          </CheckListCard>
        </div>

        <article className="rounded-lg border border-cas-border bg-white p-5 lg:sticky lg:top-4 lg:self-start">
          <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h2 className="text-lg font-semibold text-cas-ink sm:text-[19px]">
                Highlighted outline
              </h2>
              <p className="mt-1 text-xs text-cas-muted">
                {courseCode}
                {selectedCheck ? ` · ${selectedCheck.title}` : ''}
                {selectedCheck?.marker ? ` · “${selectedCheck.marker}”` : ''}
                {selectedIsFalsePositive ? ' · overridden as false positive' : ''}
              </p>
            </div>
            {pdfUrl ? (
              <a
                href={`${pdfUrl}#page=${selectedCheck?.source_page ?? 1}`}
                target="_blank"
                rel="noreferrer"
                className="text-sm font-semibold text-mcmaster-maroon hover:underline"
              >
                Open PDF in new tab →
              </a>
            ) : null}
          </div>

          {pdfUrl ? (
            <div className="h-[min(75vh,52rem)]">
              <OutlinePdfViewer
                url={pdfUrl}
                page={selectedCheck?.source_page ?? 1}
                hasPageLocation={Boolean(selectedCheck?.source_page)}
                highlights={
                  selectedIsFalsePositive ? [] : (selectedCheck?.highlights ?? [])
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
                No bundled PDF for {courseCode}
              </p>
              <p className="mt-1 text-xs text-cas-muted">
                Switch to COMPSCI 2C03 to inspect highlights on the rendered PDF, or open
                “All checks &amp; PDF audit” to inspect every check.
              </p>
            </div>
          )}
        </article>
      </div>
    </section>
  )
}

type CheckListCardProps = {
  title: string
  description: string
  visibleCount: number
  totalCount: number
  activeCount: number
  children: ReactNode
}

function CheckListCard({
  title,
  description,
  visibleCount,
  totalCount,
  activeCount,
  children,
}: CheckListCardProps) {
  return (
    <article className="rounded-lg border border-cas-border bg-white p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-cas-ink sm:text-[19px]">{title}</h2>
          <p className="mt-1 text-xs text-cas-muted">{description}</p>
        </div>
        <p className="shrink-0 text-[11px] font-semibold text-cas-muted">
          {activeCount} active
        </p>
      </div>
      <div
        className="mt-4 max-h-[21.5rem] space-y-3 overflow-y-auto pr-1"
        style={{ scrollbarGutter: 'stable' }}
        aria-label={`${title}, showing ${Math.min(visibleCount, totalCount)} of ${totalCount}`}
      >
        {children}
      </div>
      {totalCount > visibleCount ? (
        <p className="mt-2 text-[11px] text-cas-muted">
          Showing {visibleCount} at a time — scroll for {totalCount - visibleCount} more
        </p>
      ) : null}
    </article>
  )
}

type CheckRowProps = {
  selected: boolean
  overridden: boolean
  status: 'pass' | 'fail' | 'warning'
  label: string
  detail: string
  badge?: string
  onSelect: () => void
  onMarkFalsePositive: () => void
  onClearFalsePositive: () => void
}

function CheckRow({
  selected,
  overridden,
  status,
  label,
  detail,
  badge,
  onSelect,
  onMarkFalsePositive,
  onClearFalsePositive,
}: CheckRowProps) {
  return (
    <div
      className={
        overridden
          ? 'rounded-lg border border-cas-border bg-cas-faint px-3 py-3'
          : status === 'pass'
            ? selected
              ? 'rounded-lg border border-emerald-700 bg-emerald-50 px-3 py-3'
              : 'rounded-lg border border-emerald-200 bg-emerald-50/40 px-3 py-3'
            : selected
              ? 'rounded-lg border border-mcmaster-maroon bg-cas-tint px-3 py-3'
              : 'rounded-lg border border-cas-warning bg-cas-warning/40 px-3 py-3'
      }
    >
      <button
        type="button"
        onMouseDown={(event) => {
          // Avoid browser focus-scroll jumping the whole page under the PDF pane.
          if (event.button === 0) event.preventDefault()
        }}
        onClick={onSelect}
        aria-pressed={selected}
        className="w-full text-left"
      >
        <div className="flex items-start justify-between gap-3">
          <p
            className={
              overridden
                ? 'text-sm font-semibold text-cas-soft line-through'
                : 'text-sm font-semibold text-cas-ink'
            }
          >
            {label}
          </p>
          <div className="flex shrink-0 items-center gap-1.5">
            {overridden ? (
              <span className="rounded bg-cas-border px-1.5 py-0.5 text-[11px] font-semibold text-cas-muted">
                False positive
              </span>
            ) : null}
            {status === 'pass' ? (
              <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                Passed
              </span>
            ) : null}
            {badge ? (
              <span className="rounded bg-mcmaster-gold/70 px-1.5 py-0.5 text-[11px] font-semibold text-cas-ink">
                {badge}
              </span>
            ) : null}
          </div>
        </div>
        <p className="mt-1 text-xs leading-relaxed text-cas-muted">{detail}</p>
      </button>

      {status !== 'pass' ? (
        <div className="mt-2 flex justify-end">
          {overridden ? (
            <button
              type="button"
              onClick={onClearFalsePositive}
              className="text-[11px] font-semibold text-mcmaster-maroon hover:underline"
            >
              Restore check
            </button>
          ) : (
            <button
              type="button"
              onClick={onMarkFalsePositive}
              className="text-[11px] font-semibold text-cas-muted hover:text-mcmaster-maroon hover:underline"
            >
              Mark as false positive
            </button>
          )}
        </div>
      ) : null}
    </div>
  )
}

export default PolicyPage
