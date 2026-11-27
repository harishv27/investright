import { useEffect, useId, useRef, useState } from "react";
import { api } from "../api/client";

export default function Auth({ onAuthenticated }) {
  const googleButtonRef = useRef(null);
  const ids = { name: useId(), email: useId(), age: useId(), password: useId() };
  const googleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [age, setAge] = useState("");
  const [showPass, setShowPass] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!googleClientId || !googleButtonRef.current) return undefined;
    const renderGoogleButton = () => {
      if (!window.google?.accounts?.id || !googleButtonRef.current) return;
      window.google.accounts.id.initialize({
        client_id: googleClientId,
        callback: async ({ credential }) => {
          setError("");
          setLoading(true);
          try {
            const result = await api.loginWithGoogle(credential);
            api.setToken(result.access_token);
            await onAuthenticated();
          } catch (e) {
            setError(e.message || "Google login failed. Please try again.");
          } finally {
            setLoading(false);
          }
        },
      });
      googleButtonRef.current.replaceChildren();
      window.google.accounts.id.renderButton(googleButtonRef.current, {
        theme: "outline", size: "large", width: 348, text: "continue_with",
      });
    };
    if (window.google?.accounts?.id) { renderGoogleButton(); return undefined; }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true; script.defer = true;
    script.onload = renderGoogleButton;
    document.head.appendChild(script);
    return () => script.remove();
  }, [googleClientId, onAuthenticated]);

  const submit = async () => {
    setError("");
    if (!email.trim() || !password) { setError("Please enter your email and password."); return; }
    if (mode === "signup" && !fullName.trim()) { setError("Please enter your name."); return; }
    if (mode === "signup" && password.length < 6) { setError("Choose a password with at least 6 characters."); return; }
    setLoading(true);
    try {
      const result =
        mode === "login"
          ? await api.login(email.trim(), password)
          : await api.signup(fullName.trim(), email.trim(), password, age ? Number(age) : null);
      api.setToken(result.access_token);
      await onAuthenticated();
    } catch (e) {
      setError(e.message || "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <form className="auth" onSubmit={(e) => { e.preventDefault(); submit(); }} noValidate>
      {/* Hero */}
      <div className="auth-hero">
        <div className="auth-hero-icon" aria-hidden="true">F</div>
        <h1 className="auth-hero-title">
          {mode === "login" ? "Welcome back" : "Create your account"}
        </h1>
        <div className="auth-hero-sub">
          {mode === "login"
            ? "Log in to pick up where you left off."
            : "Answer a few questions and get an evidence-backed investment match."}
        </div>
      </div>

      {/* Mode switcher */}
      <div className="auth-tabs" role="tablist" aria-label="Log in or sign up">
        <button type="button" role="tab" aria-selected={mode === "login"} className={`auth-tab${mode === "login" ? " active" : ""}`} onClick={() => { setMode("login"); setError(""); }}>
          Log in
        </button>
        <button type="button" role="tab" aria-selected={mode === "signup"} className={`auth-tab${mode === "signup" ? " active" : ""}`} onClick={() => { setMode("signup"); setError(""); }}>
          Sign up
        </button>
      </div>

      {error && <div className="auth-error" role="alert">{error}</div>}

      {/* Google */}
      {googleClientId && (
        <>
          <div className="google-button" ref={googleButtonRef} />
          <div className="auth-divider"><span>or continue with email</span></div>
        </>
      )}

      {/* Fields */}
      {mode === "signup" && (
        <div className="auth-field">
          <label htmlFor={ids.name}>Your name</label>
          <input
            id={ids.name}
            type="text"
            placeholder="Priya Sharma"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            autoComplete="name"
          />
        </div>
      )}

      <div className="auth-field">
        <label htmlFor={ids.email}>Email</label>
        <input
          id={ids.email}
          type={mode === "login" ? "text" : "email"}
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete={mode === "login" ? "username" : "email"}
        />
      </div>

      {mode === "signup" && (
        <div className="auth-field">
          <label htmlFor={ids.age}>Age <span className="auth-optional">(optional)</span></label>
          <input
            id={ids.age}
            type="number"
            inputMode="numeric"
            placeholder="e.g. 28"
            value={age}
            onChange={(e) => setAge(e.target.value)}
          />
        </div>
      )}

      <div className="auth-field">
        <label htmlFor={ids.password}>Password</label>
        <div className="pass-wrap">
          <input
            id={ids.password}
            type={showPass ? "text" : "password"}
            placeholder={mode === "signup" ? "At least 6 characters" : ""}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
          />
          <button className="pass-toggle" type="button" aria-pressed={showPass} onClick={() => setShowPass((s) => !s)}>
            {showPass ? "Hide" : "Show"}
          </button>
        </div>
      </div>

      <button className="btn btn-block auth-submit" type="submit" disabled={loading}>
        {loading ? "Please wait…" : mode === "login" ? "Log in →" : "Create my account →"}
      </button>

      <p className="auth-fine">
        InvestRight is decision support, not licensed financial advice. You can read how your data is
        handled under Profile &amp; settings once you're signed in.
      </p>
    </form>
  );
}
