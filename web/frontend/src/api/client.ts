export interface ProjectInfo {
  valid: boolean
  path: string | null
  srt_count: number
}

export interface FileEntry {
  path: string
  name: string
  relative: string
}

export interface ProgressEvent {
  level: string
  message: string
  step?: string | null
  current?: number
  total?: number
}

export interface RunResultPayload {
  succeeded: number
  skipped: number
  failed: number
  exit_code: number
  details: unknown[]
}

export interface ValidationIssue {
  kind: string
  cue: number | null
  message: string
}

export interface ValidationReport {
  path: string
  issues: ValidationIssue[]
}

const API = '/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    ...init,
  })
  if (!res.ok) {
    const body = await res.text()
    throw new Error(body || res.statusText)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<{ status: string }>('/health'),
  getProject: () => request<ProjectInfo>('/project'),
  setProject: (path: string) =>
    request<ProjectInfo>('/project', {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),
  listFiles: (root = 'interviews', suffix?: string) => {
    const params = new URLSearchParams({ root })
    if (suffix) params.set('suffix', suffix)
    return request<{ files: FileEntry[] }>(`/files?${params}`)
  },
  listReviewScripts: () => request<{ files: FileEntry[] }>('/files/review-scripts'),
  listCorrectedSrt: () => request<{ files: FileEntry[] }>('/files/corrected-srt'),
  startJob: (endpoint: string, body: unknown) =>
    request<{ job_id: string }>(`/jobs/${endpoint}`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  cancelJob: (jobId: string) =>
    request<{ ok: boolean }>(`/jobs/${jobId}/cancel`, { method: 'POST' }),
  openPath: (path: string) =>
    request<{ ok: boolean }>('/open', {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),
}
