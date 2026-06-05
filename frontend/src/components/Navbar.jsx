import { Link } from "react-router-dom";

export default function Navbar() {
  return (
    <header className="navbar">
      <Link to="/" className="navbar-brand">
        URL Shortener
      </Link>
      <nav className="navbar-links">
        <Link to="/">Shorten</Link>
        <Link to="/analytics">Analytics</Link>
      </nav>
    </header>
  );
}
