// Единственное место, где фронтенд знает адреса API. Компоненты вызывают эти функции,
// а не fetch напрямую. Типы повторяют схемы Pydantic из backend/app/api/.

export interface TaskOut {
  task_id: string
  state: string
  result?: unknown
  error?: string | null
}

export interface User {
  id: number
  login: string
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!resp.ok) {
    throw new ApiError(resp.status, `${init?.method ?? 'GET'} ${path}: ${resp.status}`)
  }
  // 204 приходит без тела: json() на нём падает.
  if (resp.status === 204) {
    return undefined as T
  }
  return (await resp.json()) as T
}

export const api = {
  login: (login: string, password: string) =>
    request<User>('/auth/login', { method: 'POST', body: JSON.stringify({ login, password }) }),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
  me: () => request<User>('/auth/me'),
  ready: () => request<Record<string, string>>('/health/ready'),
  enqueueDemo: (n: number) =>
    request<TaskOut>('/tasks/demo', { method: 'POST', body: JSON.stringify({ n }) }),
  getTask: (id: string) => request<TaskOut>(`/tasks/${encodeURIComponent(id)}`),
}
