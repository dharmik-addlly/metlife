# Clarification and Context Package performance

28 December 2026 · Backend · Gemini 4 Hydrogen

The biggest observed saving came from avoiding review retries. The clearest
remaining cost is reading the evidence independently for coverage and for
permissions. The trials support retaining both reviews. They do not establish
production latency or an accuracy rate across domains.

## Historical Lead Management run

Read-only local execution records for system `c17c8967-797a-45d2-b301-953e862e4d57`
show the following sequence on clarification-v17 and context-package-v24.
Times are elapsed seconds. Token columns are provider input and visible output.
The historical rows do not give a separate reasoning total.

| Operation | Time | Input | Output | Observation |
|---|---:|---:|---:|---|
| First clarification pass | 9.32 | 13,809 | 22 | No owner questions |
| Independent empty-result check | 6.58 | 14,013 | 22 | Same evidence reviewed again |
| First Context draft | 35.58 | 15,047 | 3,680 | Package blocked, then a clarification step with zero reported model tokens |
| Subsequent draft | 25.98 | 15,343 | 5,136 | New execution after the interruption |
| Longer review | 71.42 | 23,812 | 7,005 | Critical path |
| Concurrent review | 23.45 | 14,417 | 697 | Overlapped the longer review |

The completed package execution measured 97.55 seconds with 53,572 input and
12,838 output tokens. The first blocked draft is separate. The two concurrent
reviews share wall time. Stage totals and individual call records describe
the same work and must not be added together. The old run does not measure
the newest code.

## Controlled live checks

Compared a snapshot taken before these edits with the updated implementation
on three synthetic inputs. Each input ran three times on each version using
the same source and question IDs for each pair. The provider reported prompt,
visible output, thought and total tokens. Counts below are rounded means per
attempt, including unsuccessful attempts and all repairs. Mean latency covers
successful attempts only. The one unsuccessful attempt has no recorded
end-to-end duration.

| Scenario | Version | Success | Input | Output | Reasoning | Total | Mean seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| Fully specified unit converter | Before | 3/3 | 5,728 | 57 | 967 | 6,752 | 9.71 |
| Fully specified unit converter | Updated | 3/3 | 4,165 | 54 | 798 | 5,017 | 8.84 |
| Retention follow-up | Before | 3/3 | 2,627 | 335 | 725 | 3,687 | 7.85 |
| Retention follow-up | Updated | 3/3 | 2,345 | 213 | 724 | 3,282 | 6.82 |
| Refund policy package | Before | 2/3 | 16,889 | 2,231 | 7,639 | 26,758 | 37.73 |
| Refund policy package | Updated | 3/3 | 8,703 | 1,416 | 4,217 | 14,335 | 22.24 |

Each clarification trial ran in isolation. The converter required an initial
call and an independent empty-result review. Both returned zero questions.
The follow-up call accepted 30 days for file retention and left only the
Japanese reply about deletion logs unresolved.

The package benchmark ran the real draft, rendering, coverage, permission and
repair functions in memory, concurrently with an unrelated synthetic
clarification. It excludes uploads, queueing, database writes, user wait time
and approval. Every final trial retained the manager's read restriction and
approval prohibition, the auditor's assignment and independent check, the
governing rule ID, and the two acceptance IDs under a Japanese heading.

| Package trial | Before calls | Before total tokens | Before seconds | Updated calls | Updated total tokens | Updated seconds |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 5 | 24,935 | Failed citation validation | 3 | 14,424 | 20.15 |
| 2 | 3 | 18,362 | 20.94 | 3 | 14,192 | 23.18 |
| 3 | 6 | 36,978 | 54.52 | 3 | 14,389 | 23.39 |

Package calls fell from 14 to 9. Average total tokens per attempt fell 46.4%.
Completed-run mean latency fell 41.1%. The size of the improvement depends on
whether the older path needed repair. In the pair where both versions completed
in three calls, tokens fell 22.7% and elapsed time increased 2.24 seconds.
Across all trials first drafting averaged 9.17 seconds before and 10.73 seconds
after. First coverage review averaged 14.09 and 11.08 seconds respectively.
Three trials cannot support a reliable tail-latency estimate.

## Changes and safeguards

| Cost or failure mode | Updated behavior |
|---|---|
| Conversation and decision history contain the same exchange | Send a complete, exact ID-linked question and answer once. Keep corrections and ambiguous exchanges. |
| Empty or follow-up checks repeat initial instructions | Give each pass its own instructions. Retain the shared evidence rules, source content and mandatory decisions. |
| Repeated document excerpts | Extract each identical excerpt once per document and retain original positions. Reuse verified evidence between stages. Keep conflicting claims and distinct identifiers. |
| Permission text and structured fields repeat | Coverage reads the canonical statement. Permission review reads the structured grant with a compact source map. Both can inspect conflicting prose. |
| A labelled permission loses its rule during review | Store the rule ID on the grant and verify that a cited document contains its source inventory entry. A grant alone cannot satisfy a test case. |
| One rejected proof causes broad regeneration | Correct rejected verdicts, statement citations or inventory quotes in place. Recheck the full result and use broader review when ownership cannot be verified. |
| A draft lacks mandatory IDs | Catch the missing trace before paying for a parallel permission review. |

In the offline repeated-document stress test, 31 chunks contained only three
distinct excerpts. The two stages together went from 33 simulated calls to
three. The measured request text fell from 204,901 to 16,521 UTF-8 bytes.
This test deliberately repeats material. Byte counts are separate from model
token measurements.

The model judges intent, ambiguity, business scope and authority. The backend
enforces identity, authorization, exact quotes, schema checks, retry bounds and
approval. A genuine gap still requires an authorized decision. A permanently
invalid or unsupported response must stop safely.

## Remaining performance work

1. Replay representative large and small projects with independent scoring of
   missed questions, unsupported grants, lost conditions and incorrect decisions.
   Track failures and cost per accepted package alongside stage latency.
2. Separate the first draft, first review, retries, cached reads and blocked
   drafts in ongoing measurements. Compare like-sized documents and collect
   enough runs for meaningful P90 and P95 results.
3. Evaluate smaller review inputs only against a corpus with cross-document
   exceptions. Retain the full evidence path whenever a decision could depend
   on a clause beyond the selected excerpts.
