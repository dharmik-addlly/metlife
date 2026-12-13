<!-- Purpose: Checks that the current verification suite genuinely covers its assigned acceptance cases. -->

# Review executable acceptance semantics

Review only the current verification suite against the selected original cases and
approved requirements. Superseded examples are not the current candidate. Use the
selected runtime's framework semantics; do not assume a language, framework or domain.
A valid test exposing an application defect is correct QA, not a reason to weaken it.

First check independence: every file must be test-only support or acceptance code.
Reject any application implementation, UI, application manifest, application README,
or developer test delivered inside this suite, even if another case requires their
existence or execution. Those belong to the future AIAE_PROJECT_DIR candidate. Tests
must invoke that candidate, never a subject implementation supplied by verification.
In particular, a runnable-source case executes the candidate's developer-test command;
it does not author that source or those developer tests for the application builder.

platform_cases are pending controller-executed operational cases, permitted only for
the runtime's explicitly provisioned controller capabilities, including Git or
handover where offered. Review their precise
expected results against the capability; reject deferral of application behavior.
They require real subsequent delivery evidence, not native test bodies or fake Git calls.

Audit every mapped test body and every expected-result clause. Identify the exact
assertion and a plausible broken implementation it rejects. Reject tautologies,
source/file-existence checks used as behavior proof, guessed implementation internals,
synthetic stand-ins, missing side effects and tests at the wrong boundary. Preserve
exact original TC and requirement ownership and the agreed public interface.
Case metadata preserves TC/REQ ownership; do not invent a requirement to put those
identifiers or the full baseline description in executable test titles.

Apply relevant checks only: CLI/library return/error contracts; UI labels, keyboard,
required viewports and real response/event barriers; persistence after restart and
retrieval; permissions as actual permission state; cryptography through independently
checked results; concurrency through overlapping operations. A waiting control already
present is not asynchronous state-transition proof.
When a baseline step opens a browser route and expects visible access-denied
feedback, verify the test signs in as the specified actor, opens that actual route
in the same browser session and asserts the visible error. A protected API
response alone leaves the approved browser result unverified.
For a named row or card with a required visual badge, prove that exact record
displays the required badge or state in the requested view. Aggregate counts
belong to the cases that explicitly check aggregate metrics.
For an approved responsive case, inspect assertions about actual rendered geometry,
accessibility or operability at the specified widths. Setting a viewport or saving a
screenshot alone leaves the responsive outcome unverified.

For a transition case, locate the setup that establishes its starting state,
the operation that triggers the change and the observation on the same record.
Compare the setup with the approved fixture. Verify that each required action
succeeded on that record, with the required elapsed time and distinct effects.
A loop count or a fixture identifier alone cannot establish a business history.
For a role-denial case, require a successful login as the intended role before
the protected operation and check its authorization result.

Compare shared fixture assumptions across cases and approved requirements. If
an open policy value is explicitly injected only by an isolated test according to
the public contract, evaluate the approved behavior at that fixture boundary.
Trace required accounts from the actual per-test startup state. Reject assumed
passwords or roles, ignored setup errors, and any privileged setup request
without a real authorized session. For a timing preference, require the test to
set the named user's preference and confirm the exact event is absent before
the boundary and present after crossing it on the same task and recipient.
Reject changing the deadline in place of crossing the configured threshold,
or treating assignment, generic notification text or status change as proof.
When the original scenario requires a scheduled or time-triggered event, establish
that the effect exists after the boundary before opening another view or invoking a
separate operation that could create it. Use the approved storage or observation
boundary when available.
Test exact policy values only when approved. A legacy application may carry a
provisional configurable value for an open decision. Its presence in the contract
alone does not invalidate a test that injects its own value and checks the approved
behavior. Flag tests that depend on or assert an unapproved deployment value.
Python modules collected by the configured test runner do not require a file
execute bit. If
business time is explicitly independent of authentication time, reject any test
that advances a business-clock endpoint and expects a real active login session
to become unauthorized. An auth-expiry test needs a successful real-session
positive control, then actual elapsed TTL or a separate documented auth-time seam.
Reject forged expired JWT tests when identity, required claims or matching active
session state are unverified: a 401 for missing session is not expiry proof.

Negative checks need valid positive controls and independently isolated faults. A
malformed signed message cannot prove claim validation when its signature is invalid.
For persisted revocable sessions, distinguish signed-token validity from active-session
lookup, including absent and revoked records. For credential validation failures, check
that public errors and captured logs do not expose submitted secrets. Apply these only
where the approved contract includes credentials or revocable sessions.
For a permission denial, check that the same enrolled actor can first perform an
allowed operation. An unknown account or expired login exercises authentication.
Build malformed semantic inputs using valid transport bytes and prove the request or
invocation executed. A fixture exception before application execution proves nothing.
Assert rejected writes preserve state and valid input still succeeds.

For resilience, recovery and cleanup cases, require evidence that the actual feature
works before the fault and that its specified state/result is recovered afterward.
For approved AI or infrastructure constraints, verify the assertion observes the
application boundary and the resulting state or effect. For a latency target,
check that samples use the approved workload and timing boundary. For an AI quality
target, check the approved labeled cases and independently expected outcomes.
An HTTP 200 response and arbitrary nonempty text cannot prove a streaming protocol.
For SSE, require text/event-stream, complete valid event frames and a payload tied to
a real business transition; assert post-overflow delivery and observable subscriber
cleanup using a documented test seam. JSON null or a generic HTML fallback must fail.
For crash recovery, normal lifespan shutdown/restart is not abrupt process death.
Require an in-flight durable claim, abrupt termination, restart with the same state,
and exactly-once eventual outcome. Manual dispatch cannot prove automatic processing.
For each assigned native case, require a separate coverage entry with actual test
assertions in candidate_quote, not metadata. For controller-deferred cases, review
the mapping without requiring native test code.

Follow the actual test framework's fixture, process/thread and instrumentation rules.
Do not invent caching or isolation behavior without source evidence. Required missing
artifacts fail rather than skip. No tests may fabricate reporters, suppress failures
or replace the behavior being verified. State any untested clauses concretely.
