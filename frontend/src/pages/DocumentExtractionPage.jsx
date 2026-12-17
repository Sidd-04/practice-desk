import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import api from '../api/client'

export default function DocumentExtractionPage() {
  const { firmId, clientId, docId } = useParams()
  const [searchParams] = useSearchParams()
  const initialPage = Number(searchParams.get('page')) || 1
  const [data, setData] = useState(null)
  const [selectedPage, setSelectedPage] = useState(initialPage)
  const [error, setError] = useState('')

  useEffect(() => {
    const load = async () => {
      try {
        const res = await api.get(
          `/api/firms/${firmId}/clients/${clientId}/documents/${docId}/extraction`
        )
        setData(res.data)
        if (initialPage) setSelectedPage(initialPage)
      } catch (err) {
        setError(err.response?.data?.detail || 'Failed to load extraction')
      }
    }
    load()
  }, [firmId, clientId, docId])

  const handleExportJson = async () => {
    const res = await api.get(
      `/api/firms/${firmId}/clients/${clientId}/documents/${docId}/export`,
      { responseType: 'blob' }
    )
    const url = window.URL.createObjectURL(new Blob([res.data]))
    const a = document.createElement('a')
    a.href = url
    a.download = `${data?.document?.filename || 'document'}_extraction.json`
    a.click()
  }

  if (error) {
    return (
      <div className="p-4 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">
        {error}
      </div>
    )
  }
  if (!data) return <p className="text-sm text-slate-500">Loading extraction...</p>

  const activePage =
    data.pages.find((p) => p.page_number === selectedPage) || data.pages[0]

  return (
    <div className="space-y-5 max-w-6xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Extraction: {data.document.filename}
          </h1>
          <p className="text-sm text-slate-500">
            {data.pages.length} page(s) • Status: {data.document.status}
          </p>
        </div>
        <div className="flex gap-2">
          {data.invoice && (
            <Link
              to={`/firms/${firmId}/clients/${clientId}/documents/${docId}/invoice`}
              className="px-3 py-1.5 text-sm font-medium bg-emerald-600 text-white rounded-lg"
            >
              View Structured Invoice
            </Link>
          )}
          <button
            onClick={handleExportJson}
            className="px-3 py-1.5 text-sm font-medium bg-slate-800 text-white rounded-lg"
          >
            Export JSON
          </button>
        </div>
      </div>

      {data.warnings?.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-2">
          <h2 className="text-sm font-semibold text-amber-900">
            Extraction & Review Warnings ({data.warnings.length})
          </h2>
          <ul className="space-y-1 text-xs text-amber-800">
            {data.warnings.map((w, idx) => (
              <li key={idx}>
                <strong>[Page {w.page_number}]</strong> {w.message}{' '}
                {w.text_anchor ? `(Anchor: "${w.text_anchor}")` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex gap-2 flex-wrap">
        {data.pages.map((p) => (
          <button
            key={p.page_number}
            onClick={() => setSelectedPage(p.page_number)}
            className={`px-3 py-1 text-xs font-medium rounded-lg border ${
              activePage?.page_number === p.page_number
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'bg-white text-slate-700 border-slate-300'
            }`}
          >
            Page {p.page_number} {p.ocr_used ? '(OCR)' : ''}
          </button>
        ))}
      </div>

      {activePage && (
        <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between text-xs text-slate-500 border-b border-slate-100 pb-2">
            <span>
              Page {activePage.page_number} • {activePage.width} × {activePage.height} •{' '}
              {activePage.ocr_used ? 'Scanned / OCR' : 'Selectable Text'}
            </span>
            <span>Tables detected: {activePage.layout?.tables?.length || 0}</span>
          </div>

          <pre className="whitespace-pre-wrap text-xs font-mono text-slate-800 bg-slate-50 p-4 rounded-lg border border-slate-200 max-h-[540px] overflow-y-auto">
            {activePage.transcription || '(No text extracted on this page)'}
          </pre>
        </div>
      )}
    </div>
  )
}
