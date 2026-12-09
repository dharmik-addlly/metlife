import { useEffect, useState } from "react";
import { ArrowRightIcon, ChevronLeftIcon, ChevronRightIcon, EnvelopeIcon, EyeIcon, EyeSlashIcon, LockClosedIcon, PauseIcon, PlayIcon } from "@heroicons/react/24/outline";
import { useDispatch, useSelector } from "react-redux";
import { useLocation, useNavigate } from "react-router-dom";
import metlifeLogo from "../assets/metlife-logo.svg";
import { baseApi } from "../app/api/baseApi";
import axiosClient from "../app/api/axiosClient";
import { selectAuthStatus, setUser } from "../features/auth/authSlice";
import { getErrorMessage, unwrapApi } from "../features/auth/authUtils";

import "./SignIn.css";

const phases = [
  {
    title: "Context & Requirements", purpose: "Define what to build", stages: "1–2",
    steps: ["Clarification questions", "Context package", "Requirements"],
    description: "Answer open questions and agree on what the app needs to do.",
    output: "Requirements linked to your brief", review: "Agree on scope and business rules",
  },
  {
    title: "Design & Prototype", purpose: "Try the screens", stages: "3–7",
    steps: ["Data & Solution Design", "Test Cases & Prototype", "Synthetic Test Data"],
    description: "Walk through the screens with sample data and check how information moves between them.",
    output: "Data model, prototype and tests", review: "Approve the screens and data flow",
  },
  {
    title: "Build & Handover", purpose: "Check the finished app", stages: "8–10",
    steps: ["Implementation Plan", "Build & Testing", "Handover"],
    description: "Check the test results and decide whether the app is ready for handover.",
    output: "Tested app and handover files", review: "Approve the handover",
  },
];

function Brand() {
  return <div className="signin-brand"><img src={metlifeLogo} alt="" /><strong>MetLife</strong><span>AIAE Lead Management</span></div>;
}

function Workflow() {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(() => !window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = () => { if (preference.matches) setPlaying(false); };
    preference.addEventListener("change", onChange);
    return () => preference.removeEventListener("change", onChange);
  }, []);
  const select = (next) => {
    setPlaying(false);
    setIndex((next + phases.length) % phases.length);
  };
  const PlaybackIcon = playing ? PauseIcon : PlayIcon;
  return <section className="signin-workflow" aria-label="How AIAE works" onFocus={event => {
    if (!event.currentTarget.contains(event.relatedTarget) && event.target.matches(":focus-visible")) {
      setPlaying(false);
    }
  }}>
    <div className="signin-workbar">
      <span className="signin-workflow-title"><i aria-hidden="true" />Workflow <b>{String(index + 1).padStart(2, "0")} / 03</b></span>
      <div>
        <button type="button" aria-label="Previous phase" onClick={() => select(index - 1)}><ChevronLeftIcon /></button>
        <button type="button" onClick={() => setPlaying(!playing)}><PlaybackIcon />{playing ? "Pause" : "Play"}</button>
        <button type="button" aria-label="Next phase" onClick={() => select(index + 1)}><ChevronRightIcon /></button>
      </div>
    </div>
    <div className="signin-phases" role="group" aria-label="Workflow phases">
      {phases.map((item, i) => <button type="button" key={item.title} aria-pressed={i === index} onClick={() => select(i)}>
        <small aria-hidden="true">0{i + 1}</small>{item.title}
        {i === index && <span aria-hidden="true" className="signin-progress" style={{animationPlayState: playing ? "running" : "paused"}}
          onAnimationEnd={() => { if (playing) setIndex((i + 1) % phases.length); }} />}
      </button>)}
    </div>
    <div className="signin-panels" aria-live={playing ? "off" : "polite"}>
      {phases.map((phase, i) => <div className="signin-detail" key={phase.title} aria-hidden={i !== index}>
        <div className="signin-phase-meta"><span>{phase.purpose}</span><span className="signin-range">Stages {phase.stages}</span></div>
        <ol className="signin-sequence" aria-label={phase.title}>
          {phase.steps.map((step, position) => <li key={step}>
            {position > 0 && <ArrowRightIcon aria-hidden="true" />}
            <span>{step}</span>
          </li>)}
        </ol>
        <p>{phase.description}</p>
        <dl className="signin-decision">
          <div><dt>AI delivers</dt><dd>{phase.output}</dd></div>
          <div><dt>Team checkpoint</dt><dd>{phase.review}</dd></div>
        </dl>
      </div>)}
    </div>
  </section>;
}

const rememberedEmailKey = "aiae.signin.email";
function readRememberedEmail() {
  try { return localStorage.getItem(rememberedEmailKey) || ""; } catch { return ""; }
}

