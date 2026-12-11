
import { useState } from "react";
import Footer from "../components/Footer";
import Navbar from "../components/Navbar";
import { useAuth } from "../context/auth.js";
import { resendVerificationEmail } from "../services/api.js";
import "../styles/dashboard.css";

function Dashboard() {
  const { user } = useAuth();

  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState(null);

  const firstName = user?.full_name?.trim().split(/\s+/)[0];

  const handleVerifyEmail = async () => {
    if (sending) return;

    setSending(true);
    setMessage(null);

    try {
      await resendVerificationEmail();

      setMessage({
        type: "success",
        text: "Verification email sent! Please check your inbox.",
      });
    } catch (error) {
      const detail = error?.data?.detail;

      setMessage({
        type: "error",
        text:
          typeof detail === "string"
            ? detail
            : "Unable to send the verification email. Please try again later.",
      });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="dashboard-page">
      <Navbar />

      <main className="dashboard-main">
        <section className="dashboard-card">
          <span className="dashboard-eyebrow">STUDENT DASHBOARD</span>

          <h1>You are logged in.</h1>

          <p>
            {firstName ? `Welcome back, ${firstName}. ` : "Welcome back. "}
            Your dashboard will be built in a future update.
          </p>

          {user?.email_verified === false && (
            <div className="verification-banner">
              <div className="verification-banner-content">
                <span className="verification-banner-icon">
                  <span aria-hidden="true">✉</span>
                </span>

                <div className="verification-banner-text">
                  <h2>Verify your email address</h2>

                  <p>
                    Verify your email address to receive reminders about
                    upcoming scholarship deadlines.
                  </p>
                </div>
              </div>

              <button
                type="button"
                className="verification-button"
                onClick={handleVerifyEmail}
                disabled={sending}
              >
                {sending ? "Sending..." : "Verify Email"}
              </button>

              {message && (
                <p
                  className={`verification-message ${message.type}`}
                  role="status"
                  aria-live="polite"
                >
                  {message.text}
                </p>
              )}
            </div>
          )}
        </section>
      </main>

      <Footer />
    </div>
  );
}

export default Dashboard;
