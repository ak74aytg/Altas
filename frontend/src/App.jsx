import { useEffect, useRef, useState } from 'react'
import { citationUrl } from './api.js'
import Icon from './Icon.jsx'
import useWorkspace from './useWorkspace.js'

const exampleRepos = [
  ['pallets/click', 'Python · Command-line tools'],
  ['sindresorhus/ky', 'TypeScript · HTTP client'],
  ['tj/commander.js', 'JavaScript · CLI framework'],
]

const modes = {
  ask: {
    label: 'Ask',
    icon: 'message',
    placeholder: 'Ask how the code works…',
    hint: 'Answers link to the indexed commit.',
    loading: 'Finding evidence in the repository…',
    suggestions: [['search', 'Where is the main entry point?'], ['code', 'How are errors handled?']],
  },
  search: {
    label: 'Search',
    icon: 'search',
    placeholder: 'Search by identifier, keyword, or behavior…',
    hint: 'Hybrid keyword + semantic ranking over code chunks.',
    loading: 'Ranking code chunks…',
    suggestions: [['search', 'parse arguments'], ['code', 'retry request on failure']],
  },
}

const languageNames = {
  javascript: 'JavaScript', typescript: 'TypeScript', tsx: 'TSX', cpp: 'C++', csharp: 'C#', php: 'PHP',
  html: 'HTML', css: 'CSS', json: 'JSON', yaml: 'YAML', toml: 'TOML', sql: 'SQL',
}
const languageName = (language) =>
  languageNames[language] || language.charAt(0).toUpperCase() + language.slice(1)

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
          <p className="muted status-note">Reading the default branch and splitting source files into code chunks.</p>
        </>
      ) : job.status === 'failed' ? (
        <p className="error-text"><Icon name="alert" size={15} />{job.error || 'Indexing failed. Try again.'}</p>
      ) : (
        <>
          <div className="status-details">
            <span>{job.chunk_count.toLocaleString()} {job.chunk_count === 1 ? 'code chunk' : 'code chunks'}</span>
            <a href={`${job.repository_url}/commit/${job.commit_sha}`} target="_blank" rel="noreferrer"
              title={job.commit_sha}>
              <Icon name="branch" size={14} /><code>{job.commit_sha.slice(0, 8)}</code>
            </a>
          </div>
          <LanguageBreakdown languages={job.languages} total={job.chunk_count} />
        </>
      )}
    </div>
  )
}

