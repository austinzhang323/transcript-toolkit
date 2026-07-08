import { useState } from 'react'
import { api } from '../../api/client'

const STEPS = [
  { id: 'convert', label: '1. Convert SRT → plain-text (.txt)' },
  { id: 'correct', label: '2. Apply corrections from config/corrections.json' },
  { id: 'regen_txt', label: '3. Regenerate corrected .txt files' },
  { id: 'validate', label: '4. Validate source .srt files' },
] as const

interface Props {
  projectValid: boolean
  running: boolean
  onStart: (jobId: string) => void
}

export function PipelineTab({ projectValid, running, onStart }: Props) {
  const [steps, setSteps] = useState<string[]>(STEPS.map((s) => s.id))
  const [error, setError] = useState('')

  function toggle(id: string) {
    setSteps((prev) =>
      prev.includes(id) ? prev.filter((s) => s !== id) : [...prev, id],
    )
  }

  async function runAll() {
    if (!projectValid) {
      setError('Set a valid project folder first.')
      return
    }
    if (steps.length === 0) {
      setError('Select at least one pipeline step.')
      return
    }
    setError('')
    try {
      const { job_id } = await api.startJob('pipeline', { steps })
      onStart(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start pipeline')
    }
  }

  return (
    <div className="tab-panel">
      <h2>Process all interviews</h2>
      <p className="tab-desc">
        Runs these steps on every .srt file under interviews/ (same as the README workflow).
      </p>
      <div className="checkbox-group">
        {STEPS.map((step) => (
          <label key={step.id}>
            <input
              type="checkbox"
              checked={steps.includes(step.id)}
              onChange={() => toggle(step.id)}
              disabled={running}
            />
            {step.label}
          </label>
        ))}
      </div>
      <button type="button" className="primary" onClick={runAll} disabled={running}>
        Run All
      </button>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
