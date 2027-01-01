import { useEffect, useRef, useState } from "react";
import {
  ArrowRightIcon,
  BookOpenIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  CircleStackIcon,
  DocumentTextIcon,
  EyeIcon,
  EyeSlashIcon,
  FlagIcon,
  MoonIcon,
  PauseIcon,
  PlayIcon,
  QuestionMarkCircleIcon,
  ShieldCheckIcon,
  SunIcon,
  WrenchScrewdriverIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { useDispatch, useSelector } from "react-redux";
import { useNavigate } from "react-router-dom";
import metlifeLogo from "../assets/metlife-logo.svg";
import { baseApi } from "../app/api/baseApi";
import axiosClient from "../app/api/axiosClient";
import { selectAuthStatus, setUser } from "../features/auth/authSlice";
import { getErrorMessage, unwrapApi } from "../features/auth/authUtils";
import { useTheme } from "../hooks/useTheme";

import "../assets/css/SignIn.css";

const phases = [
  {
    title: "Context & Requirements",
    icon: DocumentTextIcon,
    checkpoint: "Scope sign-off",
    description: "Upload business documents and answer questions about the work. AIAE links the evidence to requirements your team can review.",
  },
  {
    title: "Data & Solution Design",
    icon: CircleStackIcon,
    checkpoint: "Design approval",
    description: "Review where information comes from, how it moves through the application, and which systems the application needs to connect to.",
  },
  {
    title: "Test Cases & Prototype",
    icon: ShieldCheckIcon,
    checkpoint: "QA validation",
    description: "Walk through the proposed screens using synthetic data. Review the test cases alongside the behavior the screens are meant to support.",
  },
  {
    title: "Implementation & Build",
    icon: WrenchScrewdriverIcon,
    checkpoint: "Code & security gate",
    description: "Follow the approved implementation plan as AIAE builds the application and runs the checks tied to each change.",
  },
  {
    title: "Testing & Handover",
    icon: FlagIcon,
    checkpoint: "UAT & release",
    description: "Review final regression results and download the tested source, evidence, and materials for business acceptance testing.",
  },
];

const phaseDuration = 10000;
const phaseNumber = (index) => String(index + 1).padStart(2, "0");

function Workflow() {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(
    () => !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );

  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const stopOnReducedMotion = () => {
      if (preference.matches) setPlaying(false);
    };
    preference.addEventListener("change", stopOnReducedMotion);
    return () => preference.removeEventListener("change", stopOnReducedMotion);
  }, []);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(
      () => setIndex((current) => (current + 1) % phases.length),
      phaseDuration,
    );
    return () => window.clearTimeout(timer);
  }, [index, playing]);

  function select(next) {
    setPlaying(false);
    setIndex((next + phases.length) % phases.length);
  }

  const PlaybackIcon = playing ? PauseIcon : PlayIcon;
  return (
    <section
      id="signin-lifecycle"
      className="signin-workflow"
      tabIndex={-1}
      aria-labelledby="signin-workflow-title"
      onFocus={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget) && event.target.matches(":focus-visible")) {
          setPlaying(false);
        }
      }}
    >
      <div className="signin-workbar">
        <h3 id="signin-workflow-title">
          Delivery lifecycle
          <span aria-label={`Stage ${index + 1} of ${phases.length}`}>
            {phaseNumber(index)} / {String(phases.length).padStart(2, "0")}
          </span>
        </h3>
        <div className="signin-transport">
          <button type="button" aria-label="Previous stage" onClick={() => select(index - 1)}><ChevronLeftIcon /></button>
          <button type="button" aria-label="Next stage" onClick={() => select(index + 1)}><ChevronRightIcon /></button>
          <button type="button" onClick={() => setPlaying(!playing)}>
            <PlaybackIcon />{playing ? "Pause" : "Play"}
          </button>
        </div>
      </div>
      <div className="signin-progress" aria-hidden="true" style={{
        "--signin-progress-start": `${index / phases.length * 100}%`,
        "--signin-progress-end": `${(index + 1) / phases.length * 100}%`,
        "--signin-phase-duration": `${phaseDuration}ms`,
      }}>
        <div />
        {playing && <span key={index} />}
      </div>
      <ol className="signin-phases" aria-label="Lifecycle stages">
        {phases.map(({ title, checkpoint, description }, i) => (
          <li key={title} className={i === index ? "signin-current" : undefined}>
            <button
              type="button"
              aria-expanded={i === index}
              aria-controls={`signin-stage-${i}`}
              onClick={() => select(i)}
            >
              <small aria-hidden="true">{phaseNumber(i)}</small>
              <span>{title}</span>
              <span className="signin-checkpoint">{checkpoint}</span>
            </button>
            <p id={`signin-stage-${i}`} hidden={i !== index}>{description}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

const rememberedIdentifierKey = "aiae.signin.email";
function readRememberedIdentifier() {
  try {
    return localStorage.getItem(rememberedIdentifierKey) || "";
  } catch {
    return "";
  }
}

function SignInGuide({ dialogRef, topic }) {
  const walkthrough = topic === "workflow";
  const title = {
    workflow: "How AIAE works",
    help: "Sign-in help",
    password: "Reset your password",
    access: "Request workspace access",
  }[topic];
  return (
    <dialog className="signin-guide" ref={dialogRef} aria-labelledby="signin-guide-title">
      <header>
        <h2 id="signin-guide-title">{title}</h2>
        <form method="dialog">
          <button type="submit" aria-label="Close"><XMarkIcon /></button>
        </form>
      </header>
      {walkthrough ? (
        <ol className="signin-guide-list">
          {phases.map(({ title, icon: Icon, description }) => (
            <li key={title}>
              <Icon aria-hidden="true" />
              <div><h3>{title}</h3><p>{description}</p></div>
            </li>
          ))}
        </ol>
      ) : (
        <dl className="signin-guide-help">
          {topic !== "access" && (
            <div><dt>Password reset</dt><dd>Contact your workspace administrator to reset your password.</dd></div>
          )}
          {topic !== "password" && (
            <div><dt>Workspace account</dt><dd>Ask your workspace administrator to request access to AIAE.</dd></div>
          )}
        </dl>
      )}
      <footer>
        {walkthrough ? (
          <a href="#signin-lifecycle" onClick={() => dialogRef.current.close()}>Explore the lifecycle <ArrowRightIcon /></a>
        ) : (
          <form method="dialog"><button type="submit">Back to sign in</button></form>
        )}
      </footer>
    </dialog>
  );
}

function SignIn() {
  const navigate = useNavigate();
  const dispatch = useDispatch();
  const authStatus = useSelector(selectAuthStatus);
  const { isDark, toggle } = useTheme();
  const [isLoading, setIsLoading] = useState(false);
  const [identifier, setIdentifier] = useState(readRememberedIdentifier);
  const [rememberIdentifier, setRememberIdentifier] = useState(Boolean(identifier));
  const [showPassword, setShowPassword] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [guide, setGuide] = useState("workflow");
  const guideRef = useRef(null);
  const checkingSession = authStatus === "idle" || authStatus === "loading";

  useEffect(() => {
    if (authStatus === "authenticated") {
      navigate("/systems", { replace: true });
    }
  }, [authStatus, navigate]);

  async function handleSignIn(event) {
    event.preventDefault();
    if (isLoading || checkingSession) return;
    const account = identifier.trim();
    if (!account) {
      setError("Enter your workspace email or username.");
      return;
    }
    setError("");
    setIsLoading(true);
    try {
      const credentials = account.includes("@") ? { email: account } : { username: account };
      await axiosClient.post("/auth/login", { ...credentials, password });
      const { data } = await axiosClient.get("/auth/me");
      if (rememberIdentifier) {
        try { localStorage.setItem(rememberedIdentifierKey, account); } catch { /* Storage is optional. */ }
      }
      dispatch(baseApi.util.resetApiState());
      dispatch(setUser(unwrapApi(data).principal));
      setPassword("");
    } catch (err) {
      setError(err.response?.status === 401
        ? "Check your workspace email or username and password, then try again."
        : getErrorMessage({ data: err.response?.data }, "We couldn’t complete sign-in. Please try again."));
    } finally {
      setIsLoading(false);
    }
  }

  function openGuide(topic) {
    setGuide(topic);
    guideRef.current.showModal();
  }

  const submitLabel = isLoading ? "Signing in…" : checkingSession ? "Checking session…" : "Sign in";
  const VisibilityIcon = showPassword ? EyeSlashIcon : EyeIcon;
  const ThemeIcon = isDark ? SunIcon : MoonIcon;
  return (
    <div className="signin-page">
      <header className="signin-topbar">
        <div className="signin-brand">
          <img src={metlifeLogo} alt="" />
          <strong>MetLife</strong>
          <span>AIAE Lead Management</span>
        </div>
        <nav className="signin-nav" aria-label="Workspace">
          <button type="button" className="signin-guide-trigger" aria-haspopup="dialog" aria-label="How AIAE works" onClick={() => openGuide("workflow")}>
            <BookOpenIcon aria-hidden="true" /><span>How AIAE works</span>
          </button>
          <button type="button" aria-haspopup="dialog" aria-label="Sign-in help" onClick={() => openGuide("help")}>
            <QuestionMarkCircleIcon />
          </button>
          <button type="button" onClick={toggle} aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}>
            <ThemeIcon />
          </button>
        </nav>
      </header>
      <main className="signin-layout">
        <section className="signin-access" aria-labelledby="signin-title">
          <h1 id="signin-title">Sign in to AIAE</h1>
          <p className="signin-instructions">Enter your workspace credentials to access AIAE.</p>
          <form onSubmit={handleSignIn} aria-busy={isLoading}>
            <div>
              <label htmlFor="signin-identifier">Email or username</label>
              <div className="signin-input">
                <input
                  id="signin-identifier" name="username" type="text" required autoComplete="username"
                  autoCapitalize="none" spellCheck={false} maxLength={254}
                  placeholder="name@metlife.com" value={identifier} readOnly={isLoading}
                  onChange={(event) => { setIdentifier(event.target.value); setError(""); }}
                />
              </div>
            </div>
            <div>
              <div className="signin-label-row">
                <label htmlFor="signin-password">Password</label>
                <button type="button" aria-haspopup="dialog" onClick={() => openGuide("password")}>
                  Forgot password?
                </button>
              </div>
              <div className="signin-input">
                <input
                  id="signin-password" name="password" type={showPassword ? "text" : "password"}
                  required autoComplete="current-password" placeholder="Enter your password"
                  value={password} readOnly={isLoading}
                  onChange={(event) => { setPassword(event.target.value); setError(""); }}
                />
                <button type="button" aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword(!showPassword)}><VisibilityIcon /></button>
              </div>
            </div>
            <label className="signin-remember">
              <input type="checkbox" disabled={isLoading} checked={rememberIdentifier} onChange={(event) => {
                setRememberIdentifier(event.target.checked);
                if (!event.target.checked) {
                  try { localStorage.removeItem(rememberedIdentifierKey); } catch { /* Storage is optional. */ }
                }
              }} />
              Remember my email or username
            </label>
            {error && <p className="signin-error" role="alert">{error}</p>}
            <button className="signin-submit" type="submit" disabled={isLoading || checkingSession}>
              {isLoading && <span className="signin-spinner" aria-hidden="true" />}
              <span aria-live="polite">{submitLabel}</span>
            </button>
          </form>
          <div className="signin-form-foot">
            <p>Need access? <button type="button" aria-haspopup="dialog" onClick={() => openGuide("access")}>Request workspace access</button></p>
          </div>
        </section>
        <section className="signin-story" aria-labelledby="signin-story-title">
          <h2 id="signin-story-title">Application delivery workspace</h2>
          <p className="signin-intro">Turn business requirements into a reviewable, tested application candidate, with human approval at every stage.</p>
          <Workflow />
          <div className="signin-story-foot">
            <span>Human approval is recorded at every stage before a candidate advances.</span>
            <span>v2.4 · Workspace</span>
          </div>
        </section>
      </main>
      <footer className="signin-footer">
        <span>MetLife · AIAE Lead Management Workspace</span>
        <span>MetLife owns formal user acceptance testing and release.</span>
      </footer>
      <SignInGuide dialogRef={guideRef} topic={guide} />
    </div>
  );
}

export default SignIn;
