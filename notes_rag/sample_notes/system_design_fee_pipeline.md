# System design: fee-processing pipeline at 10x scale

Current pipeline processes fee calculations as a nightly batch job against
SQL Server. At current volume this finishes in an acceptable window, but at
10x transaction volume the batch job would blow past the maintenance window.

Sketch of how I'd redesign it:
- Move from a single nightly batch job to an event-driven pipeline: each
  transaction emits an event, and fee calculation happens incrementally
  rather than as one giant end-of-day pass.
- Use a queue (e.g. SQS or a Kafka-style log) to decouple transaction
  ingestion from fee calculation, so calculation throughput can scale
  independently of transaction volume spikes.
- Keep SQL Server as the system of record for balances, but move the
  calculation workers to be horizontally scalable stateless consumers of
  the queue, so scaling is "add more workers," not "hope the nightly window
  is long enough."
- Add idempotency keys on each fee-calculation event so a redelivered
  message doesn't double-charge a fee — critical in a financial system.

The core tradeoff: batch is simpler to reason about and debug; event-driven
is more complex operationally but scales horizontally instead of hitting a
hard wall at some multiple of current volume.
