const baseUrl = (import.meta.env?.VITE_API_BASE_URL || '/api').replace(/\/+$/, '')

class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request(path, { body, signal } = {}) {
  let response
  try {
    response = await fetch(baseUrl + path, {
      method: body ? 'POST' : 'GET',
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal,
      cache: 'no-store',
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError('Could not connect to the Altas API. Check that the API is running.')
  }

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(data?.error || `The API request failed (HTTP ${response.status}).`, response.status)
  }
  if (!data || typeof data !== 'object') {
    throw new ApiError('The API returned an unexpected response.')
  }
  return data
}

export const checkHealth = (signal) => request('/health', { signal })
export const submitRepository = (repository_url, signal) =>
  request('/repositories', { body: { repository_url }, signal })
export const getRepository = (id, signal) =>
  request(`/repositories/${encodeURIComponent(id)}`, { signal })
export const askQuestion = (id, question, signal) =>
  request(`/repositories/${encodeURIComponent(id)}/questions`, { body: { question }, signal })
export const searchCode = (id, query, signal) =>
  request(`/repositories/${encodeURIComponent(id)}/search`, { body: { query }, signal })

export function githubRepository(value) {
  const match = /^https:\/\/github\.com\/([a-z0-9][a-z0-9-]{0,38})\/([a-z0-9_.-]{1,104})\/?$/i.exec(value.trim())
  if (!match) return null
  const name = match[2].toLowerCase().replace(/\.git$/, '')
  if (['', '.', '..'].includes(name) || name.endsWith('.git') || name.length > 100) return null
  return `https://github.com/${match[1].toLowerCase()}/${name}`
}

export function citationUrl(repositoryUrl, sha, reference) {
  const repository = githubRepository(repositoryUrl)
  if (!repository || !/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/i.test(sha)) return undefined
  const { path, start_line: start, end_line: end } = reference
  const parts = path.split('/')
  if (parts.some((part) => ['', '.', '..'].includes(part))) return undefined
  const encodedPath = parts.map((part) =>
    encodeURIComponent(new TextDecoder().decode(new TextEncoder().encode(part))),
  ).join('/')
  const lines = start === end ? `L${start}` : `L${start}-L${end}`
  return `${repository}/blob/${sha}/${encodedPath}#${lines}`
}
