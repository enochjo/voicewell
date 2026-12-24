# 193. Every program is a seam, and a harness is a program

Every program's public interface is its seam: its tests sit in one file beside it, named for it, and reach every program only through its interface, which Biome's `noPrivateImports` and an import-linter contract hold. The tests play a whole program, such as the Front desk or a session, and not the modules inside it, so its inside can be redesigned while they stay as they are.

Code kept for tests that isn't a fake, such as the Harness that draws the Phone page, is a program of its own, behind its own seam: it gives back facts, and a test states what must hold of them. We rejected a central list of seams, which had to be kept in step with the files by hand and left the Harness no home, so it grew to 2,301 lines inside one test's file and five parallel tickets conflicted; and a helper folder owned by a seam, which has no interface, so a test can reach anything in it.
