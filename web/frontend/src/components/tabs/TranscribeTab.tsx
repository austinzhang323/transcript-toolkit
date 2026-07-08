import { useState } from 'react'
import { api } from '../../api/client'

interface Props {
  running: boolean
  onStart: (jobId: string) => void
}

const MODELS = ['tiny', 'base', 'small', 'medium', 'large-v2', 'large-v3']

export function TranscribeTab({ running, onStart }: Props) {
  const [files, setFiles] = useState<string[]>([])
  const [pathInput, setPathInput] = useState('')
  const [model, setModel] = useState('base')
  const [language, setLanguage] = useState('')
  const [charsPerLine, setCharsPerLine] = useState(42)
  const [maxLines, setMaxLines] = useState(2)
  const [gapFrames, setGapFrames] = useState(2)
  const [fps, setFps] = useState(23.976)
  const [pauseThreshold, setPauseThreshold] = useState(1.5)
  const [alsoTxt, setAlsoTxt] = useState(true)
  const [applyCorrections, setApplyCorrections] = useState(false)
  const [validate, setValidate] = useState(false)
  const [force, setForce] = useState(false)
  const [error, setError] = useState('')

  function addFile() {
    const p = pathInput.trim()
    if (p && !files.includes(p)) {
      setFiles((prev) => [...prev, p])
      setPathInput('')
    }
  }

  async function run() {
    if (files.length === 0) {
      setError('Add at least one audio file path.')
      return
    }
    setError('')
    try {
      const { job_id } = await api.startJob('transcribe', {
        files,
        model,
        language: language || null,
        chars_per_line: charsPerLine,
        max_lines: maxLines,
        gap_frames: gapFrames,
        fps,
        pause_threshold: pauseThreshold,
        also_txt: alsoTxt,
        apply_corrections: applyCorrections,
        run_validate: validate,
        force,
      })
      onStart(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start transcribe')
    }
  }

  async function openOutput() {
    if (files[0]) {
      const dir = files[0].replace(/[/\\][^/\\]+$/, '')
      await api.openPath(dir)
    }
  }

  return (
    <div className="tab-panel">
      <h2>Transcribe</h2>
      <div className="form-row">
        <label>Audio file path</label>
        <input
          type="text"
          value={pathInput}
          onChange={(e) => setPathInput(e.target.value)}
          placeholder="/path/to/recording.mp3"
          disabled={running}
        />
        <button type="button" onClick={addFile} disabled={running}>
          Add
        </button>
      </div>
      <ul className="file-path-list">
        {files.map((f) => (
          <li key={f}>
            {f}
            <button type="button" onClick={() => setFiles((p) => p.filter((x) => x !== f))} disabled={running}>
              ×
            </button>
          </li>
        ))}
      </ul>
      <div className="settings-grid">
        <label>
          Chars per line
          <input type="number" value={charsPerLine} onChange={(e) => setCharsPerLine(Number(e.target.value))} disabled={running} />
        </label>
        <label>
          Max lines
          <input type="number" value={maxLines} onChange={(e) => setMaxLines(Number(e.target.value))} disabled={running} />
        </label>
        <label>
          Gap frames
          <input type="number" value={gapFrames} onChange={(e) => setGapFrames(Number(e.target.value))} disabled={running} />
        </label>
        <label>
          FPS
          <input type="number" step="0.001" value={fps} onChange={(e) => setFps(Number(e.target.value))} disabled={running} />
        </label>
        <label>
          TXT pause (s)
          <input type="number" step="0.1" value={pauseThreshold} onChange={(e) => setPauseThreshold(Number(e.target.value))} disabled={running} />
        </label>
        <label>
          Model
          <select value={model} onChange={(e) => setModel(e.target.value)} disabled={running}>
            {MODELS.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <label>
          Language
          <input type="text" value={language} onChange={(e) => setLanguage(e.target.value)} placeholder="auto" disabled={running} />
        </label>
      </div>
      <div className="options-row">
        <label>
          <input type="checkbox" checked={alsoTxt} onChange={(e) => setAlsoTxt(e.target.checked)} disabled={running} />
          Also write .txt
        </label>
        <label>
          <input type="checkbox" checked={applyCorrections} onChange={(e) => setApplyCorrections(e.target.checked)} disabled={running} />
          Apply corrections
        </label>
        <label>
          <input type="checkbox" checked={validate} onChange={(e) => setValidate(e.target.checked)} disabled={running} />
          Validate SRT
        </label>
        <label>
          <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} disabled={running} />
          Force overwrite
        </label>
      </div>
      <div className="action-row">
        <button type="button" className="primary" onClick={run} disabled={running}>
          Transcribe
        </button>
        <button type="button" onClick={openOutput} disabled={files.length === 0}>
          Open output folder
        </button>
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  )
}
