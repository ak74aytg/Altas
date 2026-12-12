import { useEffect, useRef, useState } from 'react'
import { askQuestion, checkHealth, getRepository, githubRepository, searchCode, submitRepository } from './api.js'

const SESSION_KEY = 'altas.repository'
const PENDING = new Set(['checking', 'queued', 'indexing'])

function readSession() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(SESSION_KEY))
    if (typeof saved?.id === 'string' && typeof saved.repository_url === 'string' &&
        githubRepository(saved.repository_url)) {
      return { id: saved.id, repository_url: saved.repository_url, status: 'checking' }
    }
  } catch {
    // The workspace is usable even when browser storage is unavailable.
  }
  return null
}

function saveSession(job) {
  try {
    if (job) {
      sessionStorage.setItem(SESSION_KEY, JSON.stringify({ id: job.id, repository_url: job.repository_url }))
    } else {
      sessionStorage.removeItem(SESSION_KEY)
    }
  } catch {
    // Keep the active workspace in memory when browser storage is unavailable.
  }
}

export default function useWorkspace() {
  const [job, setJob] = useState(readSession)
  const [repositoryUrl, setRepositoryUrl] = useState(job?.repository_url || '')
  const [repositoryError, setRepositoryError] = useState('')
  const [pollError, setPollError] = useState('')
  const [pollAttempt, setPollAttempt] = useState(0)
  const [submitting, setSubmitting] = useState(false)
  const [health, setHealth] = useState('checking')
  const [turns, setTurns] = useState([])
  const [asking, setAsking] = useState(false)
  const submission = useRef(null)
  const questionRequest = useRef(null)
  const turnNumber = useRef(0)
  const jobId = job?.id

  useEffect(() => {
    const controller = new AbortController()
    const update = async () => {
      try {
        const result = await checkHealth(controller.signal)
        if (!controller.signal.aborted) setHealth(result.status === 'ok' ? 'online' : 'offline')
      } catch {
        if (!controller.signal.aborted) setHealth('offline')
      }
    }
    update()
    const interval = window.setInterval(update, 30_000)
    return () => {
      controller.abort()
      window.clearInterval(interval)
    }
  }, [])

  useEffect(() => {
    if (!jobId) return
    const controller = new AbortController()
    let timer
    async function poll() {
      try {
        const next = await getRepository(jobId, controller.signal)
        if (controller.signal.aborted) return
        setJob(next)
        if (PENDING.has(next.status)) timer = window.setTimeout(poll, 1500)
      } catch (error) {
        if (controller.signal.aborted) return
        if (error.status === 404) {
          saveSession(null)
          setJob(null)
          setRepositoryError('This indexing job is unavailable. Index the repository again.')
        } else {
          setPollError(error.message)
        }
      }
    }
    poll()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [jobId, pollAttempt])

  useEffect(() => () => {
    submission.current?.abort()
    questionRequest.current?.abort()
  }, [])

  async function connectRepository(value) {
    if (submission.current) return
    const url = githubRepository(value)
    if (!url) {
      setRepositoryError('Enter a GitHub repository URL, such as https://github.com/pallets/click.')
      return
    }

    const controller = new AbortController()
    submission.current = controller
    setSubmitting(true)
    setRepositoryError('')
    try {
      const next = await submitRepository(url, controller.signal)
      if (controller.signal.aborted) return
      if (next.id !== jobId) {
        questionRequest.current?.abort()
        questionRequest.current = null
        setAsking(false)
        setTurns([])
      }
      setJob(next)
      setRepositoryUrl(next.repository_url)
      saveSession(next)
      retryPoll()
    } catch (error) {
      if (!controller.signal.aborted) setRepositoryError(error.message)
    } finally {
      if (submission.current === controller) {
        submission.current = null
        if (!controller.signal.aborted) setSubmitting(false)
      }
    }
  }

  function retryPoll() {
    setPollError('')
    setPollAttempt((attempt) => attempt + 1)
  }

  function editRepository(value) {
    setRepositoryUrl(value)
    setRepositoryError('')
  }

  // A turn is either an explanation ("ask") or a ranked code search ("search").
  async function sendQuestion(value, kind = 'ask', existingId) {
    const question = value.trim()
    if (!question || job?.status !== 'ready' || questionRequest.current) return

    const id = existingId ?? ++turnNumber.current
    const controller = new AbortController()
    questionRequest.current = controller
    setAsking(true)
    setTurns((previous) => existingId
      ? previous.map((turn) => turn.id === id ? { id, kind, question } : turn)
      : [...previous, { id, kind, question }],
    )
    try {
      const request = kind === 'search' ? searchCode : askQuestion
      const answer = await request(jobId, question, controller.signal)
      if (!controller.signal.aborted) {
        setTurns((previous) => previous.map((turn) => turn.id === id ? { ...turn, answer } : turn))
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setTurns((previous) => previous.map((turn) => turn.id === id ? { ...turn, error: error.message } : turn))
      }
    } finally {
      if (questionRequest.current === controller) {
        questionRequest.current = null
        if (!controller.signal.aborted) setAsking(false)
      }
    }
  }

  return {
    job, repositoryUrl, repositoryError, pollError, submitting, health, turns, asking,
    indexing: PENDING.has(job?.status),
    connectRepository, editRepository, retryPoll, sendQuestion,
  }
}
