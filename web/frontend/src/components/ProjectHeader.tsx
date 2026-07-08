import { useState } from 'react'
import type { ProjectInfo } from '../api/client'
import { api } from '../api/client'

interface Props {
  project: ProjectInfo | null
  onProjectChange: (p: ProjectInfo) => void
  onStop: () => void
  running: boolean
}

export function ProjectHeader({ project, onProjectChange, onStop, running }: Props) {
  const [pathInput, setPathInput] = useState(project?.path ?? '')
  const [error, setError] = useState('')

  async function setProject() {
    setError('')
    try {
      const info = await api.setProject(pathInput.trim())
      onProjectChange(info)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to set project')
    }
  }

  async function openProject() {
    if (project?.path) {
      await api.openPath(project.path)
    }
  }

  return (
    <header className="project-header">
      <div className="project-row">
        <strong>Project:</strong>
        <input
          type="text"
          className="path-input"
          value={pathInput}
          onChange={(e) => setPathInput(e.target.value)}
          placeholder="/path/to/transcript-toolkit"
          disabled={running}
        />
        <button type="button" onClick={setProject} disabled={running}>
          Set path
        </button>
        <button type="button" onClick={openProject} disabled={!project?.valid || running}>
          Open in Finder
        </button>
        <button type="button" onClick={onStop} disabled={!running}>
          Stop
        </button>
      </div>
      {project?.valid ? (
        <p className="project-status ok">
          Loaded — {project.srt_count} .srt file(s) under interviews/
        </p>
      ) : (
        <p className="project-status">Not selected — needs interviews/ and config/</p>
      )}
      {error && <p className="project-status error">{error}</p>}
    </header>
  )
}
