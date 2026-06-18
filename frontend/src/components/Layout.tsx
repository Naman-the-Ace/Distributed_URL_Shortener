import { useState } from 'react';
import { Activity, BarChart3, BookOpen, Link2, LogOut, Menu, Network, Plus, X } from 'lucide-react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { ToastHost } from './UI';

const links = [
  { to: '/', label: 'Overview', icon: Activity },
  { to: '/shorten', label: 'Shorten', icon: Plus },
  { to: '/links', label: 'Links', icon: Link2 },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const signOut = async () => { await logout(); navigate('/login'); };
  return <div className="app-shell">
    <header className="topbar">
      <NavLink to="/" className="brand" aria-label="LatticeURL home"><span className="brand-mark"><Network size={22} /></span><span>Lattice<span>URL</span><small>DISTRIBUTED LINK INFRASTRUCTURE</small></span></NavLink>
      <button className="mobile-menu" aria-label="Toggle navigation" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
      <nav className={open ? 'nav open' : 'nav'} aria-label="Primary navigation">
        {links.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)} className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}><Icon size={17} />{label}</NavLink>)}
        <a className="nav-link" href="/api/docs" target="_blank" rel="noreferrer"><BookOpen size={17} />API Docs</a>
      </nav>
      <div className="user-menu"><span className="system-live"><i />SYSTEM ONLINE</span><span className="user-email">{user?.email}</span><button className="icon-button" onClick={signOut} title="Sign out" aria-label="Sign out"><LogOut size={18} /></button></div>
    </header>
    <main className="main-content"><Outlet /></main>
    <footer className="footer"><span>LatticeURL // FastAPI · PostgreSQL · Redis Streams</span><span>Observable by design</span></footer>
    <ToastHost />
  </div>;
}
