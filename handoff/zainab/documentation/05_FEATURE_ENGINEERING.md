# Feature engineering methodology

Task counts, session proxies, metadata and targets have different roles. Formulas below are retained from the validated existing dictionary; no numerical definition changed during organization. Source event schemas and full per-column research profiles remain archived.

# Final FrictionMap feature dictionary

Consolidated organization edition; definitions from `handoff-schema-1.0`; custom feature rules: `custom-1.0`. This document unifies the existing research definitions without renaming incompatible measurements or merging datasets. E = Eyenalyzer participant/subtask; D = DUX observed session; C = custom task attempt. Counts measure **recorded events**, not proven frustration or physical actions.

**ML status:** E's three baseline measurements are ready for a limited supervised research baseline. D's measurements are available for separate feature analysis only: no difficulty target exists. C's measurements pass software arithmetic checks but are **not ready for human difficulty training**, because no genuine human records or labels currently exist. A feature being implemented does not establish its relationship to human difficulty.

## Seven core predictors

| Name and meaning | Calculation | Type / unit | Public availability | Custom availability and missingness | ML role |
| --- | --- | --- | --- | --- | --- |
| duration_ms: task elapsed time | E: documented task time; C: confirmed task_end elapsed timestamp, task_start=0 | Int64, milliseconds | E yes; D has observed_span_ms instead | Complete C streams; missing on incomplete/unstarted capture | E baseline; C core after human collection |
| click_count: logged click activations | E clicks; D count MouseClick; C approved primary-control click events | Int64, events | E and D | Complete C streams, zero if none | E baseline; C core; D analysis |
| keypress_count: logged keyboard presses | E keys; D KeyPressed; C keydown count including repeat/navigation/modifiers, with no key values | Int64, events | E and D | Complete C streams, zero if none | E baseline; C core; D analysis |
| unique_interacted_elements: target cardinality | D distinct hashed full hierarchy in its element stream; C distinct approved keys in click/focusin/input_change | Int64, distinct keys | D proxy; E absent | Complete C streams; fixed approved keys | C core; D analysis, different identity semantics |
| validation_error_count: explicit error episodes | Distinct (validation_cycle_id, element_key, rule) | Int64, episodes | Neither verified | C instrumentation only; zero when enabled/complete with no errors | C core only |
| submit_attempt_count: form submit intents | Paired explicit submit_attempt IDs | Int64, submissions | Neither verified | C; includes appointment Next step-form submissions and final confirmation | C core only |
| failed_submit_count: unsuccessful form submits | submit_result other than success | Int64, submissions | Neither verified | C; validation_blocked/failed are not automatically terminal task failure | C core only |

Clicks have different capture scopes across sources: C excludes decorative/background/instruction/survey clicks and label-generated duplicate activations; D uses logged MouseClick rows, and all observed ones are LEFT. The same column name does not authorize pooling populations or units of observation.

## Twelve advanced custom candidates

All count/time features use nullable Int64 except the p95, which uses nullable Float64. The initial custom X should use the seven core features, then add advanced families only through training-side grouped validation after real labels exist.

| Feature | Definition and calculation | Unit | Availability across datasets | Missing-value interpretation |
| --- | --- | --- | --- | --- |
| repeat_target_click_count | Sum max(n_key−1,0) over click targets; includes returns after leaving | Extra click events | D and C; E absent | Zero is observed no repetition; null is invalid capture |
| rapid_click_burst_count | Three consecutive same-key clicks whose last−first <=1000 ms; overlapping qualifying triples form one episode | Episodes | D and C share the tested research primitive | Zero means no qualifying episode, not no difficulty |
| field_revisit_count | Compress C field focusin keys; count return to an already visited field after another field; window refocus on same field is ignored | Returns | C only; D's element_revisit_proxy_count is distinct | Zero legitimate; null on invalid capture |
| input_change_count | Text-like controls: input only; selects/date: change only, so a single edit is not counted twice | Events | C; D has separate textinput/selection counts | No text, characters, selected values or correction content is available |
| scroll_bout_count | First sampled scroll or next sample after >250 ms begins a bout; step/visibility changes reset context | Bouts | C only; D's scroll_event_count is not a bout count | Zero when complete capture records no scroll; capture is sampled |
| scroll_direction_change_count | Sign flips in actual container scroll_top displacement; ignore changes <2 px; step resets offset/direction to zero, visibility resets direction; only visible samples count | Reversals | C; D has an unverified position-reversal proxy | Zero is possible; actual human gesture meaning still requires pilot checks |
| interaction_gap_p95_ms | Linear p95 of adjacent click/keydown/focusin/input_change/scroll gaps inside visible segments | Milliseconds, Float64 | C; D uses a different interaction filter without visibility segmentation | Missing if <2 eligible observations, or invalid capture; never fill with zero automatically |
| idle_gap_proxy_count | Number of those internal gaps strictly >5000 ms | Gaps | D and C with different stream/visibility rules | Lack of interaction can mean reading/thinking; not verified idleness |
| idle_gap_proxy_total_ms | Sum entire qualifying gaps, not just excess over 5000 | Milliseconds | D and C | Zero legitimate; excludes unobserved time before first/after last interaction |
| hidden_duration_ms | Union of hidden intervals inside the task, from initial visibility and visibility changes | Milliseconds | C only | Zero if visible throughout; missing on invalid capture |
| visible_duration_ms | duration_ms−hidden_duration_ms; do not subtract reading/idle proxies | Milliseconds | C only | Missing on invalid capture |
| page_backtrack_count | Count explicit appointment step transitions with direction=back | Transitions | C appointment only; neither public source reliably supports it | **Profile is not applicable and remains null even in a valid row**; not a zero to impute blindly |

