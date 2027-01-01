<!-- Purpose: Formats structured-response validation errors for a provider retry. -->

# Shared provider messages

<!-- Purpose: Correct an invalid JSON envelope without replaying rejected content. -->
<!-- prompt: retry_json -->
The previous response was invalid JSON. Return one complete JSON object
matching the requested schema. Use unique keys, finite numbers and valid
string escaping. Omit Markdown fences and surrounding prose.
<!-- /prompt -->

## Schema correction

<!-- Purpose: Names the expected response schema and the specific errors to correct. -->
<!-- prompt: schema_correction -->
Return a complete response conforming to {schema}. Correct these validation errors and preserve supported content: {issues}
<!-- /prompt -->
