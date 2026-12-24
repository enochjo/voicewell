# 199. Saved data started afresh on 23 December 2026

The Accounts, Groups, Credits and Enrolled voices saved before the rebuild of December 2026 aren't read any more, so everyone signs in and makes their Groups again. The owner chose this on 23 December 2026, while Credits could be bought only with Stripe's test cards. The alternative was code that read the old tables, needed once and kept for good. All of it is left as it was, under names the new code never opens: the old database on the Front desk's disk (`voicewell.sqlite3`), and on the Home shelf its copy (`front-desk/database.sqlite3`) and a file for each Enrolled voice, in its Group's folder under `voices/`. So the old voiceprints stay there until the owner deletes them.

What is saved from then on is kept. Saved records are found by the names of their class and fields, so renaming one makes the old ones unreadable, and a new field needs a default.
