import { useEffect, useState, useCallback } from 'react'
import {
  Sparkles,
  CalendarClock,
  Send,
  Trash2,
  RefreshCw,
  CheckCircle2,
  Clock,
  AlertCircle,
  Hash,
  Activity,
  Video,
  ExternalLink,
  Loader2,
  Pencil,
  Check,
  X,
  RotateCcw,
} from 'lucide-react'

const API = {
  content: '/api/content',
  scheduler: '/api/scheduler',
  publisher: '/api/publisher',
}

const STATUS_TABS = [
  { key: 'ALL', label: 'ALL' },
  { key: 'PENDING_APPROVAL', label: 'REVIEW' },
  { key: 'SCHEDULED', label: 'SCHEDULED' },
  { key: 'PUBLISHED', label: 'PUBLISHED' },
  { key: 'FAILED', label: 'FAILED' },
]

function toLocalInputValue(date) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`
}

function formatDate(isoString) {
  if (!isoString) return '—'
  const normalized = /Z|[+-]\d{2}:\d{2}$/.test(isoString) ? isoString : `${isoString}Z`
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

export default function App() {
  const [posts, setPosts] = useState([])
  const [filter, setFilter] = useState('ALL')
  const [health, setHealth] = useState({
    content: null,
    scheduler: null,
    publisher: null,
  })

  // Composer form state
  const [topic, setTopic] = useState('')
  const [platform, setPlatform] = useState('x')
  const [tone, setTone] = useState('witty')
  const [audience, setAudience] = useState('developers')
  const [includeHashtags, setIncludeHashtags] = useState(true)
  const [includeVideo, setIncludeVideo] = useState(false)
  const [videoDuration, setVideoDuration] = useState('5s')
  const [scheduledAt, setScheduledAt] = useState(() =>
    toLocalInputValue(new Date(Date.now() + 2 * 60 * 1000))
  )

  // Human-in-the-loop inline edit & action state
  const [editingPostId, setEditingPostId] = useState(null)
  const [editForm, setEditForm] = useState({
    hook: '',
    body: '',
    call_to_action: '',
    hashtags: '',
    scheduled_at: '',
  })
  const [actionLoadingId, setActionLoadingId] = useState(null)

  const [submitting, setSubmitting] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const showToast = (msg) => {
    setToast(msg)
    setTimeout(() => setToast(''), 3500)
  }

  const fetchPosts = useCallback(async (silent = false) => {
    if (!silent) setRefreshing(true)
    try {
      const res = await fetch(`${API.scheduler}/api/v1/posts`)
      if (!res.ok) throw new Error('Failed to load posts')
      const data = await res.json()
      setPosts(data.sort((a, b) => b.id - a.id))
    } catch (err) {
      setError(err.message)
    } finally {
      if (!silent) setRefreshing(false)
    }
  }, [])

  const checkHealth = useCallback(async () => {
    const check = async (url) => {
      try {
        const r = await fetch(`${url}/health`)
        return r.ok ? await r.json() : null
      } catch {
        return null
      }
    }
    const [content, scheduler, publisher] = await Promise.all([
      check(API.content),
      check(API.scheduler),
      check(API.publisher),
    ])
    setHealth({ content, scheduler, publisher })
  }, [])

  const hasPendingMedia = posts.some((p) => p.media_status === 'PENDING')

  useEffect(() => {
    fetchPosts()
    checkHealth()
  }, [fetchPosts, checkHealth])

  useEffect(() => {
    const intervalMs = hasPendingMedia ? 3000 : 10000
    const interval = setInterval(() => fetchPosts(true), intervalMs)
    return () => clearInterval(interval)
  }, [fetchPosts, hasPendingMedia])

  const handleSchedule = async (e) => {
    e.preventDefault()
    if (!topic.trim()) return
    setSubmitting(true)
    setError('')

    try {
      const isoTime = new Date(scheduledAt).toISOString()
      const res = await fetch(`${API.scheduler}/api/v1/schedule/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          topic: topic.trim(),
          platform,
          tone,
          target_audience: audience.trim() || 'general audience',
          include_hashtags: includeHashtags,
          include_video: includeVideo,
          video_duration: videoDuration,
          scheduled_at: isoTime,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Failed to generate post')

      setTopic('')
      showToast(
        includeVideo
          ? `Draft #${data.id} ready for review — rendering video in background...`
          : `Draft #${data.id} generated — review & approve to schedule!`
      )
      fetchPosts(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const handleQuickTest = () => {
    setScheduledAt(toLocalInputValue(new Date(Date.now() + 30 * 1000)))
  }

  const handleDelete = async (id) => {
    setError('')
    try {
      const res = await fetch(`${API.scheduler}/api/v1/posts/${id}`, {
        method: 'DELETE',
      })
      if (!res.ok) throw new Error('Delete failed')
      setPosts((prev) => prev.filter((p) => p.id !== id))
      if (editingPostId === id) setEditingPostId(null)
      showToast(`Post #${id} deleted`)
    } catch (err) {
      setError(err.message)
    }
  }

  const startEditing = (post) => {
    const normalizedDate = post.scheduled_at
      ? /Z|[+-]\d{2}:\d{2}$/.test(post.scheduled_at)
        ? new Date(post.scheduled_at)
        : new Date(`${post.scheduled_at}Z`)
      : new Date()

    setEditingPostId(post.id)
    setEditForm({
      hook: post.hook || '',
      body: post.body || '',
      call_to_action: post.call_to_action || '',
      hashtags: Array.isArray(post.hashtags) ? post.hashtags.join(', ') : '',
      scheduled_at: Number.isNaN(normalizedDate.getTime())
        ? ''
        : toLocalInputValue(normalizedDate),
    })
  }

  const handleSaveEdit = async (postId) => {
    setActionLoadingId(postId)
    setError('')
    try {
      const hashtagsArray = editForm.hashtags
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean)

      const payload = {
        hook: editForm.hook,
        body: editForm.body,
        call_to_action: editForm.call_to_action,
        hashtags: hashtagsArray,
      }
      if (editForm.scheduled_at) {
        payload.scheduled_at = new Date(editForm.scheduled_at).toISOString()
      }

      const res = await fetch(`${API.scheduler}/api/v1/posts/${postId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data.detail || 'Failed to save changes')

      setEditingPostId(null)
      showToast(`Post #${postId} updated`)
      await fetchPosts(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleApprove = async (postId) => {
    setActionLoadingId(postId)
    setError('')
    try {
      const res = await fetch(`${API.scheduler}/api/v1/posts/${postId}/approve`, {
        method: 'POST',
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data.detail || 'Failed to approve post')

      showToast(`Post #${postId} approved & scheduled!`)
      await fetchPosts(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleRegenerateVideo = async (postId) => {
    setActionLoadingId(postId)
    setError('')
    try {
      const res = await fetch(
        `${API.scheduler}/api/v1/posts/${postId}/regenerate-video`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ duration: '5s' }),
        }
      )
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data.detail || 'Failed to regenerate video')

      showToast(`Queued new video render for post #${postId}`)
      await fetchPosts(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setActionLoadingId(null)
    }
  }

  const filteredPosts =
    filter === 'ALL' ? posts : posts.filter((p) => p.status === filter)

  const counts = {
    ALL: posts.length,
    PENDING_APPROVAL: posts.filter((p) => p.status === 'PENDING_APPROVAL').length,
    SCHEDULED: posts.filter((p) => p.status === 'SCHEDULED').length,
    PUBLISHED: posts.filter((p) => p.status === 'PUBLISHED').length,
    FAILED: posts.filter((p) => p.status === 'FAILED').length,
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-slate-950/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/20">
              <Sparkles className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-white">
                AI Social Media Agent
              </h1>
              <p className="text-xs text-slate-400">
                Gemini Content Engine &bull; Microservice Orchestrator
              </p>
            </div>
          </div>

          {/* Service Health Pills */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <ServiceBadge name="Content" status={health.content} />
            <ServiceBadge name="Scheduler" status={health.scheduler} />
            <ServiceBadge
              name={health.publisher?.dry_run ? 'Publisher (Dry Run)' : 'Publisher'}
              status={health.publisher}
            />
          </div>
        </div>
      </header>

      {/* Toast Notification */}
      {toast && (
        <div className="fixed bottom-6 right-6 z-50 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-950/90 px-4 py-3 text-sm font-medium text-emerald-200 shadow-xl backdrop-blur">
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          {toast}
        </div>
      )}

      {/* Main Content */}
      <main className="mx-auto grid max-w-7xl grid-cols-1 gap-8 px-6 py-8 lg:grid-cols-12">
        {/* Left Column: Composer */}
        <section className="lg:col-span-5">
          <div className="sticky top-24 rounded-2xl border border-slate-800 bg-slate-900/70 p-6 shadow-xl">
            <div className="mb-5 flex items-center gap-2">
              <Send className="h-5 w-5 text-indigo-400" />
              <h2 className="text-base font-semibold text-white">
                Generate Post Draft
              </h2>
            </div>

            {error && (
              <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-950/50 p-3 text-xs text-rose-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSchedule} className="space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Topic or Prompt
                </label>
                <textarea
                  rows={3}
                  required
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g., Using Redis caching to cut PostgreSQL query latency by 80%..."
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Platform
                  </label>
                  <select
                    value={platform}
                    onChange={(e) => setPlatform(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="x">X (Twitter) &bull; 16:9</option>
                    <option value="linkedin">LinkedIn &bull; 16:9</option>
                    <option value="instagram">Instagram &bull; 9:16</option>
                    <option value="tiktok">TikTok &bull; 9:16</option>
                    <option value="youtube">YouTube &bull; 16:9</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Tone
                  </label>
                  <select
                    value={tone}
                    onChange={(e) => setTone(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="witty">Witty</option>
                    <option value="professional">Professional</option>
                    <option value="educational">Educational</option>
                    <option value="bold">Bold / Contrarian</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Target Audience
                </label>
                <input
                  type="text"
                  value={audience}
                  onChange={(e) => setAudience(e.target.value)}
                  placeholder="software engineers, founders, tech students..."
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                />
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label className="text-xs font-medium text-slate-300">
                    Schedule Time (Local)
                  </label>
                  <button
                    type="button"
                    onClick={handleQuickTest}
                    className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
                  >
                    Set +30s (Quick Test)
                  </button>
                </div>
                <input
                  type="datetime-local"
                  required
                  value={scheduledAt}
                  onChange={(e) => setScheduledAt(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
                />
              </div>

              <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                <label className="flex cursor-pointer items-center gap-2.5 text-sm text-slate-300">
                  <input
                    type="checkbox"
                    checked={includeHashtags}
                    onChange={(e) => setIncludeHashtags(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-600 bg-slate-950 text-indigo-500 focus:ring-indigo-500"
                  />
                  <Hash className="h-4 w-4 text-slate-400" />
                  Include AI-generated hashtags
                </label>

                <div className="flex items-center justify-between gap-3">
                  <label className="flex cursor-pointer items-center gap-2.5 text-sm text-slate-300">
                    <input
                      type="checkbox"
                      checked={includeVideo}
                      onChange={(e) => setIncludeVideo(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-600 bg-slate-950 text-indigo-500 focus:ring-indigo-500"
                    />
                    <Video className="h-4 w-4 text-indigo-400" />
                    Generate AI Video (MP4)
                  </label>

                  {includeVideo && (
                    <select
                      value={videoDuration}
                      onChange={(e) => setVideoDuration(e.target.value)}
                      className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white focus:border-indigo-500 focus:outline-none"
                    >
                      <option value="5s">5 sec</option>
                      <option value="10s">10 sec</option>
                      <option value="15s">15 sec</option>
                    </select>
                  )}
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-600/25 transition hover:from-indigo-500 hover:to-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting ? (
                  <>
                    <RefreshCw className="h-4 w-4 animate-spin" />
                    Generating with Gemini...
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    Generate for Review
                  </>
                )}
              </button>
            </form>
          </div>
        </section>

        {/* Right Column: Queue & History */}
        <section className="lg:col-span-7">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-5 w-5 text-indigo-400" />
              <h2 className="text-base font-semibold text-white">Post Queue</h2>
              {hasPendingMedia && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-0.5 text-xs text-indigo-300">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  Rendering media...
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs">
                {STATUS_TABS.map((tab) => (
                  <button
                    key={tab.key}
                    onClick={() => setFilter(tab.key)}
                    className={`rounded-lg px-2.5 py-1 font-medium transition ${
                      filter === tab.key
                        ? 'bg-indigo-600 text-white'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {tab.label} ({counts[tab.key]})
                  </button>
                ))}
              </div>

              <button
                onClick={() => fetchPosts()}
                title="Refresh queue"
                className="rounded-xl border border-slate-800 bg-slate-900 p-2 text-slate-400 transition hover:border-slate-700 hover:text-white"
              >
                <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          {filteredPosts.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/30 py-16 text-center">
              <Activity className="mb-3 h-8 w-8 text-slate-600" />
              <p className="text-sm font-medium text-slate-400">No posts found</p>
              <p className="mt-1 text-xs text-slate-500">
                Create a post on the left to kick off your AI pipeline.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {filteredPosts.map((post) => {
                const isEditing = editingPostId === post.id
                const isBusy = actionLoadingId === post.id
                const canReview =
                  post.status === 'PENDING_APPROVAL' ||
                  post.status === 'DRAFT' ||
                  post.status === 'FAILED'

                return (
                  <article
                    key={post.id}
                    className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 transition hover:border-slate-700"
                  >
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs font-semibold uppercase tracking-wide text-slate-200">
                          {post.platform}
                        </span>
                        <StatusBadge status={post.status} />
                        <MediaBadge status={post.media_status} />
                        <span className="text-xs text-slate-500">#{post.id}</span>
                      </div>

                      <button
                        onClick={() => handleDelete(post.id)}
                        className="rounded-lg p-1.5 text-slate-500 transition hover:bg-rose-950/60 hover:text-rose-400"
                        title="Delete post"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>

                    {isEditing ? (
                      <div className="mb-4 space-y-3 rounded-xl border border-slate-700/80 bg-slate-950/70 p-4">
                        <div>
                          <label className="mb-1 block text-xs font-medium text-slate-400">
                            Hook
                          </label>
                          <input
                            type="text"
                            value={editForm.hook}
                            onChange={(e) =>
                              setEditForm({ ...editForm, hook: e.target.value })
                            }
                            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
                          />
                        </div>

                        <div>
                          <label className="mb-1 block text-xs font-medium text-slate-400">
                            Body
                          </label>
                          <textarea
                            rows={3}
                            value={editForm.body}
                            onChange={(e) =>
                              setEditForm({ ...editForm, body: e.target.value })
                            }
                            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
                          />
                        </div>

                        <div>
                          <label className="mb-1 block text-xs font-medium text-slate-400">
                            Call to Action
                          </label>
                          <input
                            type="text"
                            value={editForm.call_to_action}
                            onChange={(e) =>
                              setEditForm({
                                ...editForm,
                                call_to_action: e.target.value,
                              })
                            }
                            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
                          />
                        </div>

                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <div>
                            <label className="mb-1 block text-xs font-medium text-slate-400">
                              Hashtags (comma-separated)
                            </label>
                            <input
                              type="text"
                              value={editForm.hashtags}
                              onChange={(e) =>
                                setEditForm({ ...editForm, hashtags: e.target.value })
                              }
                              placeholder="#Redis, #Postgres"
                              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
                            />
                          </div>

                          <div>
                            <label className="mb-1 block text-xs font-medium text-slate-400">
                              Schedule Time (Local)
                            </label>
                            <input
                              type="datetime-local"
                              value={editForm.scheduled_at}
                              onChange={(e) =>
                                setEditForm({
                                  ...editForm,
                                  scheduled_at: e.target.value,
                                })
                              }
                              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
                            />
                          </div>
                        </div>

                        <div className="flex items-center gap-2 pt-1">
                          <button
                            onClick={() => handleSaveEdit(post.id)}
                            disabled={isBusy}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                          >
                            <Check className="h-3.5 w-3.5" />
                            {isBusy ? 'Saving...' : 'Save Changes'}
                          </button>
                          <button
                            onClick={() => setEditingPostId(null)}
                            disabled={isBusy}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-700"
                          >
                            <X className="h-3.5 w-3.5" />
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <p className="mb-2 text-sm font-semibold text-white">
                          {post.hook}
                        </p>
                        <p className="mb-3 whitespace-pre-line text-sm leading-relaxed text-slate-300">
                          {post.body}
                        </p>
                        {post.call_to_action && (
                          <p className="mb-3 text-sm italic text-indigo-300">
                            {post.call_to_action}
                          </p>
                        )}
                      </>
                    )}

                    {/* Video / Media Section */}
                    {post.media_status === 'PENDING' && (
                      <div className="mb-4 flex items-center gap-2 rounded-xl border border-amber-500/30 bg-amber-950/30 px-3.5 py-2.5 text-xs text-amber-200">
                        <Loader2 className="h-4 w-4 animate-spin text-amber-400" />
                        <span>
                          Generating video and uploading to MinIO... this card will
                          update automatically.
                        </span>
                      </div>
                    )}

                    {post.media_status === 'FAILED' && (
                      <div className="mb-4 flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-950/30 px-3.5 py-2.5 text-xs text-rose-200">
                        <AlertCircle className="h-4 w-4 text-rose-400" />
                        <span>
                          Video generation failed. Check content-service logs or click
                          Regenerate Video.
                        </span>
                      </div>
                    )}

                    {post.media_status === 'READY' && post.media_url && (
                      <div className="mb-4 overflow-hidden rounded-xl border border-slate-800 bg-slate-950">
                        <video
                          src={post.media_url}
                          controls
                          playsInline
                          preload="metadata"
                          className="max-h-80 w-full bg-black object-contain"
                        />
                        <div className="flex items-center justify-between gap-2 border-t border-slate-800/80 px-3 py-2 text-xs">
                          <span className="truncate text-slate-400">
                            {post.media_url}
                          </span>
                          <a
                            href={post.media_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex shrink-0 items-center gap-1 font-medium text-indigo-400 hover:text-indigo-300"
                          >
                            Open MP4
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        </div>
                      </div>
                    )}

                    {!isEditing && post.hashtags?.length > 0 && (
                      <div className="mb-4 flex flex-wrap gap-1.5">
                        {post.hashtags.map((tag, i) => (
                          <span
                            key={i}
                            className="rounded-full bg-indigo-500/10 px-2.5 py-0.5 text-xs font-medium text-indigo-300"
                          >
                            {tag.startsWith('#') ? tag : `#${tag}`}
                          </span>
                        ))}
                      </div>
                    )}

                    {/* Human-in-the-Loop Action Bar */}
                    {!isEditing && post.status !== 'PUBLISHED' && (
                      <div className="mb-3 flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-3">
                        {canReview && (
                          <button
                            onClick={() => handleApprove(post.id)}
                            disabled={isBusy || post.media_status === 'PENDING'}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            {post.media_status === 'PENDING'
                              ? 'Waiting for Video...'
                              : 'Approve & Schedule'}
                          </button>
                        )}

                        <button
                          onClick={() => startEditing(post)}
                          disabled={isBusy}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit Copy
                        </button>

                        <button
                          onClick={() => handleRegenerateVideo(post.id)}
                          disabled={isBusy || post.media_status === 'PENDING'}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600/80 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Regenerate Video
                        </button>
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-4 border-t border-slate-800/80 pt-3 text-xs text-slate-400">
                      <span className="flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5" />
                        Scheduled: {formatDate(post.scheduled_at)}
                      </span>
                      {post.published_at && (
                        <span className="flex items-center gap-1 text-emerald-400">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Published: {formatDate(post.published_at)}
                        </span>
                      )}
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  )
}

function ServiceBadge({ name, status }) {
  const ok = Boolean(status)
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium ${
        ok
          ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
          : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${ok ? 'bg-emerald-400' : 'bg-rose-400'}`}
      />
      {name}
    </span>
  )
}

function StatusBadge({ status }) {
  const styles = {
    PENDING_APPROVAL: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    SCHEDULED: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/40',
    PUBLISHED: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30',
    FAILED: 'bg-rose-500/10 text-rose-300 border-rose-500/30',
  }
  const labels = {
    PENDING_APPROVAL: 'PENDING APPROVAL',
  }
  return (
    <span
      className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        styles[status] || 'bg-slate-800 text-slate-300 border-slate-700'
      }`}
    >
      {labels[status] || status}
    </span>
  )
}

function MediaBadge({ status }) {
  if (!status || status === 'NONE') return null
  const styles = {
    PENDING: 'bg-indigo-500/10 text-indigo-300 border-indigo-500/30',
    READY: 'bg-cyan-500/10 text-cyan-300 border-cyan-500/30',
    FAILED: 'bg-rose-500/10 text-rose-300 border-rose-500/30',
  }
  const labels = {
    PENDING: 'Video: Rendering',
    READY: 'Video: Ready',
    FAILED: 'Video: Failed',
  }
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        styles[status] || 'bg-slate-800 text-slate-300 border-slate-700'
      }`}
    >
      <Video className="h-3 w-3" />
      {labels[status] || status}
    </span>
  )
}