import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api from '../api/client'

export default function ChatPage() {
  const { firmId, clientId } = useParams()
  const [docs, setDocs] = useState([])
  const [selectedDocId, setSelectedDocId] = useState('')
  const [sessionId, setSessionId] = useState(null)
  const [messages, setMessages] = useState([])
  const [query, setQuery] = useState('')
  const [sending, setSending] = useState(false)
  const [activeCitation, setActiveCitation] = useState(null)
  const [error, setError] = useState('')

  // Reset chat state completely whenever firmId or clientId changes
  useEffect(() => {
    setSessionId(null)
    setMessages([])
    setActiveCitation(null)
    setSelectedDocId('')
    setError('')

    const loadReadyDocs = async () => {
      try {
        const { data } = await api.get(`/api/firms/${firmId}/clients/${clientId}/documents`)
        setDocs(data.filter((d) => d.status === 'Ready'))
      } catch (err) {
        setError(err.response?.data?.detail || 'Failed to load workspace documents')
      }
    }
    loadReadyDocs()
  }, [firmId, clientId])

  const handleAsk = async (e) => {
    e.preventDefault()
    if (!query.trim()) return
    const qText = query.trim()
    setQuery('')
    setError('')
    setSending(true)

    setMessages((prev) => [...prev, { role: 'user', content: qText, citations: [] }])

    try {
      const { data } = await api.post(`/api/firms/${firmId}/clients/${clientId}/chat/ask`, {
        query: qText,
        document_id: selectedDocId || null,
        session_id: sessionId,
      })
      setSessionId(data.session_id)
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: data.answer,
          citations: data.citations || [],
          cache_hit: data.cache_hit,
          index_version: data.index_version,
        },
      ])
      if (data.citations?.length > 0) {
        setActiveCitation(data.citations[0])
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to get answer')
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-3 h-[calc(100vh-8rem)]">
      {/* Chat Column */}
      <div className="lg:col-span-2 flex flex-col bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="p-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold text-slate-900">AI Document Search & Chat</h1>
            <p className="text-xs text-slate-500">
              Searches only Ready documents in this authorized client workspace.
            </p>
          </div>
          <select
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            className="text-xs border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white"
          >
            <option value="">All Ready Documents ({docs.length})</option>
            {docs.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename}
              </option>
            ))}
          </select>
        </div>

        {error && (
          <div className="m-3 p-2.5 bg-red-50 border border-red-200 text-red-700 rounded-lg text-xs">
            {error}
          </div>
        )}

        <div className="flex-1 p-4 space-y-4 overflow-y-auto">
          {messages.length === 0 && (
            <div className="text-sm text-slate-500 text-center mt-10">
              Ask a question about invoices, GSTINs, suppliers/manufacturers, or buried agreement
              clauses.
            </div>
          )}

          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`p-3.5 rounded-xl text-sm ${
                m.role === 'user'
                  ? 'bg-indigo-50 text-indigo-950 ml-10'
                  : 'bg-slate-50 border border-slate-200 text-slate-900 mr-6'
              }`}
            >
              <div className="flex items-center justify-between text-xs text-slate-400 mb-1">
                <span className="font-semibold uppercase">
                  {m.role === 'user' ? 'You' : 'Practice Desk AI'}
                </span>
                {m.role === 'assistant' && (
                  <span>
                    {m.cache_hit ? 'Cache Hit' : 'Fresh Retrieval'} • Index v{m.index_version}
                  </span>
                )}
              </div>
              <div className="whitespace-pre-wrap">{m.content}</div>

              {m.citations?.length > 0 && (
                <div className="mt-3 pt-2 border-t border-slate-200 flex flex-wrap gap-2">
                  {m.citations.map((cit, cIdx) => (
                    <button
                      key={cIdx}
                      onClick={() => setActiveCitation(cit)}
                      className="px-2.5 py-1 text-xs font-medium bg-white border border-indigo-200 text-indigo-700 rounded-md hover:bg-indigo-50"
                    >
                      [{cIdx + 1}] {cit.document_name} (p.{cit.page_number})
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>

        <form onSubmit={handleAsk} className="p-3 border-t border-slate-200 flex gap-2">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask an evidence-backed question..."
            className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={sending || !query.trim()}
            className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
          >
            {sending ? 'Searching...' : 'Ask'}
          </button>
        </form>
      </div>

      {/* Citation & Evidence Viewer Panel */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-col overflow-y-auto">
        <h2 className="text-sm font-bold text-slate-900 border-b border-slate-200 pb-2">
          Citation & Evidence Viewer
        </h2>

        {!activeCitation ? (
          <p className="text-xs text-slate-500 mt-4">
            Click any citation pill in an answer to inspect the supporting passage, section heading,
            and source page.
          </p>
        ) : (
          <div className="mt-3 space-y-3 text-xs">
            <div>
              <span className="text-slate-400 uppercase font-semibold block">Document</span>
              <span className="font-semibold text-slate-900">{activeCitation.document_name}</span>
            </div>
            <div className="flex gap-4">
              <div>
                <span className="text-slate-400 uppercase font-semibold block">Page</span>
                <span className="font-medium text-slate-800">
                  Page {activeCitation.page_number}
                </span>
              </div>
              <div>
                <span className="text-slate-400 uppercase font-semibold block">Section</span>
                <span className="font-medium text-slate-800">
                  {activeCitation.section_heading || 'N/A'}
                </span>
              </div>
            </div>

            <div>
              <span className="text-slate-400 uppercase font-semibold block mb-1">
                Supporting Passage
              </span>
              <div className="p-2.5 bg-amber-50 border border-amber-200 rounded-lg text-slate-800 whitespace-pre-wrap">
                {activeCitation.supporting_passage}
              </div>
            </div>

            {activeCitation.surrounding_context && (
              <div>
                <span className="text-slate-400 uppercase font-semibold block mb-1">
                  Surrounding Context
                </span>
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-600 whitespace-pre-wrap max-h-48 overflow-y-auto">
                  {activeCitation.surrounding_context}
                </div>
              </div>
            )}

            <div className="pt-2">
              <Link
                to={`/firms/${firmId}/clients/${clientId}/documents/${activeCitation.document_id}/extraction?page=${activeCitation.page_number}`}
                className="inline-block px-3 py-1.5 bg-indigo-600 text-white rounded-lg font-medium hover:bg-indigo-700"
              >
                Open Page {activeCitation.page_number} in Viewer →
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
