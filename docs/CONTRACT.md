# Input and result contract • 1.1.0

This contract supersedes inconsistent terminology in the preliminary design for this implementation only. Earlier review documents remain historical. See [the unit registry](model_cards/v1.1.0.md) for exact spelling and [a complete partial example](../fixtures/synthetic/partial.json).

## Canonical vocabulary

| Axis | JSON location | Values and reconciliation |
|---|---|---|
| Calculation availability | outputs[id].availability | available, blocked, invalid, outside_domain. A missing required input blocks an output. Invalid is a contradiction or physical impossibility. Outside domain indicates inapplicability or a numerical limit. |
| Input provenance | inputs[field].origin | observed, reported, literature, design, assumed, simulated, derived. The source ID and per-field origins are carried in dependencies. A supplied value can be verified as transcribed while still hypothetical. |
| Input verification | inputs[field].verification | verified, provisional, disputed, unknown, not_reported, below_detection, not_applicable, invalid. Use unknown for old “missing” and not_reported for the source’s “Not Reported”. Old state is now verification. Invalid input evidence and invalid output availability have different scopes. |
| Scientific evidence | outputs[id].evidence_class | direct_calculation, theoretical_estimate, observation_summary. This describes the scientific operation even when blocked. A teaching calculation retains its scientific class. No empirical fitting or validation class is produced. |
| Calibration | outputs[id].calibration | not_applicable for a definition or operational summary, uncalibrated for theory. fitted and independently_validated are reserved, never emitted here. |

Origin on a computed value is always derived. An unavailable output has null value and null output_origin. A result includes separate lists of input_origins and input_verification plus a mapping of the inputs actually consulted, including an omitted required input. If several prerequisites are absent, the first blocking reason is reported. Supply the missing evidence and revalidate.

The previous “scenario” becomes mode teaching or an explicitly qualified research preview with assumed, simulated or design inputs. “Unconfirmed”, “pending”, “both censored” and “conflicting sequence” describe the reason or the event, not a new calibration or evidence state. A bound can be available even if the exact value is unknown. Event states are event, censored, missing and invalid. Approval is outside the result axes.

## Rev_02 migration and input support

The application writes result schema 1.1.0 for either input version. Old snapshots keep their original version and bytes. Older files may now yield blocked results or recorded-only durations. Use schema 1.1.0 for the three new input keys `observation_end`, `mixing_complete` and `void_validation_target`. The elapsed quantity kind and registry v1.0.0 are unchanged. Duplicate ancestor entries now fail structural validation. Old saved runs are integrity checked, then recalculated under current rules. Schema drift gives a mismatch and exit 3. Use the original release for an exact historical replay. No in-place migration occurs.

The five fields above remain independent. The new `support` field summarizes the inputs consulted for this output. It never changes the equation class, calibration, origin or individual verification states. Each model now declares calibration separately. Read the first matching rule in this table.

| Condition | support | Meaning |
|---|---|---|
| Result unavailable | not_applicable | No usable value. See reason and dependencies. |
| Available teaching result | teaching_only | Synthetic arithmetic, including assumptions that stand in for observations. |
| Available synthetic research result | synthetic_only | Research gates applied to simulated records. |
| Remaining result with any limitation | conditional | Scenario, incomplete history or another unresolved qualification. |
| Remaining available result with all consulted inputs declared observed and verified | verified_observations | Input metadata only. The output stays derived. No claim of experimental validation. |

`limitations` is a sorted list of machine-readable exclusions. For example, `unverified_observation:capture` may mean a verified assumption, while `ancestry_not_authenticated:dry_mass` marks an unauthenticated parent chain. `qualifiers` records model-specific scope. Use these fields even when warnings are absent. The CLI keeps the existing calculate.outputs availability map and adds support and qualifiers maps. Validate and result.json include the detailed limitations. Markdown repeats the qualification. All saved scientific fields enter the scientific hash.

