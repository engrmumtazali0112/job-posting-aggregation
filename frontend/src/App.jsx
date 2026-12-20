import { useState, useEffect, lazy, Suspense } from 'react'
import { Link, NavLink, Outlet, Route, Routes, Navigate, useLocation, useParams } from 'react-router-dom'
import { useAuth } from './auth.jsx'
import { api } from './api'
import Icon from './components/Icon.jsx'
import logo from './assets/JobBoard Trusty Growth Icons.png'
import { useOutside } from './components/ui.jsx'
import Home from './pages/Home.jsx'

// Everything except the home page is loaded on demand, so the first visit downloads far less code.
const lazyPage = (loader, name) => lazy(() => loader().then((m) => ({ default: name ? m[name] : m.default })))
const lazyGroup = (loader, names) => Object.fromEntries(names.map((n) => [n, lazyPage(loader, n)]))
const Jobs = lazyPage(() => import('./pages/Jobs.jsx'))
const JobDetail = lazyPage(() => import('./pages/JobDetail.jsx'))
const Company = lazyPage(() => import('./pages/Company.jsx'))
const CompanySearch = lazyPage(() => import('./pages/CompanySearch.jsx'))
const ForgotPassword = lazyPage(() => import('./pages/ForgotPassword.jsx'))
const ResetPassword = lazyPage(() => import('./pages/ResetPassword.jsx'))
const Apply = lazyPage(() => import('./pages/Apply.jsx'))
const { About, Contact, Privacy, Terms } = lazyGroup(() => import('./pages/Legal.jsx'), ['About', 'Contact', 'Privacy', 'Terms'])
const { Login, Register, VerifyEmail } = lazyGroup(() => import('./pages/Auth.jsx'), ['Login', 'Register', 'VerifyEmail'])
const { Notifications, Messages } = lazyGroup(() => import('./pages/Inbox.jsx'), ['Notifications', 'Messages'])
const E = lazyGroup(() => import('./pages/Employer.jsx'), ['Layout', 'LandingPage', 'Dashboard', 'PostJob', 'MyJobs', 'EditJob', 'Candidates', 'CompanyProfile'])
const A = lazyGroup(() => import('./pages/Admin.jsx'), ['Layout', 'Dashboard', 'Jobs', 'EditJob', 'Users', 'Companies', 'Settings'])
const S = lazyGroup(() => import('./pages/Seeker.jsx'), ['Layout', 'Dashboard', 'Applications', 'Saved', 'Profile'])

const SEEKER_MENU = [['/my', 'dash', 'Dashboard'], ['/my/applications', 'briefcase', 'My applications'], ['/my/saved', 'bookmark', 'Saved jobs'], ['/my/profile', 'user', 'Profile'], ['/companies', 'star', 'Company reviews']]
const HIRING_MENU = [['/employer/dashboard', 'dash', 'Employer dashboard'], ['/employer/dashboard/post', 'pencil', 'Post a job'], ['/employer/dashboard/company', 'building', 'Company profile']]
const MENU = {
  job_seeker: SEEKER_MENU,
  employer: HIRING_MENU,
  admin: [['/admin', 'dash', 'Admin dashboard'], ['/admin/jobs', 'briefcase', 'Review jobs'], ['/notifications', 'bell', 'Notifications']],
}

// The PNG is a square with large white margins, so .logo-crop (home.css) crops it to the artwork.
// Change the size with --logo-h on .logo-crop instead of editing the image.
function Logo() {
  return <span className="logo-crop"><img src={logo} alt="JobBoard" /></span>
}

