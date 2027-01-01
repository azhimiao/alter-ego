export class APIError extends Error {
  constructor(
    public status: number,
    msg: string,
  ) {
    super(msg)
  }
}
export async function request<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const binary = body instanceof FormData || body instanceof Blob
  const method = body === undefined ? 'GET' : 'POST'
  let response: Response
  try {
    response = await fetch('/api/' + path, {
      method,
      credentials: path === 'shared' ? 'omit' : 'same-origin',
      cache: 'no-store',
      signal,
      headers: method === 'GET' || binary ? {} : { 'Content-Type': 'application/json' },
      body: method === 'GET' ? undefined : binary ? body : JSON.stringify(body),
    })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    throw new APIError(0, '连接不到本机服务。请确认 ALTER EGO 启动器正在运行。')
  }
  const value = await response.json().catch(() => null)
  if (!response.ok || !value)
    throw new APIError(
      response.status,
      typeof value?.detail === 'string' ? value.detail : '这次操作没有完成，请重试或从启动器重新打开。',
    )
  return value as T
}
export function message(e: unknown) {
  return e instanceof Error ? e.message : '操作未完成，请再试一次。'
}
export function noteDownload(obj: unknown, file: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = file
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 3000)
}
