/* AIAE Lead Management — data/agents.js. Owner: package A1.
 * Blueprint agents by lifecycle stage (domain workflowStages). Agent names appear only on progress cards
 * ("Architecture agent"); in chat AIAE speaks as one persona. AIAE.agentsForStage(stageKey) lists them. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  function a(id, name, stages, does) { return { id: id, name: name, label: name + ' agent', stages: stages, does: does }; }

  var list = [
    a('intake', 'Request intake', ['setup'], 'Checks the request and the starting documents.'),
    a('understanding', 'Intake & Understanding', ['context'], 'Reads your files, picks out facts with their sources, and finds gaps and conflicts.'),
    a('discovery', 'Discovery', ['context', 'requirements'], 'Asks follow-up questions one at a time and drafts requirements with checks.'),
    a('data-mapping', 'Data Mapping & Feasibility', ['requirements', 'data'], 'Maps fields across your sources and flags what is missing or inconsistent.'),
    a('prototype', 'HTML Prototype', ['design'], 'Builds clickable sample screens to try before anything is built.'),
    a('architecture', 'Architecture', ['design'], 'Draws the parts of the system and how they talk to each other.'),
    a('schema', 'Database / Schema Design', ['design', 'data'], 'Designs how lead, consent and handoff records are stored.'),
    a('arch-review', 'Architecture Review', ['design'], 'Checks that the prototype, architecture and database design agree.'),
    a('security-review', 'Security Review', ['design', 'build'], 'Checks designs and code for security problems.'),
    a('planning', 'Planning', ['plan'], 'Turns the approved design into an ordered, versioned build plan.'),
    a('traceability', 'Change Impact & Traceability', ['plan'], 'Links every plan item and test back to a requirement.'),
    a('test-design', 'Test Design', ['plan'], 'Writes the test scenarios that prove each requirement.'),
    a('coding', 'Coding', ['build'], 'Writes the code on its own branch, one capability at a time.'),
    a('frontend', 'Frontend', ['build'], 'Builds the screens.'),
    a('backend', 'Backend / API', ['build'], 'Builds the services and connections.'),
    a('integration', 'Data / Integration', ['build'], 'Connects lead sources, Adobe Campaign and the handoff destination.'),
    a('ai', 'AI / LLM', ['build'], 'Builds the AI-assisted steps through approved models (MetIQ).'),
    a('devops', 'DevOps', ['build'], 'Prepares the build pipeline and sandbox templates.'),
    a('code-review', 'Code Review', ['build'], 'Checks every task against the approved requirements before it merges.'),
    a('vuln-review', 'Vulnerability Review', ['build'], 'Scans code and packages for known vulnerabilities.'),
    a('quality', 'Code Quality', ['build'], 'Checks readability and maintainability.'),
    a('correctness', 'Correctness Review', ['build'], 'Checks the code does what the requirements say.'),
    a('dependency', 'Dependency Review', ['build'], 'Checks third-party packages and licences.'),
    a('iac-review', 'IaC Review', ['build'], 'Reviews infrastructure templates (agents never create infrastructure).'),
    a('sandbox', 'Sandbox Environment', ['build', 'test', 'uat'], 'Creates and removes isolated sandboxes with sample data only.'),
    a('testing', 'Testing & Evidence', ['test'], 'Runs the scenarios and saves evidence for the exact version tested.'),
    a('documentation', 'Documentation', ['build', 'uat', 'golive'], 'Writes hand-over notes and release records.'),
    a('tech-monitoring', 'Technical Monitoring', ['monitor'], 'Watches technical health and proposes fixes.'),
    a('business-performance', 'Business Performance', ['monitor'], 'Compares campaign results with the baseline and proposes improvements with evidence.')
  ];
  var map = {};
  list.forEach(function (x) { map[x.id] = x; });
  AIAE.defineAgents(map);
})();
