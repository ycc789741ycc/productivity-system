# Runbooks

What to do when something breaks, or for an operational procedure: symptom or goal, the steps to
check, the steps to fix, and where to go next. There are no alerts yet, so each runbook here starts
from something the operator notices or decides to do.

| Document | Summary |
|---|---|
| [production-database.md](production-database.md) | Production's Postgres on the Mac: everyday checks, the one-time move from Neon, and restoring from a local dump or the Neon copy |
| [release-and-roll-back.md](release-and-roll-back.md) | Shipping a release to the compute machine, and getting back to the previous one when it goes wrong |
