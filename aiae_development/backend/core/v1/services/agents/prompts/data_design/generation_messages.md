<!-- Purpose: Requests Data Design artifacts and carries source coverage and reference corrections into retries. -->

# Generation prompts

## Optional detail when

<!-- Purpose: Preserves exact reviewed field names and keeps separately named source systems distinct. -->
<!-- prompt: optional_detail_when -->
 Preserve every exact field name in the reviewed inventory. Recheck approved context and requirements for separately named systems and keep them distinct.<!-- aiae:space -->
<!-- /prompt -->

## Create the governed

<!-- Purpose: Requests a complete structured Data Design artifact using supplied project evidence. -->
<!-- prompt: create_the_governed -->
Create the governed {progress_name}. Use only supplied evidence and return the complete response schema.{optional_detail}
<!-- /prompt -->

## The previous candidate had invalid or incomplete

<!-- Purpose: Requests a complete replacement after invalid or incomplete references. -->
<!-- prompt: the_previous_candidate_had_invalid_or_incomplete -->
The previous candidate had invalid or incomplete references. Return a complete corrected replacement.{correction}
<!-- /prompt -->
