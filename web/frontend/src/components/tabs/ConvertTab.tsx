import { useState } from 'react'
import { api } from '../../api/client'

interface Props {
  projectValid: boolean
  running: boolean
  onStart: (jobId: string) => void
}

export function ConvertTab({ projectValid, running, onStart }: Props) {
  const [recursive, setRecursive] = useState(true)
  const [force, setForce] = useState(false)
  const [removeBrackets, setRemoveBrackets] = useState(false)
  const [pauseThreshold, setPauseThreshold] = useState(1.5)
  const [error, setError] = useState('')

  async function run() {
    if (!projectValid) {
      setError('Set a valid project folder first.')
      return
    }
    setError('')
    try {
      const { job_id } = await api.startJob('convert', {
        recursive,
        force,
        remove_bracket_lines: removeBrackets,
        pause_threshold: pauseThreshold,
      })
      onStart(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start convert')
    }
  }

  return (
    <div className="tab-panel">
      <h2>Convert</h2>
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
          Pause threshold
          <input
            type="number"
            step="0.1"
            min={0.5}
            max={10}
            value={pauseThreshold}
            onChange={(e) => setPauseThreshold(Number(e.target.value))}
            disabled={running}
          />
        </label>
      </div>
      <button type="button" className="primary" onClick={run} disabled={running}>
        Run Convert
      </button>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
