import type { ProgressEvent } from '../api/client'

interface Props {
  logs: ProgressEvent[]
}

const LEVEL_CLASS: Record<string, string> = {
  info: 'log-info',
  ok: 'log-ok',
  skip: 'log-skip',
  warn: 'log-warn',
  error: 'log-error',
}

export function LogPanel({ logs }: Props) {
  const last = logs[logs.length - 1]
  const progress =
    last?.total && last.total > 0
      ? Math.round(((last.current ?? 0) / last.total) * 100)
      : null

  return (
    <section className="log-panel">
      <h3>Log</h3>
      {progress !== null && (
        <div className="progress-bar">
          <div className="progress-fill" style={{ width: `${progress}%` }} />
        </div>
      )}
      <div className="log-scroll">
        {logs.length === 0 ? (
          <p className="log-empty">Output appears here when a job runs.</p>
        ) : (
          logs.map((entry, i) => (
            <div key={i} className={`log-line ${LEVEL_CLASS[entry.level] ?? 'log-info'}`}>
              {entry.message}
            </div>
          ))
        )}
      </div>
    </section>
  )
}