function SignIn() {
  const navigate = useNavigate();
  const location = useLocation();
  const dispatch = useDispatch();
  const authStatus = useSelector(selectAuthStatus);
  const [isLoading, setIsLoading] = useState(false);
  const [savedEmail, setSavedEmail] = useState(readRememberedEmail);
  const [email, setEmail] = useState(savedEmail);
  const [rememberEmail, setRememberEmail] = useState(Boolean(email));
  const [showPassword, setShowPassword] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const from = location.state?.from;
  const checkingSession = authStatus === "idle" || authStatus === "loading";
  const redirectAfterSignIn = from?.pathname
    ? `${from.pathname}${from.search ?? ""}${from.hash ?? ""}`
    : "/systems";

  useEffect(() => {
    if (authStatus === "authenticated") {
      navigate(redirectAfterSignIn, { replace: true });
    }
  }, [authStatus, navigate, redirectAfterSignIn]);

  const handleSignIn = async (event) => {
    event.preventDefault();
    if (isLoading || checkingSession) return;
    setError("");
    setIsLoading(true);
    try {
      await axiosClient.post("/auth/login", { email: email.trim(), password });
      const { data } = await axiosClient.get("/auth/me");
      if (rememberEmail) {
        try { localStorage.setItem(rememberedEmailKey, email.trim()); } catch { /* Storage is optional. */ }
      }
      dispatch(baseApi.util.resetApiState());
      dispatch(setUser(unwrapApi(data).principal));
      setPassword("");
    } catch (err) {
      setError(err.response?.status === 401
        ? "Check your workspace email and password, then try again."
        : getErrorMessage({ data: err.response?.data }, "We couldn’t complete sign-in. Please try again."));
    } finally {
      setIsLoading(false);
    }
  };

  const submitLabel = isLoading ? "Signing in…" : checkingSession ? "Checking session…" : "Sign in";
  const VisibilityIcon = showPassword ? EyeSlashIcon : EyeIcon;
  return <main className="signin-page">
    <header className="signin-mobile-brand"><Brand /></header>
    <section className="signin-access" aria-labelledby="signin-title">
      <div>
        <h1 id="signin-title">{savedEmail && email.trim().toLowerCase() === savedEmail.toLowerCase() ? "Welcome back" : "Sign in"}</h1>
        <p>Use your workspace email and password.</p>
        <form onSubmit={handleSignIn}>
          <div><label htmlFor="signin-email">Email address</label><div className="signin-input"><EnvelopeIcon aria-hidden="true" />
            <input id="signin-email" name="email" type="email" required autoComplete="username" value={email} readOnly={isLoading} onChange={event => { setEmail(event.target.value); setError(""); }} />
          </div></div>
          <div><label htmlFor="signin-password">Password</label><div className="signin-input"><LockClosedIcon aria-hidden="true" />
            <input id="signin-password" name="password" type={showPassword ? "text" : "password"} required autoComplete="current-password" value={password} readOnly={isLoading} onChange={event => { setPassword(event.target.value); setError(""); }} />
            <button type="button" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword(!showPassword)}><VisibilityIcon /></button>
          </div></div>
          <label className="signin-remember"><input type="checkbox" disabled={isLoading} checked={rememberEmail} onChange={event => {
            setRememberEmail(event.target.checked);
            if (!event.target.checked) {
              setSavedEmail("");
              try { localStorage.removeItem(rememberedEmailKey); } catch { /* Storage is optional. */ }
            }
          }} />Remember my email on this device</label>
          {error && <p role="alert">{error}</p>}
          <button className="btn btn--primary btn--lg btn--block" type="submit" disabled={isLoading || checkingSession}><span aria-live="polite">{submitLabel}</span>{!isLoading && !checkingSession && <ArrowRightIcon aria-hidden="true" />}</button>
        </form>
        <div className="signin-form-foot">
          <details className="signin-help">
            <summary>Need help signing in?</summary>
            <p>If you need access or have forgotten your password, contact your workspace administrator.</p>
          </details>
          <footer>Demo environment · Use sample data only</footer>
        </div>
      </div>
    </section>
    <section className="signin-story" aria-label="About AIAE Lead Management">
      <header><Brand /><span className="signin-fullname">AI-first Agentic Engineering</span></header>
      <div className="signin-content">
        <h2>Turn business needs into tested lead-management apps.</h2>
        <p className="signin-intro">Describe how your advisers follow up with leads. AIAE drafts the screens and tests for your team to review.</p>
        <Workflow />
      </div>
    </section>
  </main>;
}

export default SignIn;
