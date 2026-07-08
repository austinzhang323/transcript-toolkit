import type { ProjectInfo } from '../api/client'

interface Props {
  project: ProjectInfo | null
}

export function GettingStartedBar({ project }: Props) {
  const loaded = project?.valid ?? false

  return (
    <section className="guide-bar">
      <h2>How to use</h2>
      {loaded ? (
        <>
          <p className="guide-done">Step 1 — Project folder: DONE</p>
          <p>
            Step 2 — Open the Pipeline tab, keep all four steps checked, click Run All
          </p>
          <p className="guide-muted">
            Loaded: {project?.path} | Optional: use other tabs for Filter, Speed Up, or
            Transcribe.
          </p>
        </>
      ) : (
        <>
          <p>Step 1 — Enter your transcript-toolkit folder path and click Set path</p>
          <p className="guide-muted">(the folder that contains interviews/ and config/)</p>
          <p>Step 2 — Then click Run All on the Pipeline tab to process every interview.</p>
        </>
      )}
    </section>
  )
}
