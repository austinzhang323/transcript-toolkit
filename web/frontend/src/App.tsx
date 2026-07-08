import { useCallback, useEffect, useState } from 'react'
import type { ProjectInfo } from './api/client'
import { api } from './api/client'
import { GettingStartedBar } from './components/GettingStartedBar'
import { LogPanel } from './components/LogPanel'
import { ProjectHeader } from './components/ProjectHeader'
import { ResultsPanel } from './components/ResultsPanel'
import { TabBar, type TabName } from './components/TabBar'
import { ConvertTab } from './components/tabs/ConvertTab'
import { CorrectTab } from './components/tabs/CorrectTab'
import { FilterTab } from './components/tabs/FilterTab'
import { PipelineTab } from './components/tabs/PipelineTab'
import { SpeedUpTab } from './components/tabs/SpeedUpTab'
import { TranscribeTab } from './components/tabs/TranscribeTab'
import { ValidateTab } from './components/tabs/ValidateTab'
import { useJobStream } from './hooks/useJobStream'
import './App.css'

function App() {
  const [connected, setConnected] = useState(false)
  const [project, setProject] = useState<ProjectInfo | null>(null)
  const [tab, setTab] = useState<TabName>('Pipeline')
  const { logs, result, running, jobId, startStream, stopStream } = useJobStream()

  useEffect(() => {
    api.health().then(() => setConnected(true)).catch(() => setConnected(false))
    api.getProject().then(setProject).catch(() => {})
  }, [])

  const handleStart = useCallback(
    (jobId: string) => {
      startStream(jobId)
    },
    [startStream],
  )

  const handleStop = useCallback(async () => {
    if (jobId) {
      await api.cancelJob(jobId)
    }
    stopStream()
  }, [jobId, stopStream])

  const projectValid = project?.valid ?? false

  return (
    <div className="app">
      <header className="app-title">
        <h1>Transcript Toolkit</h1>
        <span className={connected ? 'badge ok' : 'badge error'}>
          {connected ? 'Connected' : 'Disconnected'}
        </span>
      </header>

      <ProjectHeader
        project={project}
        onProjectChange={setProject}
        onStop={handleStop}
        running={running}
      />

      <GettingStartedBar project={project} />

      <TabBar active={tab} onSelect={setTab} disabled={running} />

      <main className="tab-content">
        {tab === 'Pipeline' && (
          <PipelineTab projectValid={projectValid} running={running} onStart={handleStart} />
        )}
        {tab === 'Convert' && (
          <ConvertTab projectValid={projectValid} running={running} onStart={handleStart} />
        )}
        {tab === 'Correct' && (
          <CorrectTab projectValid={projectValid} running={running} onStart={handleStart} />
        )}
        {tab === 'Validate' && (
          <ValidateTab projectValid={projectValid} running={running} onStart={handleStart} />
        )}
        {tab === 'Filter' && (
          <FilterTab projectValid={projectValid} running={running} onStart={handleStart} />
        )}
        {tab === 'Speed Up' && (
          <SpeedUpTab projectValid={projectValid} running={running} onStart={handleStart} />
        )}
        {tab === 'Transcribe' && (
          <TranscribeTab running={running} onStart={handleStart} />
        )}
      </main>

      <LogPanel logs={logs} />
      <ResultsPanel result={result} projectPath={project?.path ?? null} />
    </div>
  )
}

export default App
