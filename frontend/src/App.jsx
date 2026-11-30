import { useEffect, useRef, useState } from 'react'
import { citationUrl } from './api.js'
import Icon from './Icon.jsx'
import useWorkspace from './useWorkspace.js'

const exampleRepos = [
  ['pallets/click', 'Command-line tools'],
  ['psf/requests', 'HTTP client'],
  ['encode/httpx', 'Async HTTP client'],
]

const suggestedQuestions = [
  ['search', 'Where is the main entry point?'],
  ['code', 'How are errors handled?'],
]

const jobLabels = {
  checking: 'Checking status',
  queued: 'Queued',
  indexing: 'Indexing',
  ready: 'Ready',
  failed: 'Index failed',
}

function RepositoryStatus({ workspace }) {
  const { job, indexing, pollError, retryPoll } = workspace
  if (!job) return null
  const repositoryName = job.repository_url.replace('https://github.com/', '')

  return (
    <div className="repository-status" aria-live="polite">
      <div className="status-heading">
        <span className="repo-name">{repositoryName}</span>
        <span className={`badge ${job.status}`}>{jobLabels[job.status]}</span>
      </div>
      {pollError ? (
        <>
          <p className="error-text"><Icon name="alert" size={15} />{pollError}</p>
          <button type="button" className="text-button" onClick={retryPoll}>Retry status check</button>
        </>
      ) : indexing ? (
        <>
          <div className="index-progress" role="progressbar" aria-label="Indexing repository"><span /></div>
          <p className="muted status-note">Reading the default branch and indexing Python functions.</p>
        </>
      ) : job.status === 'failed' ? (
        <p className="error-text"><Icon name="alert" size={15} />{job.error || 'Indexing failed. Try again.'}</p>
      ) : (
        <div className="status-details">
          <span>{job.function_count.toLocaleString()} {job.function_count === 1 ? 'function' : 'functions'}</span>
          <a href={`${job.repository_url}/commit/${job.commit_sha}`} target="_blank" rel="noreferrer"
            title={job.commit_sha}>
            <Icon name="branch" size={14} /><code>{job.commit_sha.slice(0, 8)}</code>
          </a>
        </div>
      )}
    </div>
  )
}