function Navbar() {
  const { user, logout, counts } = useAuth()
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const ref = useOutside(open, () => setOpen(false))
  
  useEffect(() => { setOpen(false) }, [pathname])
  
  const role = user?.role
  const cnt = (n) => (n > 0 ? <span className="badge">{n > 9 ? '9+' : n}</span> : null)
  
  // Safely access counts, default to 0 if undefined
  const msgCount = counts?.messages || 0
  const notifCount = counts?.notifications || 0

  return (
    <header className="nav2">
      <div className="wrap nav2-in">
        <Link to="/" className="logo-link" aria-label="JobBoard home"><Logo /></Link>
        <NavLink to="/" end className="tl">Home</NavLink>
        <NavLink to="/companies" className="tl">Company reviews</NavLink>
        <div className="nav-spacer" />
        {user ? (
          <>
            {role === 'job_seeker' && <Link to="/my/saved" className="ibtn" title="Saved jobs"><Icon name="bookmark" fill /></Link>}
            {role !== 'admin' && <NavLink to="/messages" className="ibtn" title="Messages"><Icon name="chat" fill />{cnt(msgCount)}</NavLink>}
            <NavLink to="/notifications" className="ibtn" title="Notifications"><Icon name="bell" fill />{cnt(notifCount)}</NavLink>
            <div className="menu-wrap" ref={ref}>
              <button className={'ibtn' + (open ? ' active' : '')} onClick={() => setOpen(!open)} title="Account" aria-haspopup="menu" aria-expanded={open}><Icon name="user" fill /></button>
              {open && (
                <div className="menu" role="menu">
                  <div className="menu-email">{user.email}</div>
                  {(MENU[role] || []).map(([to, ic, label]) => <Link key={to} to={to}><Icon name={ic} fill size={18} />{label}</Link>)}
                  <button className="menu-out" onClick={logout}>Sign out</button>
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="nav-btns">
            <Link to="/login" className="btn btn-ghost sm">Sign in</Link>
            <Link to="/register" className="btn btn-outline sm">Register</Link>
          </div>
        )}
        {role !== 'employer' && role !== 'admin' && <><div className="nav-sep" /><Link to="/employer" className="post">Employers / Post Job</Link></>}
      </div>
    </header>
  )
}

// Edit these three links to point at your real pages.
const SOCIAL = [
  ['Instagram', 'https://www.instagram.com/yourjobboard',
    <><rect x="3" y="3" width="18" height="18" rx="5" /><circle cx="12" cy="12" r="4" /><circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none" /></>],
  ['LinkedIn', 'https://www.linkedin.com/company/yourjobboard',
    <><path d="M7 10v7M7 7v.01M11 17v-4a2 2 0 0 1 4 0v4M11 10v7" /><rect x="3" y="3" width="18" height="18" rx="3" /></>],
  ['Facebook', 'https://www.facebook.com/yourjobboard',
    <path d="M14 8h2.5V4.5H14a3.5 3.5 0 0 0-3.5 3.5v2H8v3.5h2.5V20H14v-6.5h2.5L17 10h-3V8.4c0-.2.2-.4.4-.4z" />],
]

function Footer() {
  return (
    <footer className="sitefoot dark">
      <div className="wrap">
        <div className="sitefoot-in">
          <div className="col wide">
            <Link to="/" className="logo-link" aria-label="JobBoard home"><Logo /></Link>
            <span>Connecting people with jobs from top sources and verified employers across Pakistan.</span>
            <div className="social">
              {SOCIAL.map(([label, href, icon]) => (
                <a key={label} href={href} target="_blank" rel="noopener noreferrer" aria-label={label} title={label}>
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{icon}</svg>
                </a>
              ))}
            </div>
          </div>
          <div className="col"><strong>Job seekers</strong><Link to="/jobs">Find jobs</Link><Link to="/companies">Company reviews</Link><Link to="/register">Create account</Link></div>
          <div className="col"><strong>Employers</strong><Link to="/employer">Post a job</Link><Link to="/register?role=employer">Create employer account</Link></div>
        </div>
        <div className="copy2">© {new Date().getFullYear()} JobBoard. All rights reserved. · <Link to="/about">About</Link> · <Link to="/contact">Contact</Link> · <Link to="/privacy">Privacy</Link> · <Link to="/terms">Terms</Link></div>
      </div>
    </footer>
  )
}

export function Protected({ role, children }) {
  const { user, ready } = useAuth()
  if (!ready) return <div className="wrap pad">Loading...</div>
  if (!user) return <Navigate to="/login" replace />
  const allowed = role ? [].concat(role) : null
  if (allowed && !allowed.includes(user.role)) return <div className="wrap pad"><div className="card empty">You do not have access to this page.</div></div>
  return children
}

// Messages and notifications open inside the user's own dashboard layout (sidebar stays visible).
function RoleShell() {
  const { user } = useAuth()
  if (user?.role === 'employer') return <E.Layout />
  if (user?.role === 'job_seeker') return <S.Layout />
  if (user?.role === 'admin') return <A.Layout />
  return <Outlet />
}

// Jobs with application questions: show a clear "Answer questions & apply" button above the job page.
function JobDetailGate() {
  const { id } = useParams(); const { user } = useAuth()
  const [job, setJob] = useState(null)
  useEffect(() => { api('/jobs/' + id).then(setJob).catch(() => setJob(null)) }, [id])
  const n = job?.questions?.length || 0
  return (
    <>
      {user?.role === 'job_seeker' && job?.source_type === 'employer' && n > 0 && (
        <div className="wrap"><div className="card apply-banner">
          <div><strong>This employer has {n} question{n === 1 ? '' : 's'} for applicants.</strong><div className="muted">Answer them to send your application.</div></div>
          <Link to={`/jobs/${id}/apply`} className="btn btn-primary">Answer questions &amp; apply</Link>
        </div></div>)}
      <JobDetail />
    </>
  )
}

function ScrollTop() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

export default function App() {
  const { pathname } = useLocation()
  // dashboards (job seeker, employer, admin) have their own sidebar layout, so no footer there
  const inPanel = /^\/(my|admin|employer\/dashboard|messages|notifications)(\/|$)/.test(pathname)
  return (
    <>
      <ScrollTop />
      <Navbar />
      <main>
        <Suspense fallback={<div className="wrap pad">Loading...</div>}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/jobs" element={<Jobs />} />
          <Route path="/jobs/:id" element={<JobDetailGate />} />
          <Route path="/jobs/:id/apply" element={<Protected role="job_seeker"><Apply /></Protected>} />
          <Route path="/companies" element={<CompanySearch />} />
          <Route path="/companies/:id" element={<Company />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/about" element={<About />} />
          <Route path="/contact" element={<Contact />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/terms" element={<Terms />} />
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/verify-email/:token" element={<VerifyEmail />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/reset-password/:token" element={<ResetPassword />} />

          <Route path="/employer" element={<E.LandingPage />} />
          <Route path="/employer/dashboard" element={<Protected role="employer"><E.Layout /></Protected>}>
            <Route index element={<E.Dashboard />} />
            <Route path="post" element={<E.PostJob />} />
            <Route path="jobs" element={<E.MyJobs />} />
            <Route path="jobs/:id/edit" element={<E.EditJob />} />
            <Route path="candidates" element={<E.Candidates />} />
            <Route path="company" element={<E.CompanyProfile />} />
          </Route>

          <Route path="/admin" element={<Protected role="admin"><A.Layout /></Protected>}>
            <Route index element={<A.Dashboard />} />
            <Route path="jobs" element={<A.Jobs />} />
            <Route path="jobs/:id/edit" element={<A.EditJob />} />
            <Route path="users" element={<A.Users />} />
            <Route path="companies" element={<A.Companies />} />
            <Route path="settings" element={<A.Settings />} />
          </Route>

          <Route path="/my" element={<Protected role="job_seeker"><S.Layout /></Protected>}>
            <Route index element={<S.Dashboard />} />
            <Route path="applications" element={<S.Applications />} />
            <Route path="saved" element={<S.Saved />} />
            <Route path="profile" element={<S.Profile />} />
          </Route>

          <Route element={<Protected><RoleShell /></Protected>}>
            <Route path="/notifications" element={<Notifications />} />
            <Route path="/messages" element={<Messages />} />
          </Route>
          <Route path="*" element={<div className="wrap pad"><div className="card empty">Page not found.</div></div>} />
        </Routes>
        </Suspense>
      </main>
      {!inPanel && <Footer />}
    </>
  )
}