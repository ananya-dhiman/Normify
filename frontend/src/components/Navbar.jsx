import { Link } from 'react-router-dom';
import { Scale } from 'lucide-react';
import './Navbar.css';

export default function Navbar() {
  return (
    <nav className="navbar">
      <div className="navbar-inner">
        <Link to="/" className="navbar-logo">
          <Scale size={28} className="logo-icon" />
          <span className="logo-text">Normify</span>
        </Link>
        <div className="navbar-actions">
          <Link to="/login" className="btn btn-ghost btn-sm">Login</Link>
          <Link to="/register" className="btn btn-primary btn-sm">Get Started</Link>
        </div>
      </div>
    </nav>
  );
}
