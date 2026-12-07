import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'

// Session self-heal: a dashboard tab opened before the session cookie existed (or after the API token was rotated)
// gets 401 from every /api call. Reload the page once so the server can hand out a fresh session cookie (local mode)
// or show /login (login mode). The flag prevents a reload loop if the server keeps refusing.
const RELOAD_FLAG = 'salefox-session-reload'
const nativeFetch = window.fetch.bind(window)
window.fetch = async (input, init) => {
  const response = await nativeFetch(input, init)
  const url = typeof input === 'string' ? input : input?.url || ''
  if (url.includes('/api/')) {
    if (response.status === 401 && !sessionStorage.getItem(RELOAD_FLAG)) {
      sessionStorage.setItem(RELOAD_FLAG, '1')
      window.location.reload()
    } else if (response.ok) {
      sessionStorage.removeItem(RELOAD_FLAG)
    }
  }
  return response
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
