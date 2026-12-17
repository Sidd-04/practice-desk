import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api from '../api/client'

export default function DocumentUploadPage() {
  const { firmId, clientId } = useParams()
  const [files, setFiles] = useState([])
  const [uploading, setUploading] = useState(false)
  const [uploadedDocs, setUploadedDocs] = useState([])
  const [error, setError] = useState('')

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!files.length) return
    setUploading(true)
    setError('')
    setUploadedDocs([])
    try {
      const formData = new FormData()
      for (const f of files) {
        formData.append('files', f)
      }
      const { data } = await api.post(
        `/api/firms/${firmId}/clients/${clientId}/documents/batch`,
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      )
      setUploadedDocs(data.documents || [])
      setFiles([])
    } catch (err) {
      setError(err.response?.data?.detail || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Upload Documents</h1>
        <p className="text-sm text-slate-500 mt-1">
          Supports batch PDF (up to 50 per client workspace), PNG, and JPEG. Duplicate files
          (SHA-256) are deduplicated automatically.
        </p>
      </div>

      {error && (
        <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
          {error}
        </div>
      )}

      <form
        onSubmit={handleUpload}
        className="bg-white border border-slate-200 rounded-xl p-6 space-y-4"
      >
        <input
          type="file"
          multiple
          accept=".pdf,.png,.jpg,.jpeg"
          onChange={(e) => setFiles(Array.from(e.target.files || []))}
          className="block w-full text-sm text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-medium file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100"
        />

        {files.length > 0 && (
          <div className="text-xs text-slate-600">
            Selected {files.length} file(s): {files.map((f) => f.name).join(', ')}
          </div>
        )}

        <button
          type="submit"
          disabled={uploading || files.length === 0}
          className="bg-indigo-600 hover:bg-indigo-700 text-white px-5 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
        >
          {uploading ? 'Uploading...' : 'Queue Batch Upload'}
        </button>
      </form>

      {uploadedDocs.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-800">Upload Acknowledgment</h2>
            <Link
              to={`/firms/${firmId}/clients/${clientId}/jobs`}
              className="text-xs font-medium text-indigo-600 hover:underline"
            >
              View Processing Status →
            </Link>
          </div>
          <ul className="divide-y divide-slate-100 text-sm">
            {uploadedDocs.map((d) => (
              <li key={d.id} className="py-2 flex items-center justify-between">
                <div>
                  <span className="font-medium text-slate-900">{d.filename}</span>
                  <span className="ml-2 text-xs text-slate-400">ID: {d.id}</span>
                </div>
                <div className="flex items-center gap-2">
                  {d.deduplicated && (
                    <span className="px-2 py-0.5 text-xs rounded-full bg-blue-50 text-blue-700">
                      Deduplicated (SHA-256)
                    </span>
                  )}
                  <span className="px-2 py-0.5 text-xs rounded-full bg-slate-100 text-slate-700">
                    {d.status}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
