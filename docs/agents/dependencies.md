# Missing dependencies

Install what the work needs, without asking. If an install fails or is refused, say so in your session before you try another way.

## The project needs it

The code, tests or scripts import or run it: add it with `uv add` or `npm install`, and commit the manifest and lockfile. The pull request is the record, so file no issue.

## The machine needs it

A command-line tool, system library or browser: install it, then file one issue. If an open issue already names it, comment there instead.

- **Labels:** `environment`. Add `needs-triage` if the setup script still lacks it when you finish.
- **Body:** what was missing, what you needed it for, and the exact install command that worked.
- **Make it stick:** in Claude Code's cloud, once your work is done, propose adding that command to the environment's setup script with `update_environment`. Close the issue once the owner approves.
- **The repository is public:** leave out keys and the names of private hosts.
