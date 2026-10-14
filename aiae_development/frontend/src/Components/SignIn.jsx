import { ShieldCheckIcon } from "@heroicons/react/24/outline";
import { useNavigate } from "react-router-dom";
import metlifeLogo from "../assets/metlife-logo.svg";

const steps = [
  {
    n: 1,
    title: "Describe your system",
    body: "Upload what you already have: briefs, BRDs, transcripts and data sources.",
    art: (
      <>
        <rect
          x="10"
          y="8"
          width="26"
          height="32"
          rx="3"
          className="fill-[rgba(255,255,255,0.92)]"
        />
        <rect
          x="15"
          y="15"
          width="16"
          height="2.5"
          rx="1.2"
          className="fill-[#7FB0EF]"
        />
        <rect
          x="15"
          y="21"
          width="12"
          height="2.5"
          rx="1.2"
          className="fill-[#7FB0EF]"
        />
        <rect
          x="15"
          y="27"
          width="14"
          height="2.5"
          rx="1.2"
          className="fill-[#7FB0EF]"
        />
        <path
          d="M42 30v-12m-5 5 5-5 5 5"
          className="fill-none stroke-[#A4CE4E] stroke-[2.5] stroke-linecap-round stroke-linejoin-round"
        />
      </>
    ),
  },
  {
    n: 2,
    title: "AI agents analyse, design and build",
    body: "AIAE confirms what it understood, asks what is missing and designs the system.",
    art: (
      <>
        <circle
          cx="24"
          cy="24"
          r="13"
          className="fill-[rgba(255,255,255,0.92)]"
        />
        <path
          d="M24 15q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9z"
          className="fill-[#7C66E8]"
        />
        <circle cx="44" cy="12" r="3" className="fill-[#D6CBFB]" />
        <circle cx="46" cy="34" r="2.5" className="fill-[#D6CBFB]" />
      </>
    ),
  },
  {
    n: 3,
    title: "You approve and monitor",
    body: "A named MetLife person approves the required gates before work proceeds.",
    art: (
      <>
        <rect
          x="8"
          y="10"
          width="40"
          height="28"
          rx="4"
          className="fill-[rgba(255,255,255,0.92)]"
        />
        <path
          d="m18 24 6 6 12-12"
          className="fill-none stroke-[#177F43] stroke-[3] stroke-linecap-round stroke-linejoin-round"
        />
      </>
    ),
  },
];

const EntraIcon = () => (
  <svg
    viewBox="0 0 24 24"
    aria-hidden="true"
    focusable="false"
    className="h-[18px] w-[18px] shrink-0 rounded-[3px] bg-white p-px"
  >
    <path fill="#7FC1EA" d="M12 2 3 13.2l9 5.3z" />
    <path fill="#0090DA" d="M12 2v16.5l9-5.3z" />
    <path fill="#0061A0" d="M3 13.2 12 22l9-8.8-9 5.3z" />
  </svg>
);

const brandTone = {
  dark: {
    name: "text-white",
    rule: "bg-[rgb(255_255_255/0.35)]",
    product: "text-white/90",
  },
  light: { name: "text-ink", rule: "bg-line-strong", product: "text-ink-2" },
};

const BrandHeader = ({ tone = "dark" }) => {
  const t = brandTone[tone];
  return (
    <div className="flex items-center gap-3 text-sm">
      <img
        src={metlifeLogo}
        alt=""
        aria-hidden="true"
        className="h-7 w-[26px] shrink-0"
      />
      <span className={`text-base font-semibold ${t.name}`}>MetLife</span>
      <span aria-hidden="true" className={`h-[18px] w-px ${t.rule}`} />
      <span className={`font-medium ${t.product}`}>AIAE Lead Nurturing</span>
    </div>
  );
};

