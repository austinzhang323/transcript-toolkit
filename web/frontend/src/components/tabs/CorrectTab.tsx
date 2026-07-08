import { useState } from 'react'
import { api } from '../../api/client'

interface Props {
  projectValid: boolean
  running: boolean
  onStart: (jobId: string) => void
}

export function CorrectTab({ projectValid, running, onStart }: Props) {
  const [recursive, setRecursive] = useState(true)
  const [force, setForce] = useState(true)
  const [removeBrackets, setRemoveBrackets] = useState(true)
  const [dryRun, setDryRun] = useState(false)
  const [reportHtml, setReportHtml] = useState('')
  const [error, setError] = useState('')

  async function run() {
    if (!projectValid) {
      setError('Set a valid project folder first.')
      return
    }
    setError('')
    try {
      const { job_id } = await api.startJob('correct', {
        recursive,
        force,
        remove_bracket_lines: removeBrackets,
        dry_run: dryRun,
        report_html: reportHtml.trim() || null,
      })
      onStart(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start correct')
    }
  }

  return (
    <div className="tab-panel">
      <h2>Correct</h2>
      <div className="options-row">
        <label>
          <input type="checkbox" checked={recursive} onChange={(e) => setRecursive(e.target.checked)} disabled={running} />
          Recursive
        </label>
        <label>
          <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} disabled={running} />
          Force overwrite
        </label>
        <label>
          <input type="checkbox" checked={removeBrackets} onChange={(e) => setRemoveBrackets(e.target.checked)} disabled={running} />
          Remove bracket lines
        </label>
        <label>
          <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} disabled={running} />
          Dry run
        </label>
      </div>
      <div className="options-row">
        <label className="grow">
          HTML report (optional)
          <input
            type="text"
            value={reportHtml}
            onChange={(e) => setReportHtml(e.target.value)}
            placeholder="reports/corrections.html"
            disabled={running}
          />
        </label>
      </div>
      <button type="button" className="primary" onClick={run} disabled={running}>
        Run Correct
      </button>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
