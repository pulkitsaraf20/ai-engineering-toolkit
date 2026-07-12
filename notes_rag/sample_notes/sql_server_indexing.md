# SQL Server Indexing Notes

When a query on the fee_transactions table started taking 6+ seconds, the root
cause was a missing composite index on (account_id, transaction_date). SQL
Server was doing a full table scan because the WHERE clause filtered on both
columns but only account_id had an index.

Adding a composite index dropped the query from ~6.2s to ~180ms on a table
with roughly 40 million rows. Rule of thumb: if a WHERE clause filters on
multiple columns together, a single composite index in that column order
usually beats two separate single-column indexes, because SQL Server can
seek directly instead of scanning and intersecting.

Also worth checking: are we selecting more columns than we need? A covering
index (one that includes all selected columns) avoids a key lookup back to
the clustered index entirely.