function SignIn() {
  const navigate = useNavigate();

  const handleSignIn = () => navigate("/systems");

  return (
    <>
      <div className="bg-surface px-6 py-5 min-[1100px]:hidden">
        <div className="mx-auto w-full max-w-[400px]">
          <BrandHeader tone="light" />
        </div>
      </div>

      <div className="grid grid-cols-1 min-[1100px]:min-h-screen min-[1100px]:grid-cols-[minmax(0,55fr)_minmax(440px,45fr)]">
        <section
          aria-label="About AIAE Lead Nurturing"
          className="relative order-2 flex flex-col gap-6 overflow-hidden px-8 py-10 text-white md:px-12 md:py-10 min-[1100px]:order-1"
          style={{
            background:
              "radial-gradient(120% 90% at 100% 0%, rgba(0,144,218,.55) 0%, rgba(0,144,218,0) 60%), linear-gradient(160deg, #0A2240 0%, #083A72 55%, #0B57AE 100%)",
          }}
        >
          <span
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-40 -right-30 h-[480px] w-[480px] rounded-full border border-white/8 shadow-[0_0_0_60px_rgba(255,255,255,0.025),0_0_0_120px_rgba(255,255,255,0.02)]"
          />

          <div className="relative z-10 hidden min-[1100px]:block">
            <BrandHeader tone="dark" />
          </div>

          <div className="relative z-10 flex max-w-[620px] flex-1 flex-col justify-center gap-6">
            <h2 className="text-2xl font-semibold leading-8 tracking-[-0.01em] text-white lg:text-[32px] lg:leading-10">
              Design, deliver, and monitor lead nurturing systems with AI
              assistance and human approval.
            </h2>

            <p className="text-base leading-6 text-white/82">
              Turn the documents you already have into a tested lead nurturing
              system. AI agents do the groundwork; named MetLife people approve
              key delivery gates.
            </p>

            <ol className="mt-2 flex list-none flex-col gap-3 p-0">
              {steps.map((step, i) => (
                <li
                  key={step.n}
                  style={{ animationDelay: `${i * 120 + 100}ms` }}
                  className="flex animate-[p-index-in_420ms_cubic-bezier(0,0,0,1)_both] items-center gap-4 rounded-[10px] border border-white/15 bg-white/[0.07] px-4 py-3 motion-reduce:animate-none"
                >
                  <span className="grid h-[52px] w-16 shrink-0 place-items-center rounded-md bg-white/10">
                    <svg
                      viewBox="0 0 56 48"
                      width="56"
                      height="48"
                      aria-hidden="true"
                      focusable="false"
                    >
                      {step.art}
                    </svg>
                  </span>

                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-xs leading-4 font-medium text-blue-300">
                      Step {step.n}
                    </span>
                    <span className="text-base leading-6 font-semibold text-white">
                      {step.title}
                    </span>
                    <span className="text-[13px] leading-5 text-white/75">
                      {step.body}
                    </span>
                  </span>
                </li>
              ))}
            </ol>
          </div>

          <p className="relative z-10 text-xs leading-4 text-white/60">
            Internal tool · authorised MetLife personnel only.
          </p>
        </section>

        <section className="order-1 flex flex-col items-center justify-center gap-6 bg-surface px-6 py-10 min-[1100px]:order-2">
          <div className="flex w-full max-w-[400px] flex-col gap-4">
            <div className="hidden min-[1100px]:block">
              <img src={metlifeLogo} alt="MetLife" className="h-9 w-[34px]" />
            </div>

            <h1 className="text-[28px] leading-9 font-semibold tracking-[-0.01em] text-ink">
              Sign in to AIAE Lead Nurturing
            </h1>

            <p className="-mt-2 text-sm leading-[22px] text-ink-2">
              Create, change and monitor lead nurturing systems for PNB MetLife
              India.
            </p>

            <div className="mt-2 flex flex-col gap-3">
              <button
                type="button"
                onClick={handleSignIn}
                autoFocus
                className="btn btn--primary btn--lg btn--block"
              >
                <EntraIcon />
                <span className="truncate">Sign in with Microsoft SSO</span>
              </button>

              <button
                type="button"
                onClick={handleSignIn}
                className="btn btn--secondary btn--lg btn--block"
              >
                <span className="truncate">Use another account</span>
              </button>
            </div>

            <p className="flex items-start gap-2 text-[13px] leading-5 text-ink-2">
              <ShieldCheckIcon
                className="mt-[3px] h-3.5 w-3.5 shrink-0 text-success-700"
                aria-hidden="true"
                strokeWidth={1.8}
              />
              <span>
                Access is restricted to MetLife employees in PNB MetLife India.
                Sign-in is handled by Microsoft Entra ID.
              </span>
            </p>

            <p className="block border-t border-line pt-3 text-[13px] leading-5 text-ink-2">
              Need access?{" "}
              <button type="button" className="link-btn">
                View access guidance
              </button>
            </p>
          </div>

          <footer className="flex flex-wrap justify-center gap-2 text-xs text-ink-3">
            <span>AIAE · AI-first Adaptive Engineering</span>
            <span aria-hidden="true">·</span>
            <span>MetLife internal</span>
          </footer>
        </section>
      </div>
    </>
  );
}

export default SignIn;