| Input state | Behaviour |
|---|---|
| Observed and verified | Eligible for a measured role if values and required declarations also pass. Source IDs remain unauthenticated. |
| Assumed, design, simulated, literature, reported or derived | Cannot satisfy a measured role in research. May drive a non-measured term as a conditional estimate. Verified transcription does not change the origin. |
| Provisional | Cannot satisfy research measurement gates. Ordinary preview arithmetic stays conditional. |
| Disputed or unresolved | Not usable as a number or required declaration. A disputed optional completeness assertion cannot confirm history. Recorded periods have their own evidence. |
| Invalid | Invalidates a dependent calculation. Structural errors reject the document. |
| Synthetic | Never returns verified_observations, even with observed and verified test inputs. |

## Envelope

Use UTF-8 JSON. An optional UTF-8 BOM and CRLF are supported. Duplicate keys, non-finite constants, incompatible units, unrecognized fields, stringified numeric values and arbitrary unit expressions fail structural validation. No implicit decimal-comma conversion. The original text can preserve a local transcription. The numeric field is authoritative for arithmetic. A source reviewer must reconcile text with parsed value.

Top-level required fields are schema_version "1.1.0" (legacy "1.0.0" is accepted with the field restrictions below), id, mode (teaching or research), synthetic (boolean), requests (nonempty unique model IDs) and inputs (object). Teaching requires synthetic=true. A research document can exercise the stricter checks with synthetic=true, retaining the warning. Source, method, reason and other identifiers use 1–120 characters, beginning with an ASCII letter or digit and continuing with letters, digits, space, underscore, period, colon, slash, plus or hyphen. Use opaque references, never credentials. No URI is dereferenced.

Each input is an object containing value, source, origin and verification. A numeric input also requires kind, basis, original and unit for a known value. An example follows.

```json
{
  "kind": "current",
  "basis": "jet_current_magnitude",
  "value": 1,
  "unit": "µA",
  "original": "1 µA",
  "source": "SYN-channel-A",
  "origin": "assumed",
  "verification": "verified",
  "method": "SYN-meter"
}
```

Unknown, invalid, not_reported, not_applicable and below_detection use a null value and a reason. A below-detection input additionally requires limit and unit. The limit stays in the source unit. No half-limit substitution. Disputed candidates remain in the snapshot but block dependent calculations. Other optional fields are method, ancestors (all known upstream source IDs), std_u (nonnegative standard uncertainty in the input scale) and temperature_ref (the key temperature). Only the void singularity warning uses std_u in this phase. No interval uncertainty propagation or confidence levels are implied. The normalized map contains the supplied numeric magnitudes in SI even for disputed candidates. Always consult verification.

Facts such as a flag, a rule or a list use the same origin, source, verification and value envelope without physical unit fields. Supply booleans as true or false. Omit irrelevant optional inputs. If a required field is absent, blocked results coexist with other valid results. Malformed documents are rejected before calculation to avoid guessing their meaning. Optional, mutually exclusive input routes should be omitted when unused.

## Field map

Unless specified, a quantity’s key also names its kind. Each quantity uses the registry’s exact basis. Additional numeric metadata may include temperature, delta_temperature, rotation_rate, angular_velocity and apparent_angle. Rotation rate is cycles per second after conversion. No angle or speed is silently interpreted as a different physical variable.

