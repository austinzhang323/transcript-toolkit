import { useState } from 'react'
import { api } from '../../api/client'

interface Props {
  projectValid: boolean
  running: boolean
  onStart: (jobId: string) => void
}

export function ValidateTab({ projectValid, running, onStart }: Props) {
  const [recursive, setRecursive] = useState(true)
  const [error, setError] = useState('')

  async function run() {
    if (!projectValid) {
      setError('Set a valid project folder first.')
      return
    }
    setError('')
    try {
      const { job_id } = await api.startJob('validate', { recursive })
      onStart(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start validate')
    }
  }

  return (
    <div className="tab-panel">
      <h2>Validate</h2>
      <div className="options-row">
        <label>
          <input type="checkbox" checked={recursive} onChange={(e) => setRecursive(e.target.checked)} disabled={running} />
          Recursive (interviews/)
        </label>
      </div>
      <button type="button" className="primary" onClick={run} disabled={running}>
        Run Validate
      </button>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
