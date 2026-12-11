
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import LogoMark from "../components/LogoMark";
import { useAuth } from "../context/auth.js";
import { verifyEmail } from "../services/api.js";
import "../styles/verifyEmail.css";

function VerifyEmail() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");
  const { status, refreshProfile } = useAuth();

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);

  const handleVerification = async () => {
    if (!token || loading || result?.type === "success") {
      return;
    }

    setLoading(true);
    setResult(null);

    try {
      await verifyEmail(token);

      if (status === "authenticated") {
        try {
          await refreshProfile();
        } catch {
          // Verification succeeded even if refreshing the profile fails.
        }
      }

      setResult({
        type: "success",
        message: "Your email address has been successfully verified.",
      });
    } catch (error) {
      const detail = error?.data?.detail;

      setResult({
        type: "error",
        message:
          typeof detail === "string"
            ? detail
            : "This verification link is invalid, expired, or has already been used. Please request a new verification email.",
      });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="verify-email-page">
      <div className="verify-email-atmosphere" aria-hidden="true">
        <span className="verify-email-glow verify-email-glow--teal" />
        <span className="verify-email-glow verify-email-glow--navy" />
        <span className="verify-email-ring" />
        <span className="verify-email-dots" />
      </div>

      <div className="verify-email-shell">
        <header className="verify-email-header">
          <Link to="/" className="verify-email-logo">
            <LogoMark />
            <span className="verify-email-logo-word">
              Schol<span>yx</span>
            </span>
          </Link>

          <Link to="/" className="verify-email-back">
            Back to home
          </Link>
        </header>

        <main className="verify-email-main">
          <section className="verify-email-card">
            <div className="verify-email-icon" aria-hidden="true">
              {result?.type === "success" ? "✓" : "✉"}
            </div>

            <span className="verify-email-eyebrow">
              EMAIL VERIFICATION
            </span>

            <h1>
              {result?.type === "success"
                ? "Email verified!"
                : "Verify your email"}
            </h1>

            <p className="verify-email-description">
              {result?.type === "success"
                ? "Your email address is now verified. You can receive important scholarship deadline reminders from Scholyx."
                : "Confirm your email address to receive important scholarship updates and deadline reminders."}
            </p>

            {!token && (
              <div className="verify-email-message verify-email-message--error">
                No verification token was found in this link. Please open
                the verification link sent to your email.
              </div>
            )}

            {result && (
              <div
                className={`verify-email-message verify-email-message--${result.type}`}
                role="status"
                aria-live="polite"
              >
                {result.message}
              </div>
            )}

            {token && result?.type !== "success" && (
              <button
                type="button"
                className="verify-email-button"
                onClick={handleVerification}
                disabled={loading}
              >
                {loading ? (
                  <>
                    <span className="verify-email-spinner" />
                    Verifying...
                  </>
                ) : (
                  "Verify Email Address"
                )}
              </button>
            )}

            {result?.type === "success" && (
              <Link
                to={status === "authenticated" ? "/dashboard" : "/login"}
                className="verify-email-button"
              >
                {status === "authenticated"
                  ? "Go to Dashboard"
                  : "Go to Login"}
              </Link>
            )}

            {result?.type === "error" && (
              <Link to="/login" className="verify-email-secondary">
                Go to Login
              </Link>
            )}

            <p className="verify-email-footer">
              Need help? You can request another verification email from
              your Scholyx dashboard.
            </p>
          </section>
        </main>
      </div>
    </div>
  );
}

export default VerifyEmail;
