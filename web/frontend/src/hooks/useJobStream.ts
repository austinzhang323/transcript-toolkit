import { useCallback, useEffect, useRef, useState } from 'react'
import type { ProgressEvent, RunResultPayload } from '../api/client'

export interface StreamMessage {
  type: 'progress' | 'result'
  event?: ProgressEvent
  result?: RunResultPayload
}

export function useJobStream() {
  const [logs, setLogs] = useState<ProgressEvent[]>([])
  const [result, setResult] = useState<RunResultPayload | null>(null)
  const [running, setRunning] = useState(false)
  const [jobId, setJobId] = useState<string | null>(null)
  const sourceRef = useRef<EventSource | null>(null)

  const clear = useCallback(() => {
    setLogs([])
    setResult(null)
  }, [])

  const stopStream = useCallback(() => {
    sourceRef.current?.close()
    sourceRef.current = null
    setRunning(false)
  }, [])

  const startStream = useCallback(
    (id: string) => {
      stopStream()
      clear()
      setJobId(id)
      setRunning(true)

      const source = new EventSource(`/api/jobs/${id}/stream`)
      sourceRef.current = source

      source.onmessage = (ev) => {
        const data = JSON.parse(ev.data) as StreamMessage
        if (data.type === 'progress' && data.event) {
          setLogs((prev) => [...prev, data.event!])
        }
        if (data.type === 'result' && data.result) {
          setResult(data.result)
        }
      }

      source.addEventListener('done', () => {
        stopStream()
      })

      source.onerror = () => {
        stopStream()
      }
    },
    [clear, stopStream],
  )

  useEffect(() => () => sourceRef.current?.close(), [])

  return { logs, result, running, jobId, startStream, stopStream, clear, setRunning }
}