The custom tracker samples scroll positions at roughly 100 ms with a trailing sample and a final flush. Sampling, automatic browser scrolling and page changes affect these features. An algorithmic burst, revisit or idle gap is not a difficulty label.

## Additional Eyenalyzer columns

`eyenalyzer/all_task_features.csv` preserves the 14-column research export. Only the first three core predictors enter its prepared model CSVs.

| Column | Type/unit | Meaning/calculation | Training policy |
| --- | --- | --- | --- |
| clicks_per_second | Float64, events/second | click_count/(duration_ms/1000), only positive duration | Optional later sensitivity feature; not in prepared baseline X |
| keypresses_per_second | Float64, events/second | keypress_count/(duration_ms/1000) | Optional later; no learned normalization applied |
| participant_id, task_id, task_attempt_id, source | Strings | Group, task, concatenated source attempt key and provenance | Exclude from X; participant_id supplies groups |
| outcome_score | Categorical string | Graded correctness | Exclude: after-task outcome and additional instrumentation |
| difficulty_raw | Ordered text | Original seven-category reported difficulty | Label provenance, exclude from X |
| difficulty_ordinal_7 | Int64, category order | very easy=1 … very difficult=7; our explicit mapping | Exclude from X; not an original numeric answer |
| difficulty_binary | Int64, 0/1 | Rather difficult/difficult/very difficult →1; other categories including indecisive →0 | y only |
| difficulty_binary_strict | Int64, 0/1 | Difficult/very difficult only | Alternative target; exclude from primary X; never silently substitute |

No missing core measurements occur in this snapshot. Zero keypresses are valid and retained. No clipping, imputation, fitted scaling, resampling or outlier deletion is applied. Original task IDs and post-study SUS/UEQ/demographic fields must not be added to baseline X.

## Additional DUX session features

These are numeric, unlabeled feature-analysis columns. Counts are integers, durations are integer milliseconds, and rates/percentiles are float values. None makes DUX ready for supervised FrictionMap difficulty training.

| Column | Meaning and calculation | Unit / role |
| --- | --- | --- |
| source, session_id | Provenance and observed session integer; no independently verified participant map | Metadata, exclude from X |
| event_count | All logged rows in session | Events; capture-volume diagnostic |
| observed_span_ms | max(timestamp)−min(timestamp), **not true task duration** | Milliseconds; analysis candidate |
| interaction_event_count | MouseClick, MouseDoubleClick, KeyPressed, TextInput, ValueSelection or Scroll rows | Events; analysis |
| left_click_count | MouseClick rows whose button=LEFT | Events; identical to click_count here, avoid duplicate predictors |
| doubleclick_event_count | MouseDoubleClick rows, separate from MouseClick | Events; never add to click_count |
| consecutive_same_target_click_count | Adjacent equal nonmissing targets in click-only stream | Pairs; analysis |
| rapid_click_burst_member_count | Unique click rows in qualifying overlapping windows | Events; analysis |
| element_revisit_proxy_count | Compress consecutive exact hierarchy targets in the element interaction stream and count returns | Returns; **not actual field focus revisits** |
| keyrelease_count | KeyReleased rows | Events; diagnostic, pairing not guaranteed |
| repeat_keypress_count | KeyPressed with repeat=true | Events; repeat subset |
| textinput_event_count | TextInput rows without reading content | Events; not characters or corrected values |
| selection_event_count | ValueSelection rows without reading selected values | Events; analysis |
| scroll_event_count | Scroll rows | Samples; not physical gestures or bouts |
| scroll_y_position_reversal_proxy_count | Per exact target, sign flips of successive reported yPosition differences; ignore zeros, break on missing | Proxy reversals; semantics unresolved, exclude from initial training plans |
| mousemove_event_count | MouseMovement rows | Sampling-volume diagnostic; do not assume device-independent behavior |
| event_type_switch_count | Adjacent unequal event types, within session | Switches; sampling-dependent sequence analysis |
| interaction_gap_median_ms / interaction_gap_max_ms | Median/maximum adjacent timestamp gaps in D's interaction stream | Milliseconds; missing if insufficient events |
| clicks_per_observed_second | click_count/(observed_span_ms/1000) for positive span | Events/second; not a task-normalized rate |
| tied_timestamp_rows | Timestamp repeats after first within a session | Quality diagnostic; exclude predictor |
| missing_target_rows | Missing target hierarchies | Quality diagnostic; exclude predictor |

