# Conditions for the M1.4 context comparison

This document records the frozen historical protocol. Following review of
the U03 guess, the current runner uses evidence only and abstains on empty
inputs. New runs have a separate output directory and cannot be scored as a
repeat of this model-memory comparison. [Date audit](../docs/QA_REPORT.md)

## Development gate

Use the existing English D03 and D08 questions without their references in the
prompt. Make one live production request for each. D03 must return a supported,
source-linked answer, locate the complete username in the greeting and demonstrate
the intended and authenticated accounts with concrete output and an explicit
match or mismatch verdict. D08 must start with “Pending confirmation.”, identify
the missing internal active-key rotation policy, give an authoritative route to
confirm it, and omit guesses and unrelated durations. Judge the displayed output.
Run the comparison only if both pass. Preserve failures and stop the experiment
if either fails. Do not substitute a different question or rerun for a pass.

## Paired comparison

Four new questions and their scoring facts were fixed after the production prompt
change and before running either comparison arm. These cases are an exploratory
sample over the same public corpus. They are separate from the nine development
questions and from the project's future final test set.
[Questions and scoring facts](m1_4_context_comparison.jsonl)

Only the question enters retrieval and generation. Score the model's visible
answer against all listed facts after both arms finish. Full credit requires
all required facts with no material contradiction or unsupported private detail.
Mark some correct facts as partial; mark no supported answer or a materially
wrong decision as incorrect, and record transport failures separately. Also
record individual fact coverage, unsupported additions, token usage and latency.

Use the same model and JSON answer instructions in both arms. Both may use learned
knowledge. Supply the production top-five retrieval context in one arm and an
empty excerpt list in the other. No examples, gold facts, prior chat or answer
from the paired run enter either arm. Alternate which arm goes first by case.
Use temperature zero, thinking off, up to 1,000 output tokens and one attempt per
arm per question. The comparison measures the effect of adding context on answer
content. The production UI's citation display and rejection rules are evaluated
at the development gate, outside the paired comparison.
