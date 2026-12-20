// Where the API lives. Leave VITE_API_URL empty to use the same origin ("/api"): the Vite dev proxy locally (vite.config.js)
// and the rewrite in vercel.json (to the Railway backend) in production. Set it only if the API is on another domain; then add
// this site's address to CORS_ORIGINS on the server. Works whether it is "https://host" or "https://host/api".
// (It used to fall back to http://localhost:8000, so a Vercel build without VITE_API_URL called the visitor's own computer.)
// VITE_API_BASE_URL is accepted as an alias of VITE_API_URL. Example (Railway frontend): VITE_API_URL=https://<backend>.up.railway.app
const ROOT = (import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '').replace(/\/api$/, '')
export const API = ROOT + '/api'

// Shown when an /api call gets the website's index.html instead of JSON: the build had no VITE_API_URL, so the
// browser asked the frontend server (serve -s answers every path with index.html) instead of the backend.
const HTML_INSTEAD_OF_API = 'The app could not reach its server (it got a web page instead of data). ' +
  'The API address is missing from this build: set VITE_API_URL on the frontend service and redeploy it.'
const isHtml = (res) => (res.headers.get('content-type') || '').includes('text/html')

export const getToken = () => sessionStorage.getItem('token')
export const setToken = (t) => (t ? sessionStorage.setItem('token', t) : sessionStorage.removeItem('token'))

async function request(path, { method = 'GET', body, form, formData } = {}) {
  const headers = {}
  const t = getToken()
  if (t) headers.Authorization = 'Bearer ' + t
  let payload
  if (formData) payload = formData                  // multipart: the browser sets the Content-Type (with its boundary)
  else if (form) { payload = new URLSearchParams(form); headers['Content-Type'] = 'application/x-www-form-urlencoded' }
  else if (body !== undefined) { payload = JSON.stringify(body); headers['Content-Type'] = 'application/json' }
  let res
  try { res = await fetch(API + path, { method, headers, body: payload }) }
  catch { throw new Error('Cannot reach the server. Please try again.') }
  if (isHtml(res)) {
    console.error('[api] got HTML instead of JSON from', API + path, '- is VITE_API_URL set for this build?')
    const e = new Error(HTML_INSTEAD_OF_API); e.status = res.status; e.code = 'api_url_misconfigured'; throw e
  }
  if (!res.ok) {
    const DEFAULT = 'Something went wrong'
    let msg = DEFAULT, code
    try {
      const d = await res.json()
      if (d.detail && typeof d.detail === 'object' && !Array.isArray(d.detail)) { msg = d.detail.message || msg; code = d.detail.code }   // {code, message}
      else msg = typeof d.detail === 'string' ? d.detail : Array.isArray(d.detail) ? d.detail.map((x) => x.msg.replace(/^Value error, /, '')).join(', ') : msg
    } catch { /* keep default */ }
    if (msg === DEFAULT && [502, 503, 504].includes(res.status)) msg = 'The server is starting up (it sleeps when idle). Please wait about a minute and try again.'
    const e = new Error(msg); e.status = res.status; e.code = code; throw e
  }
  return res
}

export async function api(path, opts) {
  const res = await request(path, opts)
  if (res.status === 204) return null
  try { return await res.json() }
  catch { throw new Error('The server sent an answer the app could not read. Please try again.') }
}
// For paginated endpoints: returns { items, total } using the X-Total-Count header
export async function apiList(path) {
  const res = await request(path)
  const items = await res.json()
  return { items, total: Number(res.headers.get('X-Total-Count') || items.length) }
}
export const qs = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== '' && v != null)).toString()

export const JOB_TYPES = { full_time: 'Full-time', part_time: 'Part-time', contract: 'Contract', fresher: 'Fresher', temporary: 'Temporary', internship: 'Internship' }
export const WORKPLACES = { in_person: 'In person', remote: 'Remote', hybrid: 'Hybrid' }
export const CATEGORIES = { private: 'Private', government: 'Government', contract: 'Contract', ngo: 'NGO' }
export const TIMELINES = ['1 to 3 days', '3 to 7 days', '1 to 2 weeks', '2 to 4 weeks', 'More than 4 weeks']
export const STATUS_LABEL = { new: 'Applied', reviewing: 'Application viewed', contacting: 'Employer contacted you', interviewing: 'Interview', hired: 'Hired', rejected: 'Not selected by employer' }

const asDate = (d) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(d) ? d : d + 'Z')   // server sends UTC without a zone
export function timeAgo(d) {
  if (!d) return ''
  const s = Math.max(0, (Date.now() - asDate(d)) / 1000)
  if (s < 3600) return Math.max(1, Math.floor(s / 60)) + 'm ago'
  if (s < 86400) return Math.floor(s / 3600) + 'h ago'
  if (s < 86400 * 30) return Math.floor(s / 86400) + 'd ago'
  return asDate(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}
export const shortDate = (d) => asDate(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })

const money = (n) => 'Rs ' + Number(n).toLocaleString('en-PK')
export function payText(j) {
  const { salary_min: a, salary_max: b, salary_period: p } = j
  if (!a && !b) return ''
  const per = ' a ' + (p || 'month')
  if (a && b) return a === b ? money(a) + per : `${money(a)} - ${money(b)}${per}`
  return a ? `From ${money(a)}${per}` : `Up to ${money(b)}${per}`
}