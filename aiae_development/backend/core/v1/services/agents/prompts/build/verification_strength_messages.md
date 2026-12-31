<!-- Purpose: Requests controlled fault experiments and packages their results for independent assessment. -->

# Verification strength prompts

## Create exactly

<!-- Purpose: Requests a fixed number of fault experiments mapped to known frozen assertion IDs. -->
<!-- prompt: create_exactly -->
Create exactly {count} experiments. expected_test_ids must use keys from this mapping and each selected case must have a real assertion for the tested behavior: {str_names}
Use the attached `mutation-source.json` and `challenge-suite.json` sources as the current source and frozen suite.
{source_json}{suite_model_dump_json}
<!-- /prompt -->

## Baseline source

<!-- Purpose: Supplies source, a proposed fault, mapped assertions, and the actual control result for review. -->
<!-- prompt: baseline_source -->
Approved mapped cases:
{approved}
Use the attached `mutation-source.json` source as the baseline source.
{source_json}Proposed mutation:
{experiment_model_dump_json}
Mapped frozen assertions:
{selected_suite_model_dump_json}
Recorded control result, not proof of equivalence:
{check_model_dump_json}
<!-- /prompt -->

## Return exactly one corrected experiment the previous

<!-- Purpose: Requests one revised experiment for the same behavior when the previous design was inconclusive or equivalent. -->
<!-- prompt: return_exactly_one_corrected_experiment_the_previous -->
{agentpromptname_build_sensitivity}
Return exactly ONE corrected experiment. Redesign only an experiment with a correctable execution or mapping issue, or one independently shown equivalent. Do not redesign away a recorded coverage gap or unknown verdict. Target the SAME original test IDs and behavioral obligation. Use anchors from the original source. Repair the fault design or mapping using actual diagnostics. Keep source/tests intact and the mutant lint/build valid.
<!-- /prompt -->

## Baseline source 2

<!-- Purpose: Supplies the previous experiment and actual negative-control result to guide a replacement. -->
<!-- prompt: baseline_source_2 -->
Use the attached `mutation-source.json` and `challenge-suite.json` sources as the baseline source and frozen suite.
{source_json}{suite_model_dump_json}Previous design:
{experiment_model_dump_json}
Actual negative-control outcome:
{check_model_dump_json}
Independent equivalence review, if available. Its absence is not evidence of equivalence:
{else_none}
<!-- /prompt -->