| Request | Inputs and conditions |
|---|---|
| M01.loading | polymer_mass and charged_volume. Charged volume is an independently supplied volume of added solvent. |
| M01.wt | polymer_mass plus one or more component.NAME entries of kind component_mass. Give every other material, including additives, a separate source and line. Both closed_charge and complete_inventory must be true and, in research, observed and verified. Do not use a volume ratio to infer mass. |
| M01.wv | final_volume and either retained_polymer or polymer_mass with full_retention=true. In research the full-retention route requires an observed and verified declaration. An optional initial mass constrains the reported retained mass. |
| M03.active | mixing holds a list of {start, stop} references to elapsed.NAME quantities. Intervals must be sorted, positive and disjoint. An empty interval list means zero only with confirmed coverage. Otherwise the result is blocked. Absent mixing means unknown. |
| M03.readiness | rule identifies one endpoint definition. checks is an ordered list of {at, outcome}. at references elapsed.NAME since first contact. outcome is fail, pass or missing. Later confirmation must follow a first pass. A subsequent failure is flagged. An observation gap adds no bound. |
| M05.field | voltage (signed difference) and gap (positive). |
| M05.ratio | Each of ref_ and test_ prefixes flow, current, tension and, unless same_medium=true, permittivity. Use unprefixed kinds. comparable_jets and credible_current must be true. Supply the current method for both states in research mode. |
| M07.predicted_mass and M07.predicted_basis | feed_flow, feed_time, feed_concentration and capture. The basis-weight variant also needs area. The feed denominator is final feed volume. |
| M07.weighed_mass | dry_gross and tare. conditioned=true is required. |
| M07.basis and M07.thickness | dry_mass, area and conditioned=true. Thickness also needs solid_density and void_fraction. Neither delivered mass nor gross-minus-tare is silently substituted. Supply validation_target as an evidence ID to screen for same-source circularity. Declare transitive ancestors on derived inputs. Screening cannot certify independence. |
| M08.void | dry_mass, area, thickness, solid_density and mat_present=true. Document gauge load with thickness.method. Supply conditioned=true. |
| M11.entry | throat_radius or throat_diameter, wall_angle and surface_tension. The angle is advancing through liquid. apparent_angle is metadata only. |
| M11.head | liquid_density, gravity, datum (zero reference) and head. No default water density or gravity. |
| M11.ramp | liquid_density, gravity, datum, dwell, resolution, and at least one of last_no and first_yes of kind head. Omit last_no for a first-step breakthrough. Omit first_yes and set ramp_complete=true for a completed no-event ramp. |
| M13.delta | ps_coupon, pet_coupon, ps_mat, pet_mat, matched_protocol, fresh_siblings, controls_valid, full_window and window. Specify ps_status and pet_status separately. For event supply ps_time or pet_time of kind arrival. For censored omit time. Require actual siblings, different coupons and verified, matched observation coverage. |

In research mode, measured dependencies require origin observed and verification verified. These include masses used for charge wt%, final-volume concentration inputs, mixing segments, checks and elapsed times, both jet states and regime/channel declarations, gross and tare, actual mat evidence and measured geometry for void inference, ramp endpoint heads, and paired observations including identities and controls. Other hypothetical inputs can support qualified scenario previews only. No verification state is inferred from the number of repeats.

## Scientific gates

**M01.** A false, missing, assumed, disputed or provisional required declaration cannot supply a research percentage. The direct retained-mass route has no need for a retention assumption. When both initial and retained mass are given, enforce the mass bound and check any simultaneous positive full-retention declaration for consistency. Omit an unused declaration. The output identifies its retention_basis. Teaching still requires true declarations when that route is used.

**M03.** The optional observation_end is an elapsed quantity with basis since_first_contact. It defines the inclusive upper end of the record starting at zero. It is distinct from M13 window, elapsed access time and the last recorded check. Research requires an observed verified endpoint if one is supplied. Every check timestamp, including a missing marker, and every mixing stop must lie within the declared span. Invalid order, reversals and out-of-window records invalidate the affected output only. A missing timestamp reference blocks that output. Without a supplied end the bounds can be computed but window coverage is unspecified.

A true mixing_complete fact asserts that all active periods up to observation_end were logged, including any periods separated by pauses. Only a non-synthetic research record with verified observed periods, endpoints, end and true completeness can return mixing_history=confirmed_through_end. Otherwise a nonempty disjoint list yields recorded_only. False, absent, unresolved, disputed and provisional completeness cannot authorize a zero. Invalid completeness invalidates the active summary. Zero-length intervals are invalid. Adjacent periods are allowed. A complete empty list can establish zero. No inferred activity fills gaps.

