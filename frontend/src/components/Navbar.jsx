
import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/auth.js";
import LogoMark from "./LogoMark";

function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const { status, user, logout } = useAuth();
  const navigate = useNavigate();
  const firstName = user?.full_name?.trim().split(/\s+/)[0];

  const handleLogout = async () => {
    if (loggingOut) return;

    setLoggingOut(true);

    try {
      await logout();
    } finally {
      navigate("/login");
    }
  };

  const closeMenu = () => setMenuOpen(false);

  return (
    <nav className="navbar">
      <Link to="/" className="logo" onClick={closeMenu}>
        <LogoMark />
        <span className="logo-word">
          Schol<span>yx</span>
        </span>
      </Link>

      <button
        className="menu-toggle"
        onClick={() => setMenuOpen(!menuOpen)}
        aria-label="Toggle navigation menu"
        aria-expanded={menuOpen}
      >
        ☰
      </button>

      <div className={`nav-links ${menuOpen ? "active" : ""}`}>
        {status === "authenticated" ? (
          <>
            <NavLink
              to="/dashboard"
              end
              className={({ isActive }) =>
                `nav-link${isActive ? " nav-link-active" : ""}`
              }
              onClick={closeMenu}
            >
              Dashboard
            </NavLink>
            <NavLink
              to="/scholarships"
              end
              className={({ isActive }) =>
                `nav-link${isActive ? " nav-link-active" : ""}`
              }
              onClick={closeMenu}
            >
              Scholarships
            </NavLink>
            <NavLink
              to="/eligibility"
              className={({ isActive }) =>
                `nav-link${isActive ? " nav-link-active" : ""}`
              }
              onClick={closeMenu}
            >
              Eligibility Checker
            </NavLink>
            <NavLink
              to="/applications"
              className={({ isActive }) =>
                `nav-link${isActive ? " nav-link-active" : ""}`
              }
              onClick={closeMenu}
            >
              My Applications
            </NavLink>
            <NavLink
              to="/profile"
              className={({ isActive }) =>
                `nav-link${isActive ? " nav-link-active" : ""}`
              }
              onClick={closeMenu}
            >
              My Profile
            </NavLink>

            <div className="nav-user">
            {firstName && (
              <span className="nav-user-name">
                Hi, {firstName}
              </span>
            )}

            <button
              type="button"
              className="nav-logout-btn"
              onClick={handleLogout}
              disabled={loggingOut}
            >
              {loggingOut ? "Logging out..." : "Logout"}
            </button>
            </div>
          </>
        ) : status === "loading" ? null : (
          <>
            <Link to="/" onClick={closeMenu}>Home</Link>
            <Link to="/scholarships" onClick={closeMenu}>
              Scholarships
            </Link>
            <Link to="/about" onClick={closeMenu}>
              About
            </Link>
            <div className="nav-buttons">
              <Link
                to="/login"
                className="login-btn"
                onClick={closeMenu}
              >
                Login
              </Link>

              <Link
                to="/register"
                className="get-started-btn"
                onClick={closeMenu}
              >
                Get Started
              </Link>
            </div>
          </>
        )}
      </div>
    </nav>
  );
}

export default Navbar;
