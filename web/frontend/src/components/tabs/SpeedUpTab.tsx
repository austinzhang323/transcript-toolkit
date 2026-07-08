import { useEffect, useState } from 'react'
import type { FileEntry } from '../../api/client'
import { api } from '../../api/client'

interface Props {
  projectValid: boolean
  running: boolean
  onStart: (jobId: string) => void
}

export function SpeedUpTab({ projectValid, running, onStart }: Props) {
  const [allSrt, setAllSrt] = useState<FileEntry[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [speed, setSpeed] = useState(120)
  const [force, setForce] = useState(false)
  const [dryRun, setDryRun] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!projectValid) return
    api.listFiles('interviews', '.srt').then((r) => setAllSrt(r.files)).catch(() => {})
  }, [projectValid])

  async function addCorrected() {
    const { files } = await api.listCorrectedSrt()
    setSelected((prev) => {
      const next = new Set(prev)
      files.forEach((f) => next.add(f.path))
      return [...next]
    })
  }

  function toggle(path: string) {
    setSelected((prev) =>
      prev.includes(path) ? prev.filter((p) => p !== path) : [...prev, path],
    )
  }

  async function run() {
    if (selected.length === 0) {
      setError('Add at least one SRT file.')
      return
    }
    setError('')
    try {
      const { job_id } = await api.startJob('speed-up', {
        files: selected,
        speed,
        force,
        dry_run: dryRun,
      })
      onStart(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start speed-up')
    }
  }

  return (
    <div className="tab-panel">
      <h2>Speed Up</h2>
      <div className="file-picker">
        <div className="file-list">
          {allSrt.map((f) => (
            <label key={f.path} className="file-item">
              <input
                type="checkbox"
                checked={selected.includes(f.path)}
                onChange={() => toggle(f.path)}
                disabled={running}
              />
              {f.relative}
            </label>
          ))}
        </div>
        <div className="file-actions">
          <button type="button" onClick={addCorrected} disabled={running || !projectValid}>
            Add all corrected
          </button>
          <button type="button" onClick={() => setSelected([])} disabled={running}>
            Clear
          </button>
        </div>
      </div>
      <div className="options-row">
        <label>
          Speed %
          <input
            type="number"
            min={50}
            max={200}
            value={speed}
            onChange={(e) => setSpeed(Number(e.target.value))}
            disabled={running}
          />
        </label>
        <label>
          <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} disabled={running} />
          Force
        </label>
        <label>
          <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} disabled={running} />
          Dry run
        </label>
      </div>
      <button type="button" className="primary" onClick={run} disabled={running}>
        Run Speed Up
      </button>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
