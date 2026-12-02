
import { Link } from "react-router-dom";
import { useAuth } from "../context/auth.js";
import LogoMark from "./LogoMark";

function Footer() {
  const { status } = useAuth();

  return (
    <footer className="footer">
      <div className="footer-content">
        <div className="footer-brand">
          <Link to="/" className="logo">
            <LogoMark />
            <span className="logo-word">
              Schol<span>yx</span>
            </span>
          </Link>
          <p>
            Discover scholarships, check your eligibility,
            and take the next step towards your dreams.
          </p>
        </div>

        <div className="footer-links">
          <h3>Quick Links</h3>
          {status === "authenticated" ? (
            <>
              <Link to="/dashboard">Dashboard</Link>
              <Link to="/scholarships">Scholarships</Link>
              <Link to="/applications">My Applications</Link>
              <Link to="/profile">My Profile</Link>
            </>
          ) : (
            <>
              <Link to="/scholarships">Scholarships</Link>
              <Link to="/about">About Us</Link>
              <Link to="/login">Login</Link>
              <Link to="/register">Get Started</Link>
            </>
          )}
        </div>
      </div>

      <div className="footer-bottom">
        <p>© {new Date().getFullYear()} Scholyx. All rights reserved.</p>
      </div>
    </footer>
  );
}

export default Footer;
