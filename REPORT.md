# CCD Portrait Beta acceptance report

Current working version: **0.2.0-beta.3**. Date: **2026-11-14**. Status: **COMPLETED_PARTIAL**. Cross-provider live image validation remains pending. WorkBuddy-specific deployment was withdrawn. The owner authorized public GitHub publication of this Beta snapshot on 2026-11-14. Publication does not expand the technical acceptance scope.

## Archived Beta 1 acceptance baseline

The following baseline and release checklist describe the archived **0.2.0-beta.1 / COMPLETE_BETA_READY** candidate of 2026-11-13, not automatic acceptance of later changes.

## Scope and acceptance

The reviewed v0.1 specification defines Beta readiness separately from publication. Its implementation authority comes from the later explicit GOAL and material/budget grants. Earlier review-only restrictions are historical. This report describes bounded observed results; it does not guarantee every image, model or platform.

| Required gate | Observed evidence | Assessment |
|---|---|---|
| Standard Skill / natural language | Valid name/description frontmatter; Windows user-skill junction; Codex host discovery and actual native edit | Executed; not a trigger-phrase benchmark |
| Independent Python CLI | Actual authorized OpenAI synthetic and licensed-real generation/edit records through shared processing/review | Executed; help-only checks are supplementary |
| Normal mode | Accepted indoor/daylight/night synthetic masters and one licensed real working image, each inspected at 360px/native | Bounded visual pass; no pixel-identity claim |
| Face-grain | Approved real core: 166075 pixels; expected original-plus-noise differences 0; 130763 intentionally differ from original | Numerical and dual-scale visual pass |
| Pixel-exact | Same approved real core: 166075 pixels; original RGB differences 0, maximum channel difference 0 | Numerical and dual-scale visual pass |
| Scene/style control | Three accepted scenes; explicit presets/optional reference; separate skin, flash, softness, CCD, local grain and low-res; inheritance tests | Implemented; scene choice is visual inference, not local classifier |
| Retry/quality gates | Persistent Agent/CLI state; first attempt plus at most two reworks; actual rejected tasks stopped at EXHAUSTED | Passed stop conditions; numeric pass cannot override visual uncertainty |
| Output/metadata | PNG masters, optional JPEG tests, hashes/QA; default sensitive EXIF removal; opt-in capture-time whitelist | Tested; JPEG has no exact-pixel guarantee |
| Privacy/materials | Authorized synthetic and Pexels real tests; real photos retained privately; six exact synthetic assets approved 2026-11-13 | Public bundle includes synthetic images only |
| Documentation/install | EN/CN README, MIT, commands, known limitations, test suites, explicit package audit and this checklist | Fresh Windows venv installation passed |
| User style / strict boundaries | User selected stronger-flash/low-pixel direction and confirmed real strict core | Satisfied; not replaced by machine scores |
| GitHub publication | No repository/remote created, no upload/push | Separate user decision remains |

The actual native Agent edit completed begin/edit/attach/review but was rejected for uncertain identity; this is an end-to-end execution example, **not a native visual PASS**. The accepted scene representatives use the OpenAI API path. Native tool model, seed and billing remain UNKNOWN where not exposed. No claim of visual parity between providers is made.

## Reproducible verification

From the skill directory:

```powershell
python -B -m unittest discover -s . -p 'test_*.py' -q
python -B release_check.py OUTSIDE_PACKAGE/audit.json
```

Fresh isolated installation: Python 3.12.14, Pillow 13.0.0, NumPy 2.5.4, Windows. Dependency installation, pip check, all **112 then-current tests** and four script help commands from outside the extracted source directory passed. The temporary tree contained 2454 files / 82686126 bytes and was removed; global Python was unchanged. This does not test all declared dependency versions, operating systems or installers. Existing runtime also uses NumPy 2.3.5.

Final candidate source and extracted archive each passed **116 tests**. Tests and archive verification are recorded in the separately retained `beta-candidate-audit-20261113.json`, bound to the exact release manifest. The showcase audit adds four regression tests for replaced images, embedded metadata, extra/missing assets and mismatched provenance. These do not alter image-processing behavior. Source and extracted-package tests are separate from live paid-image evidence. The current source package has 17 text/code files, six approved PNGs and one provenance JSON.