function LanguageBreakdown({ languages, total }) {
  const entries = Object.entries(languages || {})
  if (!entries.length || !total) return null
  const shown = entries.slice(0, 5)
  const others = entries.slice(5).reduce((sum, [, count]) => sum + count, 0)
  if (others) shown.push(['other', others])
  return (
    <div className="languages">
      <div className="language-bar" aria-hidden="true">
        {shown.map(([language, count], index) => (
          <span key={language} className={`lang-${index}`} style={{ flexGrow: count }} />
        ))}
      </div>
      <ul aria-label="Indexed languages">
        {shown.map(([language, count], index) => (
          <li key={language}>
            <i className={`lang-${index}`} />{language === 'other' ? 'Other' : languageName(language)}
            <span>{Math.max(1, Math.round((count / total) * 100))}%</span>
          </li>
        ))}
      </ul>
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

function Reference({ reference, repositoryUrl, sha, children }) {
  const url = citationUrl(repositoryUrl, sha, reference)
  const lines = reference.start_line === reference.end_line
    ? `Line ${reference.start_line}`
    : `Lines ${reference.start_line}–${reference.end_line}`
  const Element = url ? 'a' : 'span'
  return (
    <Element className="citation" href={url} target={url ? '_blank' : undefined} rel={url ? 'noreferrer' : undefined}
      title={`${languageName(reference.language)} · ${reference.path}`}>
      {children}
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
              <Reference key={`${reference.path}:${reference.start_line}:${reference.end_line}`}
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

function SearchResults({ answer, repositoryUrl }) {
  if (!answer.results.length) {
    return <p className="muted">No code chunks matched this search.</p>
  }
  const best = answer.results[0].score || 1
  return (
    <ol className="search-results">
      {answer.results.map((reference, index) => (
        <li key={`${reference.path}:${reference.start_line}:${reference.end_line}`}>
          <Reference reference={reference} repositoryUrl={repositoryUrl} sha={answer.commit_sha}>
            <span className="result-rank">{index + 1}</span>
          </Reference>
          <span className="result-meta">
            <span className="lang-tag">{languageName(reference.language)}</span>
            <span className="score-bar" title={`Fused rank score ${reference.score.toFixed(4)}`}>
              <span style={{ width: `${Math.max(6, (reference.score / best) * 100)}%` }} />
            </span>
          </span>
        </li>
      ))}
    </ol>
  )
}

function ChatTurn({ turn, workspace }) {
  const search = turn.kind === 'search'
  const Result = search ? SearchResults : Answer
  return (
    <article className="chat-turn">
      <div className="user-message">
        <p>{search && <Icon name="search" size={14} className="turn-kind" />}{turn.question}</p>
      </div>
      <div className="assistant-message">
        <span className="assistant-icon"><Icon name={search ? 'search' : 'brand'} size={18} /></span>
        <div className="assistant-body">
          <h3>{search ? `Search results${turn.answer ? ` · ${turn.answer.results.length}` : ''}` : 'Altas'}</h3>
          {turn.answer ? <Result answer={turn.answer} repositoryUrl={workspace.job.repository_url} />
            : turn.error ? (
              <div className="answer-error" role="alert">
                <p>{turn.error}</p>
                <button type="button" className="text-button" disabled={workspace.asking}
                  onClick={() => workspace.sendQuestion(turn.question, turn.kind, turn.id)}>
                  <Icon name="refresh" size={14} /> {search ? 'Retry search' : 'Retry question'}
                </button>
              </div>
            ) : (
              <div className="answer-loading" role="status">
                <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
                {modes[turn.kind].loading}
              </div>
            )}
        </div>
      </div>
    </article>
  )
}

function ChatWelcome({ indexing, ready, mode, chooseQuestion }) {
  return (
    <div className="chat-welcome">
      <span className={`welcome-icon${indexing ? ' indexing' : ''}`}>
        <Icon name={indexing ? 'layers' : 'message'} size={27} />
      </span>
      <h3>{ready ? (mode === 'search' ? 'Search the code' : 'Ask about the code')
        : indexing ? 'Preparing the repository' : 'Start with a repository'}</h3>
      <p>{ready ? (mode === 'search' ? 'Find code chunks by name, keyword, or behavior.'
        : 'Explore how this repository works, one question at a time.')
        : indexing ? 'You can draft a question while the index builds.'
          : 'Index a repository to ask about its implementation.'}</p>
      <div className="suggested-questions">
        {modes[mode].suggestions.map(([icon, question]) => (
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
  const [mode, setMode] = useState('ask')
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
    sendQuestion(draft, mode)
    setDraft('')
  }

  return (
    <section className="chat-panel panel" aria-labelledby="chat-title">
      <div className="panel-title chat-header">
        <span className="panel-icon"><Icon name="message" size={20} /></span>
        <h2 id="chat-title">Codebase chat</h2>
        <div className="mode-toggle" role="radiogroup" aria-label="Chat mode">
          {Object.entries(modes).map(([key, { label, icon }]) => (
            <button type="button" key={key} role="radio" aria-checked={mode === key}
              className={mode === key ? 'active' : undefined}
              onClick={() => { setMode(key); composer.current?.focus() }}>
              <Icon name={icon} size={14} />{label}
            </button>
          ))}
        </div>
        <span className={`badge chat-badge ${ready ? 'ready' : ''}`}>
          {ready && <Icon name="check" size={13} />}
          {ready ? 'Ready to ask' : indexing ? 'Indexing' : 'Awaiting repository'}
        </span>
      </div>

      <div className="chat-transcript" ref={transcript} role="log" aria-label="Conversation" aria-live="polite"
        tabIndex={turns.length ? 0 : undefined}>
        {turns.length ? turns.map((turn) => <ChatTurn key={turn.id} turn={turn} workspace={workspace} />)
          : <ChatWelcome indexing={indexing} ready={ready} mode={mode} chooseQuestion={chooseQuestion} />}
      </div>

      <div className="composer-area">
        <form className="composer" onSubmit={submit}>
          <label className="sr-only" htmlFor="question">
            {mode === 'search' ? 'Search the repository' : 'Question about the repository'}
          </label>
          <textarea ref={composer} id="question" value={draft} rows={1} maxLength={2000}
            placeholder={modes[mode].placeholder}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && ready && !asking) {
                submit(event)
              }
            }} />
          <button type="submit" className="send-button primary-button" disabled={!ready || asking || !draft.trim()}
            aria-label={mode === 'search' ? 'Run search' : 'Send question'}
            title={mode === 'search' ? 'Run search' : 'Send question'}>
            {asking ? <span className="spinner" /> : <Icon name={mode === 'search' ? 'search' : 'send'} size={17} />}
          </button>
        </form>
        <p className="composer-hint"><Icon name="link" size={13} /> {modes[mode].hint}</p>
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
            <ul>
              <li>Only public GitHub repositories are supported, indexed from the default branch.</li>
              <li>Source files are split into fixed-size code chunks for every language Tree-sitter recognizes.</li>
              <li>Chunks don't know about calls across files, so answers can miss behavior spread over several
                places.</li>
              <li>Search sometimes ranks README and documentation chunks above the source code, so an answer can
                report no findings even when the implementation exists.</li>
              <li>Each question is handled independently.</li>
            </ul>
          </div>
          <div>
            <h2>Planned improvements</h2>
            <p>
              Build a call graph with symbol resolution and dependency analysis, index docs and configuration,
              and keep context across follow-up questions.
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
