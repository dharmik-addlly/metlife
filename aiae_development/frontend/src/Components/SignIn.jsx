import { useEffect, useState } from "react";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { useDispatch, useSelector } from "react-redux";
import { useLocation, useNavigate } from "react-router-dom";
import metlifeLogo from "../assets/metlife-logo.svg";
import { baseApi } from "../app/api/baseApi";
import axiosClient from "../app/api/axiosClient";
import { selectAuthStatus, setUser } from "../features/auth/authSlice";
import { getErrorMessage, unwrapApi } from "../features/auth/authUtils";

const steps = [
  { title: "Describe what you need", body: "Bring your requirements and workflows." },
  { title: "Let AI do the groundwork", body: "Design, build and check your application." },
  { title: "Review and hand over", body: "Your team approves the work at each stage." },
];

function BrandHeader() {
  return (
    <div className="flex flex-wrap items-center gap-3 sm:gap-4">
      <div className="flex items-center gap-3">
        <img src={metlifeLogo} alt="" aria-hidden="true" className="h-8 w-7 shrink-0" />
        <span className="text-xl font-semibold text-white">MetLife</span>
      </div>
      <span aria-hidden="true" className="h-5 w-px bg-white/20" />
      <span className="text-[13px] text-[#c3d5eb]">AIAE Lead Management</span>
    </div>
  );
}

function SignIn() {
  const navigate = useNavigate();
  const location = useLocation();
  const dispatch = useDispatch();
  const authStatus = useSelector(selectAuthStatus);
  const [isLoading, setIsLoading] = useState(false);
  const [email, setEmail] = useState("");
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
      dispatch(baseApi.util.resetApiState());
      dispatch(setUser(unwrapApi(data).principal));
      setPassword("");
    } catch (err) {
      setError(getErrorMessage({ data: err.response?.data }, "Unable to sign in. Try again."));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <main className="grid min-h-dvh grid-cols-1 min-[1000px]:grid-cols-[48fr_52fr]" style={{ fontFamily: "inherit" }}>
      <header className="bg-[#10233f] px-6 py-6 min-[1000px]:hidden">
        <BrandHeader />
      </header>

      <section
        aria-label="About AIAE Lead Management"
        className="order-2 flex flex-col justify-between gap-12 px-6 py-10 text-white sm:px-12 min-[1000px]:order-1 min-[1000px]:px-[clamp(40px,4.3vw,76px)] min-[1000px]:py-10"
        style={{ background: "radial-gradient(ellipse at 100% 0%, #183a59 0%, #10233f 60%, #10213c 100%)" }}
      >
        <div className="hidden min-[1000px]:block"><BrandHeader /></div>

        <div className="mx-auto w-full max-w-[640px] min-[1000px]:mx-0 min-[1000px]:py-8">
          <p className="mb-6 text-[11px] font-semibold tracking-[0.16em] text-[#a4ce4e] uppercase">AI-first Agentic Engineering</p>
          <h2 className="text-[34px] font-semibold leading-[1.15] tracking-[-0.035em] sm:text-[44px] xl:text-[48px]">
            From requirements
            <span className="block text-[#a8d9ef]">to ready for review.</span>
          </h2>
          <p className="mt-6 max-w-[370px] text-[15px] leading-[27px] text-[#bdcfe5]">
            Create lead-management applications with AI assistance and human oversight.
          </p>

          <ol className="mt-11 list-none p-0">
            {steps.map((step, index) => (
              <li key={step.title} className="relative flex min-h-[76px] items-start gap-[18px] last:min-h-0">
                {index < steps.length - 1 && (
                  <span aria-hidden="true" className="absolute left-[17px] top-[40px] bottom-[8px] w-px bg-white/15" />
                )}
                <span className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/25 text-[11px] font-medium text-[#c3dff4]">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <div className="pt-0.5 pb-5 last:pb-0">
                  <h3 className="text-[15px] leading-5 font-medium text-white">{step.title}</h3>
                  <p className="mt-1.5 text-[13px] leading-5 text-[#b5cbe2]">{step.body}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>

        <footer className="flex flex-wrap items-center gap-2.5 text-[11px] text-[#a8bfd9]">
          <span>Demo environment</span><span aria-hidden="true">·</span><span>Sample data only</span>
        </footer>
      </section>

      <section aria-labelledby="signin-title" className="order-1 flex items-center justify-center bg-white px-6 py-14 sm:px-10 min-[1000px]:order-2">
        <div className="w-full max-w-[380px]">
          <p className="mb-3 text-[13px] font-medium text-[#526783]">AIAE Lead Management</p>
          <h1 id="signin-title" className="text-[34px] leading-[1.2] font-semibold tracking-[-0.035em] text-[#101f35]">Welcome back</h1>

          <form onSubmit={handleSignIn} className="mt-9 flex flex-col gap-6">
            <div className="flex flex-col gap-3.5">
              <label htmlFor="signin-email" className="text-[13px] font-medium text-[#101f35]">Email address</label>
              <input id="signin-email" name="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" className="h-[50px] w-full rounded-lg border border-[#c6d1e0] bg-[#f6f8fa] px-3.5 text-sm text-[#101f35] placeholder:text-[#526783] focus:border-[#2352a6] focus:outline-none focus:ring-2 focus:ring-[#2352a6]/20" />
            </div>
            <div className="flex flex-col gap-3.5">
              <label htmlFor="signin-password" className="text-[13px] font-medium text-[#101f35]">Password</label>
              <input id="signin-password" name="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter your password" className="h-[50px] w-full rounded-lg border border-[#c6d1e0] bg-[#f6f8fa] px-3.5 text-sm text-[#101f35] placeholder:text-[#526783] focus:border-[#2352a6] focus:outline-none focus:ring-2 focus:ring-[#2352a6]/20" />
            </div>
            {error ? <p role="alert" className="text-[13px] leading-5 text-[#b42318]">{error}</p> : null}
            <button type="submit" disabled={isLoading || checkingSession} className="relative flex h-[50px] w-full cursor-pointer items-center justify-center rounded-lg bg-[#2352a6] px-12 text-sm font-semibold text-white transition-colors hover:bg-[#1b438c] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2352a6] disabled:cursor-not-allowed disabled:opacity-70">
              {isLoading ? "Signing in..." : "Sign in"}
              <ArrowRightIcon aria-hidden="true" className="absolute right-5 h-5 w-5" />
            </button>
          </form>
        </div>
      </section>
    </main>
  );
}

export default SignIn;
