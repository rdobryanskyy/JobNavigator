import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import Dashboard from './screens/Dashboard'
import Sources from './screens/Sources'
import Applications from './screens/Applications'

export default function App() {
  return (
    <BrowserRouter>
      <nav style={{ padding: '0.75rem 1.5rem', background: '#1a1a2e', color: '#fff', display: 'flex', gap: '1.5rem', alignItems: 'center' }}>
        <strong>JobNavigator DE</strong>
        <Link to="/" style={{ color: '#a0c4ff', textDecoration: 'none' }}>Jobs</Link>
        <Link to="/sources" style={{ color: '#a0c4ff', textDecoration: 'none' }}>Sources</Link>
        <Link to="/applications" style={{ color: '#a0c4ff', textDecoration: 'none' }}>Applications</Link>
      </nav>
      <div style={{ fontFamily: 'sans-serif', padding: '1.5rem' }}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/applications" element={<Applications />} />
        </Routes>
      </div>
    </BrowserRouter>
  )
}
