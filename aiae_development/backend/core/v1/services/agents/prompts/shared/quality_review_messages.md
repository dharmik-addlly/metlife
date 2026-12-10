<!-- Purpose: Assembles candidate evidence, explicit coverage subjects, and corrective requests for the shared reviewer. -->

# Quality review prompts

## Prompt

<!-- Purpose: Adds artifact-specific mandatory checks to the shared reviewer instructions. -->
<!-- prompt: prompt -->


Additional mandatory coverage review:
{focus}
<!-- /prompt -->

## Review this candidate against the evidence and

<!-- Purpose: Supplies the generation contract against which the current candidate is reviewed. -->
<!-- prompt: review_this_candidate_against_the_evidence_and -->
Review this candidate against the evidence and this generation contract:
{request_system_instruction}
<!-- /prompt -->

## Review against evidence

<!-- Purpose: Starts a review whose artifact-specific instructions are already in the reviewer prompt. -->
<!-- prompt: review_candidate_against_evidence -->
Review the current candidate against the supplied evidence.
<!-- /prompt -->

<!-- Purpose: Lets the reviewer verify corrections while keeping previous findings separate from source evidence. -->
<!-- prompt: previous_findings -->
Earlier checks raised the following findings. Verify whether each still applies to this candidate using the original evidence. A finding may already be fixed.
{findings}
<!-- /prompt -->

## For each subject independently judge whether its

<!-- Purpose: Requests one evidence verdict per named subject based on its status, responsibility, or connection. -->
<!-- prompt: for_each_subject_independently_judge_whether_its -->
For each subject, independently judge whether its citations support the claim as stated. Return exactly one coverage entry with the subject ID followed by a space in evidence. Use the subject ID as candidate_location and focus the explanation on the citations and claim. Leave candidate_quote null for these subjects. Coverage subjects: {ensure_ascii_false}
<!-- /prompt -->

## Provide a distinct coverage evidence entry for

<!-- Purpose: Requires separate coverage entries that retain each item's prerequisites and outcomes. -->
<!-- prompt: provide_a_distinct_coverage_evidence_entry_for -->
Provide a distinct coverage.evidence entry for every ID below, prefixed by its ID. Check all required prerequisites and outcomes for each item; do not replace them with category summaries. Required coverage IDs: {sorted_required_ids}
<!-- /prompt -->

## Optional detail when

<!-- Purpose: Requires verbatim candidate quotes for covered items outside the named coverage subjects. -->
<!-- prompt: optional_detail_when -->
Every covered item outside the listed coverage subjects needs candidate_quote copied verbatim from candidate field text.<!-- aiae:space -->
<!-- /prompt -->

## Correct the review not the candidate

<!-- Purpose: Corrects invalid reviewer output while preserving the artifact and its evidence. -->
<!-- prompt: repair_review_schema -->
Return the complete review of the same candidate. Correct these response fields against the supplied schema: {issues}. Include coverage, decision_checks and findings. Keep the evidence and citation requirements from the original request.
<!-- /prompt -->

<!-- Purpose: Repairs the review findings without editing the candidate or fabricating supporting quotes. -->
<!-- prompt: correct_the_review_not_the_candidate -->
Correct the REVIEW, not the candidate. {optional_detail}Do not invent a supporting quote or use the source requirement as candidate text. Mark missing operations as missing; a generic screen/category does not implement its operations. Invalid covered evidence items: {dumps_invalid}. Explicit source need IDs omitted from coverage.evidence: {dumps_missing_review_ids}. Prefix each applicable evidence field with the original need ID before its quoted clause; IDs in explanations or candidate quotations do not supply that evidence link.
<!-- /prompt -->

<!-- Purpose: Binds covered quotes to their exact structured candidate location. -->
<!-- prompt: candidate_locations -->
For a covered item, use the assigned citation format when supplied. Otherwise
set candidate_location to an exact JSON pointer into the candidate, or a unique
case, scenario or requirement ID. Quote text from that location. For missing
items, name the expected location and leave candidate_quote null.
<!-- /prompt -->

<!-- Purpose: Requests one independently verifiable Context statement per covered item. -->
<!-- prompt: context_candidate_locations -->
For each covered item, copy a distinctive, contiguous quote from one statement's
text. In candidate_location give its section heading or JSON pointer, for example
/sections/0/statements/1/text. If the same text appears more than once, use the
pointer to the specific statement. Split coverage when separate statements are
needed. For missing items give the expected location and leave the quote null.
<!-- /prompt -->