function RepositoryPanel({ workspace, inputRef }) {
  const { repositoryUrl, repositoryError, submitting, connectRepository, editRepository } = workspace

  function selectExample(name) {
    editRepository(`https://github.com/${name}`)
    inputRef.current?.focus()
  }

  return (
    <aside className="repository-panel panel" aria-labelledby="repo-title">
      <div className="panel-title">
        <span className="panel-icon"><Icon name="github" size={19} /></span>
        <h2 id="repo-title">Repository</h2>
      </div>

      <form className="repository-form" onSubmit={(event) => {
        event.preventDefault()
        connectRepository(repositoryUrl)
      }}>
        <label htmlFor="repository-url">Public GitHub URL</label>
        <div className="repo-input-wrap">
          <Icon name="link" size={16} />
          <input ref={inputRef} id="repository-url" type="text" inputMode="url" autoComplete="off"
            autoCapitalize="none" spellCheck={false} maxLength={512} value={repositoryUrl}
            disabled={submitting}
            placeholder="https://github.com/owner/repo" aria-invalid={Boolean(repositoryError)}
            aria-describedby={repositoryError ? 'repository-error' : undefined}
            onChange={(event) => editRepository(event.target.value)} />
        </div>
        {repositoryError && <p id="repository-error" className="error-text" role="alert">
          <Icon name="alert" size={15} />{repositoryError}
        </p>}
        <button type="submit" className="index-button primary-button" disabled={submitting || !repositoryUrl.trim()}>
          {submitting ? <span className="spinner" /> : <Icon name="layers" size={17} />}
          {submitting ? 'Submitting…' : 'Index repository'}
        </button>
      </form>

      <RepositoryStatus workspace={workspace} />

      <div className="example-repos">
        <h3>Try a repository</h3>
        <ul>
          {exampleRepos.map(([name, description]) => (
            <li key={name}>
              <button type="button" disabled={submitting} onClick={() => selectExample(name)}>
                <span className="example-icon"><Icon name="code" size={16} /></span>
                <span className="example-label"><span>{name}</span><small>{description}</small></span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </aside>
  )
}

function InlineCode({ text }) {
  return text.split(/(`[^`\n]+`)/).map((part, index) =>
    part.startsWith('`') && part.endsWith('`') && part.length > 1
      ? <code key={index}>{part.slice(1, -1)}</code>
      : part,
  )
}

function Reference({ reference, repositoryUrl, sha }) {
  const url = citationUrl(repositoryUrl, sha, reference)
  const lines = reference.start_line === reference.end_line
    ? `Line ${reference.start_line}`
    : `Lines ${reference.start_line}–${reference.end_line}`
  const Element = url ? 'a' : 'span'
  return (
    <Element className="citation" href={url} target={url ? '_blank' : undefined} rel={url ? 'noreferrer' : undefined}
      title={reference.qualified_name}>
      <Icon name="file" size={15} />
      <span className="citation-path">{reference.path}</span>
      <span className="citation-lines">{lines}</span>
      {url && <Icon name="link" size={13} />}
    </Element>
  )
}

function Answer({ answer, repositoryUrl }) {
  return (
    <>
      {answer.findings.map((finding, index) => (
        <div className="finding" key={index}>
          <p><InlineCode text={finding.explanation} /></p>
          <div className="references">
            {finding.references.map((reference) => (
              <Reference key={`${reference.path}:${reference.start_line}:${reference.end_line}:${reference.qualified_name}`}
                reference={reference} repositoryUrl={repositoryUrl} sha={answer.commit_sha} />
            ))}
          </div>
        </div>
      ))}
      {answer.uncertainty.length > 0 && (
        <div className="uncertainty">
          <h4><Icon name="alert" size={16} />Open questions</h4>
          <ul>{answer.uncertainty.map((item) => <li key={item}><InlineCode text={item} /></li>)}</ul>
        </div>
      )}
    </>
  )
}

function ChatTurn({ turn, workspace }) {
  return (
    <article className="chat-turn">
      <div className="user-message"><p>{turn.question}</p></div>
      <div className="assistant-message">
        <span className="assistant-icon"><Icon name="brand" size={18} /></span>
        <div className="assistant-body">
          <h3>Altas</h3>
          {turn.answer ? <Answer answer={turn.answer} repositoryUrl={workspace.job.repository_url} />
            : turn.error ? (
              <div className="answer-error" role="alert">
                <p>{turn.error}</p>
                <button type="button" className="text-button" disabled={workspace.asking}
                  onClick={() => workspace.sendQuestion(turn.question, turn.id)}>
                  <Icon name="refresh" size={14} /> Retry question
                </button>
              </div>
            ) : (
              <div className="answer-loading" role="status">
                <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
                Finding evidence in the repository…
              </div>
            )}
        </div>
      </div>
    </article>
  )
}

function ChatWelcome({ indexing, ready, chooseQuestion }) {
  return (
    <div className="chat-welcome">
      <span className={`welcome-icon${indexing ? ' indexing' : ''}`}>
        <Icon name={indexing ? 'layers' : 'message'} size={27} />
      </span>
      <h3>{ready ? 'Ask about the code' : indexing ? 'Preparing the repository' : 'Start with a repository'}</h3>
      <p>{ready ? 'Explore how this repository works, one question at a time.'
        : indexing ? 'You can draft a question while the index builds.'
          : 'Index a repository to ask about its implementation.'}</p>
      <div className="suggested-questions">
        {suggestedQuestions.map(([icon, question]) => (
          <button type="button" key={question} onClick={() => chooseQuestion(question)}>
            <Icon name={icon} size={15} />{question}
          </button>
        ))}
      </div>
    </div>
  )
}

function ChatPanel({ workspace }) {
  const [draft, setDraft] = useState('')
  const composer = useRef(null)
  const transcript = useRef(null)
  const { turns, job, asking, indexing, sendQuestion } = workspace
  const ready = job?.status === 'ready'

  useEffect(() => {
    if (!turns.length || !transcript.current) return
    const viewport = transcript.current
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    viewport.scrollTo({ top: viewport.scrollHeight, behavior: reducedMotion ? 'auto' : 'smooth' })
  }, [turns])

  function chooseQuestion(question) {
    setDraft(question)
    composer.current?.focus()
  }

  function submit(event) {
    event.preventDefault()
    if (!ready || asking || !draft.trim()) return
    sendQuestion(draft)
    setDraft('')
  }

  return (
    <section className="chat-panel panel" aria-labelledby="chat-title">
      <div className="panel-title chat-header">
        <span className="panel-icon"><Icon name="message" size={20} /></span>
        <h2 id="chat-title">Codebase chat</h2>
        <span className={`badge chat-badge ${ready ? 'ready' : ''}`}>
          {ready && <Icon name="check" size={13} />}
          {ready ? 'Ready to ask' : indexing ? 'Indexing' : 'Awaiting repository'}
        </span>
      </div>

      <div className="chat-transcript" ref={transcript} role="log" aria-label="Conversation" aria-live="polite"
        tabIndex={turns.length ? 0 : undefined}>
        {turns.length ? turns.map((turn) => <ChatTurn key={turn.id} turn={turn} workspace={workspace} />)
          : <ChatWelcome indexing={indexing} ready={ready} chooseQuestion={chooseQuestion} />}
      </div>

      <div className="composer-area">
        <form className="composer" onSubmit={submit}>
          <label className="sr-only" htmlFor="question">Question about the repository</label>
          <textarea ref={composer} id="question" value={draft} rows={1} maxLength={2000}
            placeholder="Ask how the code works…"
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && ready && !asking) {
                submit(event)
              }
            }} />
          <button type="submit" className="send-button primary-button" disabled={!ready || asking || !draft.trim()}
            aria-label="Send question" title="Send question">
            {asking ? <span className="spinner" /> : <Icon name="send" size={17} />}
          </button>
        </form>
        <p className="composer-hint"><Icon name="link" size={13} /> Answers link to the indexed commit.</p>
      </div>
    </section>
  )
}

export default function App() {
  const workspace = useWorkspace()
  const repositoryInput = useRef(null)
  const healthLabel = { checking: 'Checking API', online: 'API connected', offline: 'API unavailable' }[workspace.health]

  return (
    <>
      <header className="top-bar">
        <div className="top-content">
          <h1 className="brand" aria-label="Altas codebase explorer">
            <span className="brand-icon"><Icon name="brand" size={24} /></span>
            <span>altas<span className="brand-period">.</span></span>
          </h1>
          <span className={`health health-${workspace.health}`} role="status">
            <span className="health-dot" />{healthLabel}
          </span>
        </div>
      </header>

      <main className="main-content">
        <aside className="scope-note" aria-label="Altas coverage and roadmap">
          <div>
            <h2><Icon name="alert" size={16} /> Current limitations</h2>
            <p>
              Altas indexes Python functions in public GitHub repos. Answers can miss entry points or behavior
              defined outside those functions. Each question is handled independently.
            </p>
          </div>
          <div>
            <h2>Planned improvements</h2>
            <p>
              Index docs and configuration, support more languages, trace calls across files, and keep context
              across follow-up questions.
            </p>
          </div>
        </aside>

        <div className="workspace">
          <RepositoryPanel workspace={workspace} inputRef={repositoryInput} />
          <ChatPanel workspace={workspace} />
        </div>
      </main>
    </>
  )
}
