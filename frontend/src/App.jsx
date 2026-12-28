import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, AlertCircle, ArrowUpRight, BookOpen, Check, ChevronRight,
  FileArchive, FileCode2, FileSpreadsheet, FileText, Gauge, Layers3,
  LoaderCircle, MessageSquareText,
  Plus, Search, Send, ShieldCheck, Sparkles, Trash2, UploadCloud, Workflow, X,
  Menu, FolderOpen, SlidersHorizontal, Bot, UserRound,
} from 'lucide-react'

// In local Vite development, use the same-origin /api proxy from vite.config.js.
// In production, VITE_API_URL may still point to a separately hosted API.
const API_URL = (import.meta.env.DEV ? '' : (import.meta.env.VITE_API_URL ?? '')).replace(/\/$/, '')
const ACCEPTED = ['.pdf', '.docx', '.pptx', '.xlsx', '.csv', '.html', '.htm', '.md', '.markdown', '.txt']

async function api(path, options = {}) {
  const response = await fetch(`${API_URL}${path}`, options)
  const contentType = response.headers.get('content-type') || ''
  const payload = contentType.includes('application/json') ? await response.json() : await response.text()
  if (!response.ok) {
    const message = payload?.detail || payload?.message || payload || `Request failed (${response.status})`
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message))
  }
  return payload
}

