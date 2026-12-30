# Bugs

Every bug found on `main` gets a GitHub issue, so the owner can see where bugs gather and fix what causes them for good. A bug fixed within the hour counts as much as one left open.

A bug is behaviour on `main` that breaks what the app, a script or a test promises. A mistake made and corrected on an unmerged branch is not one.

## File it

1. **Look for it first**, among open and closed issues: `gh api 'repos/enochjo/voicewell/issues?labels=bug&state=all&per_page=100&page=1'`, and each page after it until one comes back empty. The same cause is the same bug, even where it shows differently.
2. **If it is there**, comment with what you saw and where. If it was closed as fixed, reopen it: a bug that returns is the strongest sign that its fix was not enough.
3. **If it is new**, create an issue with the body below and these labels:
   - `bug`.
   - The `area:` label of the code that holds the cause, not of where the bug showed. Leave it off if the cause is unknown, or is in code that no `area:` label covers.
   - `needs-triage`, if you are not fixing it now.
4. **If you fix it**, write `Fixes #<n>` in the pull request's body, so that merging closes the issue. Bring the issue's cause and area up to date with what the fix taught you.

Then go back to your task. Filing a bug does not mean you have to fix it.

## The body

```markdown
**What went wrong:** what a person or a program saw, and what should have happened.
**Cause:** the mistake in the code, or "Unknown", with your best guess marked as a guess.
**Where:** the files and functions that hold the cause.
**Found by:** a person, a test, a review, or reading the code.
**Would have prevented it:** the type, lint rule, test or design that makes this kind of bug impossible or caught, or "Unknown".
```

## The repository is public

- Tell the owner about a security hole in your session, and leave it out of GitHub.
- Describe what people said, their names, keys and session addresses in general words, and trim logs to match.
