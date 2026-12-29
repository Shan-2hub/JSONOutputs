# Topic 9 — Create and Validate JSON Outputs

Python implementation of all five assessment tasks. `Ticket` is the single
source of truth; Pydantic derives the JSON Schema used by the OpenAI strict
structured-output request. Every model response is validated before it can be
be returned to a caller.

## Setup

Requires Python 3.10+.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Add your key to the already-created `.env` file:

```text
OPENAI_API_KEY=your-key
```

The key is read only from the environment; `.env` is gitignored. Never commit
the key or share it in traces.

## Run each task

From the project root, run:

```powershell
python -m json_outputs.task1_schema
python -m json_outputs.task2_structured
python -m json_outputs.task3_repair
python -m json_outputs.task4_coercion
python -m json_outputs.task5_fuzz
```

Tasks 2 and 3 call the OpenAI API and accept `--text "..."`. The model name is
configurable through `OPENAI_MODEL`; the default is `gpt-4o-mini`. Tasks 1, 4,
and 5 are local and need no API call.

The shared API path uses `response_format: json_schema` with `strict: true`,
strict Pydantic validation, at most three validation attempts, at most two
transient retries per request with capped exponential backoff, a 20-second
request timeout, a 500-token completion cap, a 6,000-character input budget,
and a 4,000-character output budget. Invalid outputs are quarantined and never
returned.

## Tests and evidence

```powershell
python -m pytest -q
```

Verified output:

```text
.......                                                                  [100%]
7 passed in 0.64s
```

The tests mock the API boundary, so they run without a key or network access.
They cover schema derivation, strict structured-output configuration, repair
and quarantine, coercion rejection, budget enforcement, and the 100-case fuzz
measurement. Running tasks writes JSONL traces under `traces/`. Model traces
record request metadata, retries, validation results, and latency—not prompts,
responses, or credentials.

The offline fuzz test uses 100 deterministic malformed JSON outputs: 20 pass
before repair, and 80 pass after syntax-only repair. The remaining 20 have a
string where an integer is required and remain invalid, demonstrating that the
repair does not silently coerce types. This is a local parser measurement; the
live model repair loop is exercised in Task 3.

## Assessment evidence

After tests pass, run Tasks 1, 4, and 5 to create local trace evidence. Run
Tasks 2 and 3 after adding an API key to capture real model-call traces. For
submission, record a Loom/YouTube walkthrough of setup, each task, tests, and
traces, then push the completed project to a public GitHub repository. This
workspace does not publish repositories or create video recordings.

## Reflection

The implementation starts with one Pydantic model and derives the JSON Schema
from that model, avoiding a second hand-maintained definition that could drift.
The API call requests strict JSON Schema output, and the same model then checks
the response locally with strict validation before anything is returned.
Keeping server-side formatting and local validation together makes the output
contract explicit even when a provider response is malformed or incomplete.

The repair loop feeds validation errors back to the model and stops after
three model attempts. A separate, smaller retry budget handles transient
network, timeout, server, and rate-limit errors with capped exponential
backoff. Timeouts, input/output limits, and trace events make failure modes
bounded and visible. Trace records deliberately omit the source text and
generated response so routine diagnostics do not copy potentially sensitive
content into the repository.

Strict Pydantic validation rejects `"5"` for an integer severity rather than
silently converting it. The fuzz measurement uses 100 deterministic noisy
outputs and only repairs JSON syntax; it improves strict-schema success from
20% to 80%, while leaving all 20 type-invalid examples rejected. This offline
measurement is repeatable and incurs no API cost, while the real model-based
repair path is available in Task 3.

The tests mock the network boundary and check both success and failure without
requiring a credential. A real API key and network are still needed to
demonstrate live structured output. A next improvement would be a separate,
explicitly opt-in live evaluation set with measured latency and token usage;
the deterministic suite intentionally avoids unpredictable provider behavior
and unnecessary API charges.

Timeouts and budgets are explicit rather than hidden behind SDK defaults.
Tests exercise transient timeouts, confirm exponential backoff, and verify the
repair-limit trace. Before publishing, I would validate live API behavior with
a disposable key and review the repository for accidental artifacts.
