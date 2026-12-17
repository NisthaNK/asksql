---
name: review
description: Review my code changes without rewriting them. Use when I type /review.
disable-model-invocation: true
---
Review my uncommitted changes (git diff, git status) or the files in $ARGUMENTS.
1. One-line verdict: ready to commit / needs fixes.
2. Problems by severity: Bug, Security, Design, Style. For each: file:line, what, why, a hint. No rewritten code.
3. Check AskSQL safety rules if SQL or DB is touched.
4. One thing I did well.
5. One concept to read about.
6. A suggested commit message.
