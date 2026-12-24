# 174. Enrolled voices are rows in the Front desk's database

Each Enrolled voice is a row in the Front desk's database, so deleting a Group deletes its voices in the same step. A voice's version goes up at each change, and a session's change names the version it was made to. When two sessions, or a forget during a session, change one voice, the first change stands and the session that came later takes it over.

Each voice was a file of its own on the Home shelf before, written only if unchanged since it was read. That stopped changes being lost too, but the versions passed through three programs, and a Group's voices had to be deleted before the Group, in the right order.
