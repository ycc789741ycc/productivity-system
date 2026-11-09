# Decision records

Decisions that are costly to reverse or non-obvious to the next reader. An
accepted record is immutable apart from its status line: a changed mind is a
new record that supersedes the old one.

| # | Decision | Status |
|---|---|---|
| [0001](0001-keep-each-machines-shape-in-its-own-deploy-folder.md) | Each machine's shape lives in its own folder in deploy/, named by .machine | Accepted |
| [0002](0002-release-a-version-tag-built-on-the-machine.md) | A release is a version tag on master, built and rolled out on the machine that runs it | Accepted |
