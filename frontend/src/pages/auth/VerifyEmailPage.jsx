import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "../../api/axios";
import AuthShell from "../../components/shell/AuthShell";
import AuthAlert from "../../components/shell/AuthAlert";

// Landing page for the link in the confirmation email: /verify-email?token=...
function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");
  const [state, setState] = useState(token ? "checking" : "error");
  const [message, setMessage] = useState(token ? "" : "This confirmation link is missing its token.");

  useEffect(() => {
    if (!token) return;
    api
      .post("/auth/verify-email", { token })
      .then((res) => {
        setState("success");
        setMessage(res.data.message);
      })
      .catch((err) => {
        setState("error");
        setMessage(
          err.response?.data?.detail ||
            "We couldn't confirm your email. The link may have expired; request a new one from the login page."
        );
      });
  }, [token]);

  return (
    <AuthShell>
      <h1 className="h1">Email confirmation</h1>

      {state === "checking" && <p role="status" className="mt-4 text-base text-muted">Confirming your email address...</p>}

      {state === "success" && <AuthAlert tone="ok">{message}</AuthAlert>}

      {state === "error" && <AuthAlert tone="bad">{message}</AuthAlert>}

      {state !== "checking" && (
        <Link to="/login" className="btn btn-primary mt-6">
          Go to sign in
        </Link>
      )}
    </AuthShell>
  );
}

export default VerifyEmailPage;