function formatBytes(bytes) {
  if (!bytes) return '—'
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function fileIcon(type) {
  if (type === 'xlsx' || type === 'csv') return FileSpreadsheet
  if (type === 'pptx') return Layers3
  if (['html', 'htm', 'md', 'markdown', 'txt'].includes(type)) return FileCode2
  if (type === 'pdf') return FileText
  return FileArchive
}

function AmbientScene() {
  return (
    <div className="ambient-scene" aria-hidden="true">
      <div className="ambient-glow glow-a" />
      <div className="ambient-glow glow-b" />
      <svg className="ambient-svg" viewBox="0 0 1440 960" preserveAspectRatio="xMidYMid slice" role="presentation">
        <defs>
          <linearGradient id="orbitStroke" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#8ba7ff" stopOpacity="0" />
            <stop offset=".48" stopColor="#8ba7ff" stopOpacity=".32" />
            <stop offset="1" stopColor="#b69cff" stopOpacity="0" />
          </linearGradient>
          <radialGradient id="coreGlow">
            <stop offset="0" stopColor="#91aaff" stopOpacity=".2" />
            <stop offset="1" stopColor="#91aaff" stopOpacity="0" />
          </radialGradient>
          <pattern id="microGrid" width="54" height="54" patternUnits="userSpaceOnUse">
            <path d="M54 0H0V54" fill="none" stroke="#9aaeff" strokeOpacity=".045" strokeWidth=".7" />
            <circle cx="0" cy="0" r="1" fill="#a8b8ff" fillOpacity=".16" />
          </pattern>
        </defs>
        <rect width="1440" height="960" fill="url(#microGrid)" />
        <circle cx="1120" cy="150" r="390" fill="url(#coreGlow)" />
        <g className="svg-orbit orbit-a">
          <ellipse cx="1120" cy="150" rx="470" ry="170" transform="rotate(-22 1120 150)" fill="none" stroke="url(#orbitStroke)" strokeWidth="1.2" strokeDasharray="3 11" />
        </g>
        <g className="svg-orbit orbit-b">
          <ellipse cx="1120" cy="150" rx="360" ry="230" transform="rotate(36 1120 150)" fill="none" stroke="url(#orbitStroke)" strokeWidth="1" />
        </g>
        <path className="svg-flow flow-a" d="M-80 680C240 520 390 830 690 670S1110 440 1530 620" fill="none" stroke="url(#orbitStroke)" strokeWidth="1.2" />
        <path className="svg-flow flow-b" d="M-40 730C270 580 470 900 760 720S1190 530 1510 700" fill="none" stroke="#9d8cff" strokeOpacity=".12" strokeWidth="1" />
        <g fill="#a9b8ff">
          <circle className="svg-star star-a" cx="180" cy="190" r="1.8" />
          <circle className="svg-star star-b" cx="440" cy="340" r="1.2" />
          <circle className="svg-star star-c" cx="1290" cy="450" r="1.6" />
          <circle className="svg-star star-d" cx="1000" cy="780" r="1.2" />
          <circle className="svg-star star-e" cx="720" cy="130" r="1.4" />
        </g>
      </svg>
    </div>
  )
}

function relativeTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const delta = Date.now() - date.getTime()
  if (delta < 60_000) return 'Just now'
  if (delta < 3_600_000) return `${Math.floor(delta / 60_000)}m ago`
  if (delta < 86_400_000) return `${Math.floor(delta / 3_600_000)}h ago`
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

function App() {
  const fileInputRef = useRef(null)
  const chatEndRef = useRef(null)
  const [documents, setDocuments] = useState([])
  const [pendingSelectionIds, setPendingSelectionIds] = useState([])
  const [health, setHealth] = useState(null)
  const [files, setFiles] = useState([])
  const [parseFormat, setParseFormat] = useState('markdown')
  const [includeBaseline, setIncludeBaseline] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadMessage, setUploadMessage] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [question, setQuestion] = useState('')
  const [pipeline, setPipeline] = useState('patram')
  const [chunkStrategy, setChunkStrategy] = useState('hierarchical')
  const [topK, setTopK] = useState(5)
  const [asking, setAsking] = useState(false)
  const [result, setResult] = useState(null)
  const [askError, setAskError] = useState('')
  const [activeCitation, setActiveCitation] = useState(null)
  const [previewContent, setPreviewContent] = useState('')
  const [previewLoading, setPreviewLoading] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [selectedDocumentIds, setSelectedDocumentIds] = useState(null)
  const [collections, setCollections] = useState([])
  const [collectionId, setCollectionId] = useState('')
  const [collectionName, setCollectionName] = useState('')
  const [collectionError, setCollectionError] = useState('')
  const [conversations, setConversations] = useState([])
  const [conversationId, setConversationId] = useState('')
  const [messages, setMessages] = useState([])
  const [summaryDocument, setSummaryDocument] = useState(null)
  const [summaryLoading, setSummaryLoading] = useState(false)
  const [summaryError, setSummaryError] = useState('')
  const [conversationSearch, setConversationSearch] = useState('')
  const [showSources, setShowSources] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [pendingPrompt, setPendingPrompt] = useState('')

  const readyDocuments = useMemo(() => documents.filter((item) => item.status === 'ready'), [documents])
  const totalPages = useMemo(() => readyDocuments.reduce((sum, item) => sum + (item.page_count || 0), 0), [readyDocuments])
  const patramOnline = Boolean(health?.patram?.available)
  const allSelected = selectedDocumentIds === null
  const effectiveDocumentIds = allSelected ? readyDocuments.map((item) => item.id) : selectedDocumentIds
  const isIndexing = documents.some((item) => item.status === 'queued' || item.status === 'processing')
  const activeCollection = collections.find((item) => item.id === collectionId)
  const hasQueryScope = collectionId ? Number(activeCollection?.document_count || 0) > 0 : effectiveDocumentIds.length > 0

  const refresh = useCallback(async () => {
    try {
      const [docs, status, savedCollections, savedConversations] = await Promise.all([
        api('/api/documents'), api('/api/health'), api('/api/collections'), api('/api/conversations'),
      ])
      setDocuments(docs)
      setHealth(status)
      setCollections(savedCollections)
      setConversations(savedConversations)
      setSelectedDocumentIds((current) => current === null ? null : current.filter((id) => docs.some((doc) => doc.id === id && doc.status === 'ready')))
    } catch (error) {
      setHealth({ status: 'offline', patram: { available: false, message: error.message } })
    }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  useEffect(() => {
    if (!isIndexing) return undefined
    const timer = window.setInterval(() => {
      api('/api/documents').then(setDocuments).catch(() => {})
    }, 2500)
    return () => window.clearInterval(timer)
  }, [isIndexing])

  useEffect(() => {
    if (!pendingSelectionIds.length || selectedDocumentIds === null) return
    const readyIds = pendingSelectionIds.filter((id) => readyDocuments.some((item) => item.id === id))
    if (readyIds.length) {
      setSelectedDocumentIds((current) => current === null ? null : [...new Set([...current, ...readyIds])])
      setPendingSelectionIds((current) => current.filter((id) => !readyIds.includes(id)))
    }
  }, [pendingSelectionIds, readyDocuments, selectedDocumentIds])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, asking, askError, activeCitation])

  const addFiles = (incoming) => {
    const accepted = Array.from(incoming || []).filter((file) => ACCEPTED.includes(`.${file.name.split('.').pop().toLowerCase()}`))
    const rejected = Array.from(incoming || []).filter((file) => !ACCEPTED.includes(`.${file.name.split('.').pop().toLowerCase()}`))
    setFiles((current) => {
      const seen = new Set(current.map((file) => `${file.name}:${file.size}`))
      return [...current, ...accepted.filter((file) => !seen.has(`${file.name}:${file.size}`))]
    })
    if (rejected.length) setUploadError(`Unsupported file(s): ${rejected.map((file) => file.name).join(', ')}`)
    else setUploadError('')
  }

  const upload = async () => {
    if (!files.length) return
    setUploading(true)
    setUploadMessage('')
    setUploadError('')
    const form = new FormData()
    files.forEach((file) => form.append('files', file))
    form.append('parse_format', parseFormat)
    form.append('include_native_baseline', String(includeBaseline))
    try {
      const response = await api('/api/documents', { method: 'POST', body: form })
      const successes = response.uploaded || []
      const failures = response.failed || []
      setUploadMessage(`${successes.length} document${successes.length === 1 ? '' : 's'} queued for indexing${failures.length ? ` · ${failures.length} rejected` : ''}.`)
      if (failures.length) setUploadError(failures.map((item) => `${item.filename}: ${item.error}`).join('\n'))
      setFiles([])
      if (fileInputRef.current) fileInputRef.current.value = ''
      if (selectedDocumentIds !== null && successes.length) {
        setPendingSelectionIds((current) => [...new Set([...current, ...successes.map((item) => item.id)])])
      }
      await refresh()
    } catch (error) {
      setUploadError(error.message)
    } finally {
      setUploading(false)
    }
  }

  // Start a local draft. The backend conversation is created on the first
  // submitted prompt, which gives the history a useful title instead of
  // accumulating empty "New conversation" entries.
  const createConversation = () => {
    setConversationId('')
    setMessages([])
    setResult(null)
    setQuestion('')
    setAskError('')
    setActiveCitation(null)
    setPreviewContent('')
    setPendingPrompt('')
    setSidebarOpen(false)
  }

  const ask = async (suggestedQuestion) => {
    const prompt = (suggestedQuestion ?? question).trim()
    if (!prompt || asking || !hasQueryScope) return
    setQuestion('')
    setPendingPrompt(prompt)
    setAsking(true)
    setAskError('')
    setResult(null)
    setActiveCitation(null)
    setPreviewContent('')
    try {
      let activeConversation = conversationId
      if (!activeConversation) {
        const created = await api('/api/conversations', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: prompt.slice(0, 72) }),
        })
        activeConversation = created.id
        setConversationId(created.id)
      }
      const payload = {
        question: prompt, pipeline, chunk_strategy: chunkStrategy, top_k: topK,
        document_ids: allSelected ? null : selectedDocumentIds,
        collection_id: collectionId || null,
        conversation_id: activeConversation,
      }
      const data = await api('/api/ask', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      })
      setResult(data)
      if (data.citations?.length) setActiveCitation(data.citations[0])
      const history = await api(`/api/conversations/${activeConversation}/messages`)
      setMessages(history)
      setQuestion('')
      refresh().catch(() => {})
    } catch (error) {
      setQuestion(prompt)
      setAskError(error.message)
    } finally {
      setPendingPrompt('')
      setAsking(false)
    }
  }

  const removeDocument = async (doc) => {
    if (!window.confirm(`Delete ${doc.filename} and its indexed content?`)) return
    try {
      await api(`/api/documents/${doc.id}`, { method: 'DELETE' })
      if (activeCitation?.document_id === doc.id) setActiveCitation(null)
      setSelectedDocumentIds((current) => current === null ? null : current.filter((id) => id !== doc.id))
      setPendingSelectionIds((current) => current.filter((id) => id !== doc.id))
      await refresh()
    } catch (error) {
      setUploadError(error.message)
    }
  }

  const selectCitation = async (citation) => {
    setActiveCitation(citation)
    setPreviewContent('')
    if (citation.page_content_url) {
      setPreviewLoading(true)
      try {
        const data = await api(citation.page_content_url)
        setPreviewContent(data.content || '')
      } catch (error) {
        setPreviewContent(`Preview unavailable: ${error.message}`)
      } finally {
        setPreviewLoading(false)
      }
    }
  }

  const viewSummary = async (doc) => {
    setSummaryDocument({ ...doc, summary: '' })
    setSummaryError('')
    setSummaryLoading(true)
    try {
      const data = await api(`/api/documents/${doc.id}/summary`)
      setSummaryDocument({ ...doc, summary: data.summary })
    } catch (error) {
      setSummaryError(error.message)
    } finally {
      setSummaryLoading(false)
    }
  }

  const toggleDocument = (id) => {
    const allIds = readyDocuments.map((item) => item.id)
    setSelectedDocumentIds((current) => {
      const active = current === null ? allIds : current
      return active.includes(id) ? active.filter((value) => value !== id) : [...active, id]
    })
    setCollectionId('')
    setResult(null)
  }

  const saveCollection = async () => {
    const name = collectionName.trim()
    const ids = effectiveDocumentIds
    if (!name || !ids.length) return
    setCollectionError('')
    try {
      const created = await api('/api/collections', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, description: 'Saved Arth document set' }),
      })
      await api(`/api/collections/${created.id}/documents`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document_ids: ids }),
      })
      setCollectionName('')
      setCollectionId(created.id)
      await refresh()
    } catch (error) {
      setCollectionError(error.message)
    }
  }

  const loadConversation = async (id) => {
    setConversationId(id)
    setSidebarOpen(false)
    setResult(null)
    setQuestion('')
    setAskError('')
    setActiveCitation(null)
    setPreviewContent('')
    try {
      const history = await api(`/api/conversations/${id}/messages`)
      setMessages(history)
    } catch {
      setMessages([])
    }
  }

  const citationImage = activeCitation?.page_image_url ? `${API_URL}${activeCitation.page_image_url}` : ''
  const acceptedLabel = 'PDF · DOCX · PPTX · XLSX · CSV · HTML · MD · TXT'
  const filteredConversations = conversations.filter((item) =>
    String(item.title || '').toLowerCase().includes(conversationSearch.toLowerCase()),
  )
  const activeConversation = conversations.find((item) => item.id === conversationId)
  const firstUserPrompt = messages.find((item) => item.role === 'user')?.content || ''
  const activeTitle = activeConversation?.title && activeConversation.title !== 'New conversation'
    ? activeConversation.title
    : firstUserPrompt.slice(0, 54) || 'New chat'
  const selectedCount = collectionId ? Number(activeCollection?.document_count || 0) : effectiveDocumentIds.length

  return (
    <div className="documind-app">
      <AmbientScene />
      {sidebarOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}

      <aside className={`chat-sidebar ${sidebarOpen ? 'sidebar-visible' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-symbol">
            <svg viewBox="0 0 36 36" aria-hidden="true">
              <defs><linearGradient id="brandGradient" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#a9bcff"/><stop offset="1" stopColor="#9b83ed"/></linearGradient></defs>
              <path d="M18 3.5 30.5 10.7v14.6L18 32.5 5.5 25.3V10.7L18 3.5Z" fill="none" stroke="url(#brandGradient)" strokeWidth="1.6" />
              <path d="M11 13.3h14M11 18h10M11 22.7h7" stroke="url(#brandGradient)" strokeWidth="2" strokeLinecap="round" />
              <circle cx="25" cy="23" r="2.2" fill="#a99aff" />
            </svg>
          </div>
          <div className="brand-copy"><strong>arth<span>.ai</span></strong><small>DOCUMENT INTELLIGENCE</small></div>
          <button className="sidebar-close icon-quiet" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar"><X size={17} /></button>
        </div>

        <button className="new-chat-button" onClick={createConversation}>
          <span className="new-chat-icon"><Plus size={17} /></span>
          <span>New chat</span>
        </button>

        <div className="sidebar-search">
          <Search size={15} />
          <input value={conversationSearch} onChange={(event) => setConversationSearch(event.target.value)} placeholder="Search chats" aria-label="Search conversations" />
        </div>

        <div className="sidebar-section-label"><span>YOUR CHATS</span><span>{filteredConversations.length}</span></div>
        <nav className="conversation-list" aria-label="Conversation history">
          {filteredConversations.length ? filteredConversations.map((item) => (
            <button key={item.id} className={`conversation-item ${conversationId === item.id ? 'active' : ''}`} onClick={() => loadConversation(item.id)} title={item.title}>
              <MessageSquareText size={15} />
              <span className="conversation-title">{item.id === conversationId && item.title === 'New conversation' && firstUserPrompt ? firstUserPrompt.slice(0, 54) : (item.title || 'Untitled conversation')}</span>
              <time>{relativeTime(item.updated_at)}</time>
            </button>
          )) : (
            <div className="sidebar-empty"><MessageSquareText size={18} /><span>{conversationSearch ? 'No matching chats' : 'Your conversations will appear here.'}</span></div>
          )}
        </nav>

        <div className="sidebar-bottom">
          <button className={`library-nav ${showSources ? 'selected' : ''}`} onClick={() => { setShowSources(true); setSidebarOpen(false) }}>
            <span className="library-nav-icon"><FolderOpen size={16} /></span>
            <span><strong>Knowledge library</strong><small>{readyDocuments.length} indexed documents</small></span>
            <ChevronRight size={15} />
          </button>
          <div className="sidebar-model">
            <div className="model-mark"><Sparkles size={15} /></div>
            <div><strong>Patram 1.5</strong><small>Context-aware RAG</small></div>
            <span className={`mini-status ${patramOnline ? 'online' : 'offline'}`} title={patramOnline ? 'Connected' : 'Offline'} />
          </div>
        </div>
      </aside>

      <section className="main-stage">
        <header className="chat-topbar">
          <div className="topbar-left">
            <button className="mobile-menu icon-quiet" onClick={() => setSidebarOpen(true)} aria-label="Open navigation"><Menu size={19} /></button>
            <div className="chat-title-wrap">
              <span className="chat-title">{activeTitle}</span>
              <span className="chat-subtitle">Private workspace <span>·</span> {selectedCount} source{selectedCount === 1 ? '' : 's'}</span>
            </div>
          </div>
          <div className="topbar-actions">
            <div className={`connection-indicator ${patramOnline ? 'online' : 'offline'}`}><span />{patramOnline ? 'Patram online' : 'Patram offline'}</div>
            <button className={`topbar-action ${showSources ? 'active' : ''}`} onClick={() => setShowSources((value) => !value)}><FolderOpen size={16} /><span>Sources</span><b>{readyDocuments.length}</b></button>
            <button className="topbar-icon" onClick={() => setShowSettings((value) => !value)} title="System status"><Activity size={17} /></button>
            <a className="topbar-icon" href={`${API_URL}/docs`} target="_blank" rel="noreferrer" title="API documentation"><ArrowUpRight size={17} /></a>
          </div>
        </header>

        {showSettings && (
          <section className="system-popover">
            <div className="system-popover-head"><div><span className="overline">SYSTEM STATUS</span><strong>Runtime overview</strong></div><button className="icon-quiet" onClick={() => setShowSettings(false)}><X size={16} /></button></div>
            <div className="system-grid">
              <div><small>API</small><strong>{health?.status === 'ok' ? 'Connected' : 'Unavailable'}</strong></div>
              <div><small>Patram model</small><strong>{health?.patram?.model || 'Not detected'}</strong></div>
              <div><small>Indexed chunks</small><strong>{(health?.indexed_chunks?.patram_hierarchical || 0).toLocaleString()} visual / {(health?.indexed_chunks?.native_hierarchical || 0).toLocaleString()} native</strong></div>
              <div><small>Storage</small><strong>SQLite + Qdrant</strong></div>
            </div>
            {!patramOnline && <p className="system-note">{health?.patram?.message || 'Check the backend connection and Patram configuration.'}</p>}
            <button className="refresh-status" onClick={refresh}><Activity size={13} /> Refresh status</button>
          </section>
        )}

        <main className="chat-scroll-area">
          <div className={`chat-content ${messages.length === 0 && !asking ? 'is-welcome' : ''}`}>
            {messages.length === 0 && !asking && !askError && (
              <section className="welcome-screen">
                <div className="welcome-emblem">
                  <svg viewBox="0 0 120 120" aria-hidden="true">
                    <defs>
                      <linearGradient id="welcomeGradient" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#8ba8ff"/><stop offset="1" stopColor="#b29aff"/></linearGradient>
                      <radialGradient id="welcomeHalo"><stop stopColor="#849dff" stopOpacity=".25"/><stop offset="1" stopColor="#849dff" stopOpacity="0"/></radialGradient>
                    </defs>
                    <circle cx="60" cy="60" r="57" fill="url(#welcomeHalo)" />
                    <circle cx="60" cy="60" r="35" fill="#171b2a" stroke="#879fff" strokeOpacity=".4" />
                    <path d="M42 44h36v32H42z" rx="6" fill="none" stroke="url(#welcomeGradient)" strokeWidth="2" />
                    <path d="M49 53h22M49 60h17M49 67h12" stroke="url(#welcomeGradient)" strokeWidth="2.5" strokeLinecap="round" />
                    <circle cx="78" cy="76" r="7" fill="#a48aff" stroke="#171b2a" strokeWidth="3" />
                    <path d="M60 8v10M60 102v10M8 60h10M102 60h10" stroke="#9bb0ff" strokeOpacity=".5" strokeLinecap="round" />
                  </svg>
                  <span className="welcome-orbit orbit-one" /><span className="welcome-orbit orbit-two" />
                </div>
                <div className="welcome-eyebrow"><Sparkles size={13} /> YOUR DOCUMENT INTELLIGENCE WORKSPACE</div>
                <h1>What would you like<br /><span>to understand today?</span></h1>
                <p>Ask across documents, connect the dots between pages, and get answers grounded in the original sources.</p>
                <div className="welcome-capabilities">
                  <span><ShieldCheck size={14} /> Grounded answers</span><span><Layers3 size={14} /> Cross-document context</span><span><BookOpen size={14} /> Page-level citations</span>
                </div>
                {readyDocuments.length === 0 ? (
                  <button className="welcome-upload" onClick={() => setShowSources(true)}><UploadCloud size={17} /> Add documents to get started <ArrowUpRight size={14} /></button>
                ) : (
                  <div className="prompt-suggestions">
                    <button onClick={() => ask('What are the main findings across these documents?')}><span className="suggestion-icon purple"><Sparkles size={15} /></span><span><strong>Summarize key findings</strong><small>Get the main takeaways across your sources</small></span><ArrowUpRight size={15} /></button>
                    <button onClick={() => ask('Compare the key risks and recommendations across the selected sources.')}><span className="suggestion-icon blue"><Workflow size={15} /></span><span><strong>Compare documents</strong><small>Find similarities, gaps and contradictions</small></span><ArrowUpRight size={15} /></button>
                    <button onClick={() => ask('Which tables or charts contain the most important figures?')}><span className="suggestion-icon green"><FileSpreadsheet size={15} /></span><span><strong>Explore data and tables</strong><small>Find important figures and supporting evidence</small></span><ArrowUpRight size={15} /></button>
                  </div>
                )}
              </section>
            )}

            {messages.map((message, index) => {
              const isAssistant = message.role === 'assistant'
              const citations = Array.isArray(message.metadata?.citations) ? message.metadata.citations : []
              return (
                <article className={`message-row ${isAssistant ? 'assistant' : 'user'}`} key={message.id || `${message.role}-${index}`}>
                  {isAssistant && <div className="assistant-avatar"><Bot size={17} /></div>}
                  <div className="message-body">
                    <div className="message-author">{isAssistant ? 'Arth' : 'You'} <span>{isAssistant ? '· Patram 1.5' : ''}</span></div>
                    <div className={`message-bubble ${isAssistant ? 'assistant-bubble' : 'user-bubble'}`}>{message.content}</div>
                    {isAssistant && citations.length > 0 && (
                      <div className="message-citations">
                        <div className="citations-label"><ShieldCheck size={13} /> SOURCES <span>{citations.length}</span></div>
                        <div className="citation-chips">
                          {citations.map((citation, citeIndex) => (
                            <button key={`${citation.document_id}-${citation.page_number}-${citeIndex}`} className={`citation-chip ${activeCitation?.document_id === citation.document_id && activeCitation?.page_number === citation.page_number ? 'active' : ''}`} onClick={() => selectCitation(citation)}>
                              <FileText size={13} /><span>{citation.filename}</span><b>{citation.page_label || `p. ${citation.page_number}`}</b>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                    {isAssistant && index === messages.length - 1 && result && (
                      <div className="message-footmeta"><span><Gauge size={12} /> {(result.latency_ms / 1000).toFixed(1)}s</span><span><Search size={12} /> {result.retrieved_count} evidence chunks</span><span className={result.not_found ? 'unverified' : 'verified'}>{result.not_found ? <AlertCircle size={12} /> : <Check size={12} />}{result.not_found ? 'No source found' : 'Evidence grounded'}</span></div>
                    )}
                  </div>
                  {!isAssistant && <div className="user-avatar"><UserRound size={16} /></div>}
                </article>
              )
            })}

            {asking && (
              <>
                {pendingPrompt && <article className="message-row user"><div className="message-body"><div className="message-author">You</div><div className="message-bubble user-bubble">{pendingPrompt}</div></div><div className="user-avatar"><UserRound size={16} /></div></article>}
                <article className="message-row assistant typing-row"><div className="assistant-avatar"><Bot size={17} /></div><div className="message-body"><div className="message-author">Arth <span>· Patram 1.5</span></div><div className="typing-card"><div className="typing-indicator"><i /><i /><i /></div><strong>Reading your evidence</strong><span>Retrieving relevant sections, expanding context and checking citations.</span></div></div></article>
              </>
            )}
            {askError && <div className="chat-error"><AlertCircle size={17} /><div><strong>Could not answer this question</strong><p>{askError}</p></div><button onClick={() => setAskError('')} aria-label="Dismiss error"><X size={15} /></button></div>}

            {activeCitation && (
              <section className="inline-source-preview">
                <div className="inline-preview-head"><div><span className="overline">SOURCE PREVIEW</span><strong>{activeCitation.filename}</strong><small>{activeCitation.page_label || `Page ${activeCitation.page_number}`}{activeCitation.section ? ` · ${activeCitation.section}` : ''}</small></div><button className="icon-quiet" onClick={() => setActiveCitation(null)} aria-label="Close source preview"><X size={16} /></button></div>
                {citationImage ? <img src={citationImage} alt={`${activeCitation.page_label} of ${activeCitation.filename}`} /> : <div className="inline-preview-text">{previewLoading ? <LoaderCircle className="spin" size={18} /> : previewContent || activeCitation.excerpt}</div>}
                <a href={`${API_URL}/api/documents/${activeCitation.document_id}/file`} target="_blank" rel="noreferrer">Open original document <ArrowUpRight size={13} /></a>
              </section>
            )}
            <div ref={chatEndRef} />
          </div>
        </main>

        <footer className="composer-dock">
          <div className="composer-wrap">
            <div className="composer-context"><span className="scope-pill"><FolderOpen size={13} /> {collectionId ? activeCollection?.name || 'Selected collection' : `${selectedCount} source${selectedCount === 1 ? '' : 's'} selected`}</span><span className="context-hint">Answers are grounded in your indexed files</span></div>
            <div className="composer-box">
              <textarea id="question-input" value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); ask() } }} placeholder="Message Arth…" rows={2} aria-label="Ask a question about your documents" />
              <div className="composer-bottom">
                <div className="composer-tools">
                  <button className="composer-tool" onClick={() => setShowSources(true)} title="Add or manage sources"><Plus size={15} /><span>Sources</span></button>
                  <div className="pipeline-toggle" role="group" aria-label="Retrieval pipeline">
                    <button className={pipeline === 'patram' ? 'chosen' : ''} onClick={() => { setPipeline('patram'); setResult(null) }}><Sparkles size={13} /> Patram</button>
                    <button className={pipeline === 'native' ? 'chosen' : ''} onClick={() => { setPipeline('native'); setResult(null) }}><FileText size={13} /> Native</button>
                  </div>
                  <details className="advanced-settings"><summary><SlidersHorizontal size={14} /><span>Settings</span></summary><div className="advanced-popover"><label>Chunking<select value={chunkStrategy} onChange={(event) => { setChunkStrategy(event.target.value); setResult(null) }}><option value="hierarchical">Parent-child</option><option value="fixed">Fixed-size</option></select></label><label>Top pages<select value={topK} onChange={(event) => setTopK(Number(event.target.value))}><option value={3}>3</option><option value={5}>5</option><option value={8}>8</option><option value={10}>10</option></select></label></div></details>
                </div>
                <button className="send-button" disabled={asking || !question.trim() || !hasQueryScope || !patramOnline} title={!patramOnline ? 'Patram is offline' : !hasQueryScope ? 'Select at least one indexed document' : 'Send message'} onClick={() => ask()}>
                  {asking ? <LoaderCircle className="spin" size={17} /> : <Send size={17} />}
                </button>
              </div>
            </div>
            <div className="composer-disclaimer">Arth can make mistakes. Verify important information against the cited source pages.</div>
            {!patramOnline && <div className="composer-status-warning"><AlertCircle size={13} /> Patram is offline. Check the backend health status before asking.</div>}
          </div>
        </footer>
      </section>

      {showSources && (
        <>
          <button className="drawer-scrim" aria-label="Close sources panel" onClick={() => setShowSources(false)} />
          <aside className="sources-drawer">
            <div className="drawer-head"><div><span className="overline">YOUR KNOWLEDGE BASE</span><h2>Manage sources</h2><p>Upload files and choose what Arth can reference.</p></div><button className="icon-quiet" onClick={() => setShowSources(false)} aria-label="Close sources"><X size={18} /></button></div>
            <div className="drawer-stats"><div><strong>{readyDocuments.length}</strong><span>Indexed files</span></div><div><strong>{totalPages.toLocaleString()}</strong><span>Pages & units</span></div><div><strong>{documents.filter((item) => item.status === 'processing' || item.status === 'queued').length}</strong><span>Processing</span></div></div>
            <div className={`drawer-dropzone ${dragging ? 'dragging' : ''}`} onDragOver={(event) => { event.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={(event) => { event.preventDefault(); setDragging(false); addFiles(event.dataTransfer.files) }} onClick={() => fileInputRef.current?.click()} role="button" tabIndex={0} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') fileInputRef.current?.click() }}>
              <div className="drawer-upload-icon"><UploadCloud size={21} /></div><strong>Drop files here or browse</strong><span>{acceptedLabel}</span>
              <input ref={fileInputRef} type="file" accept={ACCEPTED.join(',')} multiple hidden onChange={(event) => addFiles(event.target.files)} />
            </div>
            <div className="drawer-options"><label>Patram extraction format<select value={parseFormat} onChange={(event) => setParseFormat(event.target.value)}><option value="markdown">Markdown · structured text</option><option value="html">HTML · semantic markup</option><option value="json">JSON · structured output</option></select></label><label className="checkbox-row"><input type="checkbox" checked={includeBaseline} onChange={(event) => setIncludeBaseline(event.target.checked)} /><span>Also index native-text baseline</span></label></div>
            {files.length > 0 && <div className="drawer-queue"><div className="queue-heading"><strong>{files.length} files ready to index</strong><button className="text-button" onClick={() => { setFiles([]); if (fileInputRef.current) fileInputRef.current.value = '' }}>Clear</button></div>{files.map((file) => <div className="queued-file" key={`${file.name}:${file.size}`}><FileText size={14} /><span>{file.name}</span><small>{formatBytes(file.size)}</small><button title="Remove file" onClick={() => setFiles((current) => current.filter((item) => item !== file))}><X size={13} /></button></div>)}<button className="drawer-index-button" onClick={upload} disabled={uploading}>{uploading ? <><LoaderCircle className="spin" size={15} /> Indexing…</> : <>Index {files.length} document{files.length === 1 ? '' : 's'} <ArrowUpRight size={14} /></>}</button></div>}
            {uploadMessage && <div className="drawer-message success"><Check size={14} />{uploadMessage}</div>}{uploadError && <div className="drawer-message error"><AlertCircle size={14} /><span>{uploadError}</span></div>}
            <div className="drawer-library-head"><div><span className="overline">LIBRARY</span><strong>Indexed documents</strong></div><span>{documents.length}</span></div>
            <div className="drawer-library-actions"><label><input type="checkbox" checked={allSelected || (readyDocuments.length > 0 && effectiveDocumentIds.length === readyDocuments.length)} onChange={(event) => { setSelectedDocumentIds(event.target.checked ? null : []); setCollectionId('') }} /> Select all</label><span>{selectedCount} selected</span></div>
            {documents.length === 0 ? <div className="drawer-empty"><BookOpen size={22} /><strong>No documents yet</strong><span>Files you upload will appear here.</span></div> : <div className="drawer-document-list">{documents.map((doc) => {
              const Icon = fileIcon(doc.source_type)
              const selected = doc.status === 'ready' && (allSelected || effectiveDocumentIds.includes(doc.id))
              return <div className={`drawer-document ${doc.status !== 'ready' ? 'is-failed' : ''}`} key={doc.id}>
                <input type="checkbox" disabled={doc.status !== 'ready'} checked={selected} onChange={() => toggleDocument(doc.id)} aria-label={`Use ${doc.filename} in search`} />
                <div className={`drawer-file-icon format-${doc.source_type}`}><Icon size={16} /></div>
                <div className="drawer-document-info"><strong title={doc.filename}>{doc.filename}</strong><span>{doc.page_count || '—'} units · {doc.source_type?.toUpperCase()} · {doc.status}</span></div>
                <button className="drawer-icon-action" title="Generate document summary" disabled={doc.status !== 'ready'} onClick={() => viewSummary(doc)}><Sparkles size={14} /></button>
                <button className="drawer-icon-action danger" title={`Delete ${doc.filename}`} onClick={() => removeDocument(doc)}><Trash2 size={14} /></button>
              </div>
            })}</div>}
            <div className="drawer-collections"><div className="drawer-library-head"><div><span className="overline">SAVED SETS</span><strong>Collections</strong></div><Layers3 size={16} /></div><select value={collectionId} onChange={(event) => { setCollectionId(event.target.value); setResult(null) }}><option value="">All selected documents</option>{collections.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.document_count}</option>)}</select><div className="collection-create"><input value={collectionName} onChange={(event) => setCollectionName(event.target.value)} placeholder="Name this selection" /><button disabled={!collectionName.trim() || !effectiveDocumentIds.length} onClick={saveCollection}><Check size={15} /></button></div>{collectionError && <p className="inline-error">{collectionError}</p>}</div>
          </aside>
        </>
      )}

      {summaryDocument && <div className="modal-backdrop" role="presentation" onClick={() => setSummaryDocument(null)}><section className="summary-modal" role="dialog" aria-modal="true" aria-label="Document summary" onClick={(event) => event.stopPropagation()}><div className="summary-modal-head"><div><span className="overline">DOCUMENT BRIEF</span><h2>{summaryDocument.filename}</h2></div><button className="icon-quiet" onClick={() => setSummaryDocument(null)}><X size={17} /></button></div>{summaryLoading ? <div className="summary-loading"><LoaderCircle className="spin" size={20} /> Patram is preparing a grounded document brief…</div> : summaryError ? <div className="drawer-message error"><AlertCircle size={14} />{summaryError}</div> : <div className="summary-content">{summaryDocument.summary}</div>}<div className="summary-modal-foot"><span><ShieldCheck size={12} /> Summary grounded in indexed source content</span><button className="text-button" onClick={() => setSummaryDocument(null)}>Close</button></div></section></div>}
    </div>
  )
}

export default App