Readiness requires an observed verified rule in research, increasing times and a later confirming pass. A single pass is blocked. Failures without passes give a strict lower bound, confirmed passes without failures an inclusive upper bound. Missing outcomes neither confirm nor extend a bound. A later failure after a pass is contradictory. Active mixing and elapsed observations are independent summaries. Neither estimates a kinetic parameter.

**M07 and M08.** The same true conditioning flag gates weighed mass, basis, thickness and void. Research requires observed verified conditioning. Teaching permits a positive scenario declaration. False or absent confirmation gives no dry result. Predicted delivery and predicted basis do not use this flag. Gross and tare must be measured in research. A hypothetical net mass or area can give conditional basis and thickness after the conditioning gate. Void requires observed verified mat presence, mass, area and envelope. Missing thickness method makes the result conditional. A method token cannot prove gauge load or dryness.

**Provenance.** The optional fact validation_target names a thickness comparator by its value. Use void_validation_target for a void comparator. Supply known ancestors on the target and each input, using distinct case-sensitive evidence IDs. The screen follows transitive parent links on both sides, including conditioning, and pools edges for repeated source labels. Shared IDs, shared parents, inverse reuse against a target and cycles invalidate the comparison. Missing ancestry on relevant derived entries or unverified records block the requested screen. Without an explicit target, detectable inverse reuse remains algebra_only. No declared overlap yields no_declared_overlap and independence_unverified. This is always provisional as evidence of independence. Unlisted upstream records, aliases, fabricated IDs and physical dependence cannot be detected reliably. Review raw evidence separately.

## Optional private metadata

- lineage accepts lists of lots, runs and depositions and individual batch, mat, coupon, measurement and observation IDs. A composite can retain ordered parent deposition IDs. Local IDs are references only.
- session accepts session_id, sop, revision, supervision_ref, access_ref and first_contact as an ISO timestamp with UTC offset. Withholding an unknown time is preferable to inventing it. Offsets are supplied elapsed times, independent of laboratory supervision or equipment activity. There is no scheduling or access logic.
- criterion contains procedure and revision, optional positive integer target and nullable independence_rule, success_rule and failure_rule references. If session also specifies a procedure/revision, the two scopes must agree. There is no built-in threshold. The synthetic example uses three with unresolved definitions. Absent, incomplete and fully configured criteria return not_evaluated, pending_definition and configured_not_evaluated respectively. No attempt counting or authorization occurs.

## Saved result and CLI contract

A saved run contains the byte-exact input, an independent result JSON snapshot and a human-readable Markdown summary. The result includes model ID/version, source or derivation, assumptions, output units, scalar or interval, dependencies, warnings, statuses, registry version and normalized inputs. Missing interval endpoints are null with inclusivity false. Numeric zero and null have distinct meanings. All calculations here are deterministic. There is no random seed, solver or covariance fit. User-supplied constants such as gravity remain inputs. The angle conversion and trigonometric identity use the pinned registry and Python math.

Hashes cover the original file, canonical input, deterministic scientific content and record excluding its own digest. Canonical JSON uses sorted keys, compact separators, original list order, UTF-8 without BOM and Python’s finite number serialization. The run ID, timestamp and environment live outside the scientific hash. Replay verifies the stored digests and re-evaluates the embedded data using the installed code. It compares floats at 1e-12 relative tolerance and zero absolute tolerance, with a separate exact hash indicator. All nonnumeric states are compared exactly. Missing files, altered evidence snapshots, output drift and environment changes are reported. External source IDs cannot be authenticated by offline replay. Hashes detect changes, they are not digital signatures or write protection.

CLI exit codes are 0 for valid or partially blocked runs, 2 for malformed input, invalid output, domain failure, integrity failure or I/O error, and 3 for replay mismatch or environment drift. A structurally valid calculation with invalid outputs is retained with its failure reasons. Validate does not write files. Calculate stages files before renaming into a UUID directory. Replay does not modify a run. A previously generated Markdown report is a convenience view, not the integrity authority.
