import type { RunResultPayload, ValidationReport } from '../api/client'
import { api } from '../api/client'

interface Props {
  result: RunResultPayload | null
  projectPath: string | null
}

function extractReports(details: unknown[]): ValidationReport[] {
  const reports: ValidationReport[] = []
  for (const entry of details) {
    if (!entry || typeof entry !== 'object') continue
    const obj = entry as Record<string, unknown>
    if (obj.report && typeof obj.report === 'object') {
      reports.push(obj.report as ValidationReport)
    }
    if (obj.result && typeof obj.result === 'object') {
      const nested = (obj.result as RunResultPayload).details
      reports.push(...extractReports(nested))
    }
    if (Array.isArray(obj.details)) {
      reports.push(...extractReports(obj.details))
    }
  }
  return reports
}

export function ResultsPanel({ result, projectPath }: Props) {
  const reports = result ? extractReports(result.details) : []
  const issues = reports.flatMap((r) =>
    r.issues.map((issue) => ({
      file: r.path.split('/').pop() ?? r.path,
      ...issue,
    })),
  )
  const cleanCount = reports.filter((r) => r.issues.length === 0).length

  async function openReports() {
    if (projectPath) {
      await api.openPath(`${projectPath}/reports`)
    }
  }

  return (
    <section className="results-panel">
      <div className="results-header">
        <h3>Validation results</h3>
        <button type="button" onClick={openReports} disabled={!projectPath}>
          Open reports/
        </button>
      </div>
      {issues.length === 0 ? (
        <p className="results-empty">
          {result
            ? `${cleanCount} clean file(s), 0 issue(s)`
            : 'Validation issues appear here after running Validate.'}
        </p>
      ) : (
        <>
          <p className="results-summary">
            {cleanCount} clean file(s), {issues.length} issue(s)
          </p>
          <ul className="results-list">
            {issues.map((issue, i) => (
              <li key={i}>
                {issue.file} [{issue.kind}]{' '}
                {issue.cue != null ? `cue ${issue.cue}` : 'file'}: {issue.message}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
