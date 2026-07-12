# AI-assisted debugging workflow

The workflow that has actually stuck (not just "asked AI a question once"):

1. Paste the failing stack trace plus the surrounding function (not the whole
   file) into the assistant, and explicitly state what I expected vs what
   happened.
2. Ask for 2-3 hypotheses ranked by likelihood, not a single fix — a single
   confident-sounding fix is exactly what leads to wasted debugging cycles
   when it's wrong.
3. Test the most likely hypothesis first with the smallest possible
   reproduction, not by directly patching production code.
4. Once confirmed, ask for the fix AND a one-line explanation of why the bug
   happened, so the same class of bug doesn't recur.

On a recurring class of bug (unhandled null balances in the fee calculator),
this workflow cut a debugging cycle that used to take ~45 minutes of manual
log-diving down to about 8 minutes, because step 2 (multiple ranked
hypotheses) skips the "confidently wrong first guess" failure mode that
wastes the most time.
