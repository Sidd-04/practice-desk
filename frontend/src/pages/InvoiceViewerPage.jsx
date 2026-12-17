import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api from '../api/client'

export default function InvoiceViewerPage() {
  const { firmId, clientId, docId } = useParams()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const load = async () => {
      try {
        const res = await api.get(
          `/api/firms/${firmId}/clients/${clientId}/documents/${docId}/extraction`
        )
        setData(res.data)
      } catch (err) {
        setError(err.response?.data?.detail || 'Failed to load invoice data')
      }
    }
    load()
  }, [firmId, clientId, docId])

  if (error) {
    return (
      <div className="p-4 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">
        {error}
      </div>
    )
  }
  if (!data) return <p className="text-sm text-slate-500">Loading invoice data...</p>

  const inv = data.invoice
  if (!inv) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-3">
        <h1 className="text-xl font-bold text-slate-900">{data.document.filename}</h1>
        <p className="text-sm text-slate-600">
          No structured invoice fields were detected in this document. Inspect the page-by-page
          transcription instead.
        </p>
        <Link
          to={`/firms/${firmId}/clients/${clientId}/documents/${docId}/extraction`}
          className="inline-block text-sm font-medium text-indigo-600 hover:underline"
        >
          Open Page Transcription →
        </Link>
      </div>
    )
  }

  const structured = inv.structured_data || {}
  const lineItems = structured.line_items || []

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Structured Invoice: {data.document.filename}
          </h1>
          <p className="text-sm text-slate-500">
            Missing numeric values are preserved as null (distinct from 0).
          </p>
        </div>
        <Link
          to={`/firms/${firmId}/clients/${clientId}/documents/${docId}/extraction`}
          className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white"
        >
          View Page Transcription
        </Link>
      </div>

      {inv.total_mismatch && (
        <div className="p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-800">
          <strong>Total Discrepancy Detected:</strong> Displayed total ({inv.displayed_total}) does
          not match computed line-item sum ({inv.computed_line_sum}).
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3 bg-white border border-slate-200 rounded-xl p-5 text-sm">
        <div>
          <span className="text-xs text-slate-400 uppercase block">Vendor</span>
          <span className="font-semibold text-slate-900">{inv.vendor_name ?? 'null'}</span>
        </div>
        <div>
          <span className="text-xs text-slate-400 uppercase block">Invoice Number</span>
          <span className="font-semibold text-slate-900">{inv.invoice_number ?? 'null'}</span>
        </div>
        <div>
          <span className="text-xs text-slate-400 uppercase block">Invoice Date</span>
          <span className="font-semibold text-slate-900">{inv.invoice_date ?? 'null'}</span>
        </div>
        <div>
          <span className="text-xs text-slate-400 uppercase block">Currency</span>
          <span className="font-semibold text-slate-900">{inv.currency ?? 'null'}</span>
        </div>
        <div>
          <span className="text-xs text-slate-400 uppercase block">Displayed Total</span>
          <span className="font-semibold text-slate-900">{inv.displayed_total ?? 'null'}</span>
        </div>
        <div>
          <span className="text-xs text-slate-400 uppercase block">Computed Line Sum</span>
          <span className="font-semibold text-slate-900">{inv.computed_line_sum ?? 'null'}</span>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Description</th>
              <th className="px-4 py-3">Qty</th>
              <th className="px-4 py-3">Unit Price</th>
              <th className="px-4 py-3">Amount</th>
              <th className="px-4 py-3">Source</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {lineItems.map((item, idx) => (
              <tr key={idx}>
                <td className="px-4 py-3 font-medium text-slate-900">{item.description}</td>
                <td className="px-4 py-3 text-slate-600">
                  {item.quantity === null || item.quantity === undefined ? 'null' : item.quantity}
                </td>
                <td className="px-4 py-3 text-slate-600">
                  {item.unit_price === null || item.unit_price === undefined
                    ? 'null'
                    : item.unit_price}
                </td>
                <td className="px-4 py-3 text-slate-900 font-medium">
                  {item.amount === null || item.amount === undefined ? 'null' : item.amount}
                </td>
                <td className="px-4 py-3 text-xs text-indigo-600">
                  <Link
                    to={`/firms/${firmId}/clients/${clientId}/documents/${docId}/extraction?page=${item.page_number}`}
                    className="hover:underline"
                  >
                    Page {item.page_number}
                  </Link>
                </td>
              </tr>
            ))}
            {lineItems.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  No structured line items extracted.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