The package checker validates exact asset hashes and metadata, UTF-8/Python syntax, basic Skill/MIT headers, dependencies and bounded secret/private-path patterns. It is not exhaustive secret scanning, legal advice or Git-history auditing. There is no Git repository at the candidate source path. Its `readiness_assessment=NOT_EVALUATED` is intentional: automated package checks cannot grant user approval or infer visual quality.

## Image evidence and fidelity limits

Three public normal-mode examples are in assets/ with original/master hashes, frozen parameters and private receipt/review fingerprints in provenance.json. Each passed actual 360px/native/full-master inspection and deterministic expected-output comparison with zero differences. These comparisons validate local processing, not identity retention by the generator. Hashes bind the outputs; API reruns are not bit-reproducible.

The real-photo pass uses [Pexels 5523162](https://www.pexels.com/photo/a-woman-in-a-red-turtle-neck-sweater-5523162/) under the checked [Pexels license](https://www.pexels.com/license/), with explicit upload authorization. Its 1536x1024 CDN working derivative is not a camera-original-resolution test. Hands are already defocused; no unseen fine anatomy is claimed. User-approved face/hair/ear core covers 166075 pixels. Outside-only feathering retains original geometry without face warping. A separate hand-region guide was prepared for later use; **no general hand-mask relighting CLI is implemented or claimed**.

In strict mode, original face sharpness, color and light intentionally differ from the edited surroundings. Pixel-exact forbids face whitening, new face flash, blur or added grain inside the core. Face-grain allows only the reproducible noise there. No obvious hard seam was observed on the accepted real example, but difficult new boundaries still need review. Masks are reviewed rectangles/polygons; the optional OpenCV proposal is not anatomical segmentation.

Known negative evidence remains private and unchanged:

- Reference-guided API/native workflow exhausted three attempts with uncertain identity. No native visual acceptance is claimed.
- Earlier indoor/daylight/night attempts failed visual review; new representatives do not erase those failures.
- Licensed cafe portrait exhausted three edits because cup printing and gaze/glasses fidelity remained uncertain. User style approval did not override rejection.
- Cafe strict/face-grain numeric checks passed but the complete visual deliveries remained rejected for scene/content or seam issues.

Text preservation, occlusions and model-dependent identity drift remain important Beta limitations. Stop/rework/reject gates remain active; do not silently accept these failures. Only accepted outputs are showcased.

## Private evidence index

These identifiers are relative to the operator's private evidence directory, not public links. Raw photos, keys, authorization files and full receipts are excluded from the distribution.

- `indoor-scene-v2-20261112`, `daylight-scene-v2-20261112`, `night-scene-v2-20261112`: jobs, actual receipts, shared state and attempt1 visual/delivery records.
- `real-sweater-test-20261112`: licensed working-image consent, accepted normal result and hand guide.
- `real-sweater-strict-20261113` and `real-sweater-face-grain-20261113`: approved boundary, masks, masters, actual visual assertions and numeric delivery records.
- `reference-workflow-20261111` and `real-cafe-test-20261111`: actual failed/rejected three-attempt routes.
- `release-review-20261113/user-approval.json`: exact approval of six synthetic showcase files and the temporary installation test; no GitHub publication grant.
- `fresh-install-audit-20261113.json`: fresh venv steps and cleanup.
- `beta-candidate-audit-20261113.json`: final source/archive SHA-256, tests, metadata/privacy checks and independent numeric rereads.
- `G0_audit_20261109.zip`: prior state backups, including the earlier chronological report. No original project or image was deleted/overwritten.

API reservations are not reconciled billing. The standing synthetic credit authorization and each real-photo consent remain separate; no new paid call was used for final packaging. This report does not infer remaining account credit or authorize spending it.

## Release checklist

- [x] Style direction and ambiguous strict protection boundary approved.
- [x] Three scenes and three modes have bounded accepted evidence; failures retained.
- [x] Both native Agent and CLI routes actually executed; native visual failure disclosed.
- [x] Fresh Windows installation, dependency consistency and then-current tests passed; temporary environment removed.
- [x] Six exact synthetic showcase files approved; real/private photos excluded; metadata inspected.
- [x] Code/docs MIT and example origin notes included; unrelated dependencies retain their licenses.
- [x] Final candidate source/archive tests and hashes verified (see external audit).
- [ ] Owner/repository/visibility and final GitHub publication approved.

Publication is a later external action. No private evidence, original test photos or credentials may be added during that step. Re-run the package audit if release contents change; inspect any subsequently created Git history before pushing.


## Background darkening development addition — 2026-11-13

Working tree version: 0.2.0-beta.2-dev; archived Beta 1 remains unchanged. Added independent off/light/medium/strong provider lighting control, private-config support and revision inheritance. Legacy frozen jobs remain valid; 36 legacy prompt combinations compared byte-for-byte against the pre-change backup. Strict protection rules retain priority.

Validation: 118 unit tests passed, including parameter inheritance/reset/legacy/config/strict-lock checks and success/failure API timing assertions; release package static and test checks passed before this report-only update. One explicitly authorized private daylight portrait was edited through the shared OpenAI workflow; one call, no retries. A 1024x1536 high-quality working output completed agent dual-scale visual review and independent numerical recomputation (expected differing pixels: 0). User acceptance of the new style remains pending; this is not a broad calibration of all strengths/scenes or strict-mode visual behavior. No private image, request credential or private run record is part of this public package.

Measured for that one call: upload/service-wait/response-read 57.126 s; provider assembly/decode inclusive 57.268 s; local attach 1.563 s; comparison construction 0.184 s; preparation to saved comparison 60.536 s. Review, documentation, feature development and tests are separate wall time. Consecutive preparation/API/attach/comparison removes agent handoffs between stages. There is no controlled evidence of a server/model speedup and no full-resolution output claim. Request billing is unreconciled; reserve is not actual spend.


## Beta 2 portability checkpoint — 2026-11-14

README headings and Skill metadata consistently identify 0.2.0-beta.2-dev. Current development status remains COMPLETED_PARTIAL. The two-source/six-mode test adds bounded indoor/daylight evidence; it is not every-parameter coverage. Read-only rechecks passed 118 tests, 92 evidence-archive member hashes, six masters and deterministic core checks. The new package requires its own manifest and audit; archived Beta 1 stays unchanged.

WorkBuddy and standalone instructions now distinguish local file installation, executable Python dependencies, actual host invocation, paid image editing, and visual/user acceptance. WorkBuddy's bundled Python and two independently installed Python interpreters lacked Pillow at inspection. A dedicated private environment was created using independent Python 3.12.10, Pillow 13.0.0 and NumPy 2.5.4. Dependency consistency and all 118 source tests passed. Extracted-package and offline smoke results belong in the external deployment audit. No API charge or public upload is required for this portability checkpoint. WorkBuddy desktop access approval timed out; host discovery and execution must remain pending until actually observed.


## Portable entry and second-provider implementation — 2026-11-14

Current version: 0.2.0-beta.3; status COMPLETED_PARTIAL. SKILL.md now separates guidance-only, native image editing and local execution according to host capability. EXECUTION.md retains executable constraints and detailed commands. WorkBuddy linkage/runtime were removed at the user's request; the original application and historical evidence remain.

Added an explicit image_api.py dispatcher and an experimental Gemini REST adapter. OpenAI command defaults and legacy frozen plan schemas are preserved. Gemini requires its own provider-bound authorization and policy/ledger, rejects unsupported dimensions before requesting, keeps failure reservations and uses the shared bounded workflow. The adapter covers only a documented 1K subset and requires final PNG output. Original/reference and response-size checks remain enforced; local face composition is unchanged. No arbitrary base URL, silent resizing, provider fallback or conversational thought-signature replay is implemented.

Validation is recorded in the external portability audit. All new provider tests use simulated transport and numerical fixtures, not real photographs or real service responses. They establish software-contract behavior only. Gemini live request compatibility, identity, CCD style, cost and timing remain NOT_RUN. No new paid API calls or public publishing are authorized by this checkpoint. Existing archived packages remain historical and are not silently rebuilt.


## Public Beta publication snapshot — 2026-11-14

Version 0.2.0-beta.3. The owner explicitly authorized adding llms.txt and uploading the approved public project to their GitHub. This snapshot contains code/docs and the six previously approved synthetic images only. Private photos, runtime environments, keys, configurations, authorization/budget files and raw evidence archives are excluded. Archived statements about unapproved publication above describe earlier checkpoints.

llms.txt is a documentation index, not automatic agent installation or proof of compatibility. README now distinguishes guidance, first normal-mode editing and advanced local strict preservation. Gemini remains offline-tested; new-host execution, broader visual reliability and cross-provider style consistency are not claimed. Package and test results for the exact snapshot are recorded outside the public repository. Public availability and technical completeness remain separate: development status is COMPLETED_PARTIAL.
