import { Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import { Loading } from './components/UI';
import { useAuth } from './hooks/useAuth';
import AnalyticsPage from './pages/AnalyticsPage';
import AuthPage from './pages/AuthPage';
import DashboardPage from './pages/DashboardPage';
import LinksPage from './pages/LinksPage';
import ShortenPage from './pages/ShortenPage';

function Protected() {
  const { user, loading } = useAuth();
  if (loading) return <div className="auth-loading"><Loading label="Restoring secure session"/></div>;
  return user ? <Layout/> : <Navigate to="/login" replace/>;
}

export default function App() {
  return <Routes><Route path="/login" element={<AuthPage mode="login"/>}/><Route path="/register" element={<AuthPage mode="register"/>}/><Route element={<Protected/>}><Route index element={<DashboardPage/>}/><Route path="/shorten" element={<ShortenPage/>}/><Route path="/links" element={<LinksPage/>}/><Route path="/analytics" element={<AnalyticsPage/>}/><Route path="/analytics/:shortCode" element={<AnalyticsPage/>}/></Route><Route path="*" element={<div className="not-found"><span className="eyebrow">404 / ROUTE NOT FOUND</span><h1>Lost in the lattice.</h1><a className="button primary" href="/">Return to overview</a></div>}/></Routes>;
}