The D element stream is MouseClick/KeyPressed/TextInput/ValueSelection. Core/common D columns are defined in the preceding tables. All current D aggregate cells are populated; this does not imply unsupported constructs exist or that event-specific source blanks were imputed. Five exact source duplicates, 53 weaker collisions and timestamp ties are deliberately retained. Two source regressions were handled by stable timestamp/source-order sorting in the existing pipeline.

`dux_session_element_features.csv`: metadata `source,session_id,element_key_sha256`; integer `interaction_event_count,click_count,keypress_count,repeat_click_count,within_element_rapid_burst_count`. First three counts follow the same type filters per session/key; repeat=max(clicks−1,0). Within-element bursts use that target's own click stream, ignoring intervening other-target clicks, unlike the session rule. Hashes are identity metadata, never predictor values.

`dux_event_type_transitions.csv`: metadata `source,session_id,from_type,to_type` plus integer `count` of that observed adjacent type pair. Includes self-transitions; never crosses sessions. It has a different grain from a session feature row. Do not join it to another table and treat every pair as an independently labeled task.

## Custom metadata, labels and excluded columns

The C feature CSV has 38 columns. Its **19 numerical predictors** are named above. The other 19 fields are outside X:

```text
project_id, participant_id, session_id, task_attempt_id, task_id, task_family,
variant_id, task_order, study_mode, scenario_id, schema_version,
capture_config_version, feature_version, terminal_status, capture_valid,
capture_issues, event_count, difficulty_rating_1_5, difficulty_binary
```

IDs, task/variant/order and synthetic scenario describe design or identity, not behavior. Terminal status and event_count/quality flags are excluded from the baseline to avoid outcome or collection shortcuts. Versions document capture policy. `difficulty_rating_1_5` and `difficulty_binary` are label/provenance, never inputs to feature calculation. A future `person_group_id`, phase or provenance-confirmation flag is also metadata, not X.

Metadata strings remain strings; capture_valid is a boolean serialized as True/False. Empty capture_issues means no detected issue, not an unknown feature. Human scenario_id is intentionally empty. Numeric labels use nullable Int64: raw 1–5, y 0/1 with 4–5 high. Missing and skipped ratings remain null; inspect ratings.csv to distinguish an explicit skip row from no survey response.

For incomplete/unstarted capture, **all 19 predictors must remain missing**. Do not turn a missing boundary or unavailable family into zero. In the selected final 500-row synthetic export, every capture is valid, every human rating is missing, all p95 values are available, and exactly 250 profile backtracking values are non-applicable. Hidden time is zero throughout. The earlier 16-row export remains a historical software-test snapshot and is not included in the final dataset.

The independent validator recalculates every supported feature from event records and checks every core/advanced cell, including expected nulls. It checks all label joins by task_attempt_id when ratings exist. There are currently no real rating records, so positive human rating linkage cannot yet be demonstrated empirically.

## Source-field mapping

Eyenalyzer's verified performance columns are participant, task, score, time, clicks, keys and difficulty. The adapter renames time → duration_ms, clicks → click_count, keys → keypress_count, participant/task → grouping keys, score → excluded outcome_score, and difficulty → retained raw label. Time is already in milliseconds; no seconds-to-ms reinterpretation was applied. DUX uses session, timestamp, type, target, repeat, button and supported position fields for its event adapters; content fields key, enteredText and selectedValue are excluded. Custom features use event_type, sequence_no, elapsed timestamp, element_key and approved metadata fields (validation/submit IDs, rule, direction, step and visibility state). These fields support the calculations in the tables above; absent source constructs are not fabricated.

## Final physical migration

The physical cleanup supersedes earlier staged-retention decisions. Original workbooks are now in `datasets/original/eyenalyzer/`, DUX in `datasets/original/dux/v1.csv`, working app code in `demo_website/`, and actual research/generation implementations in `scripts/`. Final dataset values and locked splits are unchanged. Historical reports and run provenance are archived, not active compatibility trees. See the root `FINAL_CLEANUP_REPORT.md` and `docs/cleanup/` for fresh verification. Commands to regenerate data remain opt-in; no research data was regenerated during cleanup.

## Verified final cleanup

The legacy root directories have been physically removed. Post-removal verification passed: 29 backend tests, 10 browser tests, 40 immutable data hashes, all 19 synthetic features and the independently transferred handoff. The only filesystem exception is an OS-restricted generated test-cache ancestor preserved intact under archive; it is unused by the app and datasets. See root FINAL_CLEANUP_REPORT.md and docs/cleanup for complete evidence. No new research data or models were generated.
