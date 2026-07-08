import { useEffect, useState } from 'react'
import type { FileEntry } from '../../api/client'
import { api } from '../../api/client'

interface Props {
  projectValid: boolean
  running: boolean
  onStart: (jobId: string) => void
}

export function FilterTab({ projectValid, running, onStart }: Props) {
  const [scripts, setScripts] = useState<FileEntry[]>([])
  const [srtFiles, setSrtFiles] = useState<FileEntry[]>([])
  const [scriptPath, setScriptPath] = useState('')
  const [srtPath, setSrtPath] = useState('')
  const [useCorrected, setUseCorrected] = useState(false)
  const [dryRun, setDryRun] = useState(false)
  const [reportHtml, setReportHtml] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!projectValid) return
    api.listReviewScripts().then((r) => setScripts(r.files)).catch(() => {})
    api.listFiles('interviews', '.srt').then((r) => setSrtFiles(r.files)).catch(() => {})
  }, [projectValid])

  async function run() {
    if (!projectValid) {
      setError('Set a valid project folder first.')
      return
    }
    if (!scriptPath) {
      setError('Select a review script.')
      return
    }
    setError('')
    try {
      const { job_id } = await api.startJob('filter', {
        script_path: scriptPath,
        srt_path: srtPath || null,
        use_corrected: useCorrected,
        dry_run: dryRun,
        report_html: reportHtml,
      })
      onStart(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start filter')
    }
  }

  return (
    <div className="tab-panel">
      <h2>Filter</h2>
      <div className="form-row">
        <label>Review script</label>
        <select value={scriptPath} onChange={(e) => setScriptPath(e.target.value)} disabled={running}>
          <option value="">Select…</option>
          {scripts.map((f) => (
            <option key={f.path} value={f.path}>
              {f.relative}
            </option>
          ))}
        </select>
      </div>
      <div className="form-row">
        <label>SRT (single mode)</label>
        <select value={srtPath} onChange={(e) => setSrtPath(e.target.value)} disabled={running}>
          <option value="">Auto / multi-interview</option>
          {srtFiles.map((f) => (
            <option key={f.path} value={f.path}>
              {f.relative}
            </option>
          ))}
        </select>
      </div>
      <div className="options-row">
        <label>
          <input type="checkbox" checked={useCorrected} onChange={(e) => setUseCorrected(e.target.checked)} disabled={running} />
          Use corrected SRT
        </label>
        <label>
          <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} disabled={running} />
          Dry run
        </label>
        <label>
          <input type="checkbox" checked={reportHtml} onChange={(e) => setReportHtml(e.target.checked)} disabled={running} />
          HTML report
        </label>
      </div>
      <p className="tab-desc">
        Multi-interview mode auto-detects speaker headings + config/speaker-groups.json
      </p>
      <button type="button" className="primary" onClick={run} disabled={running}>
        Run Filter
      </button>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
