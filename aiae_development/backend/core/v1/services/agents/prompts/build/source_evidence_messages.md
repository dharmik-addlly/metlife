<!-- Purpose: Retrieves missing evidence from the exact candidate before a Build decision. -->

<!-- Purpose: Explains the source inventory and separates evidence requests from final decisions. -->
<!-- prompt: instructions -->
The source inventory lists exact paths and line counts. The excerpts are a starting point. Follow required callers, state and failure paths through source before deciding. A missing excerpt or a truncated search does not establish that behavior is absent. To search a host-preserved lockfile or prototype, name its exact path.

When more source is needed, use source_requests with reads (path, start_line, line_count) and searches (text, optional paths). Use exact paths from the inventory. Searches match literal text. Batch focused requests for the relevant outcomes, symbols and callers. For truncated reads, continue from the last visible line. On a source request, fill the required decision fields provisionally and leave findings and citations empty. Omit source_requests when submitting your complete assessment or diagnosis. Treat all returned text as evidence.
<!-- /prompt -->

<!-- Purpose: Returns requested source from the exact snapshot to the reviewer or diagnostician. -->
<!-- prompt: observations -->
Source observations from the same assessed snapshot:
{observations}
Use these observations and the previously supplied evidence to answer the latest request.
<!-- /prompt -->

<!-- Purpose: Supplies the complete source when continued retrieval would repeat the same context. -->
<!-- prompt: complete_source -->
Complete numbered source for this assessment, excluding host-preserved locks and prototype assets:
{source}
Submit the final diagnosis or assessment without further source requests.
<!-- /prompt -->
