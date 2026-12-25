# 193. Every program is a seam

Every program's public interface is its seam: its tests sit beside it, in one file named for it or, once that grows past what `lint/` allows, a folder of that name, and reach every program only through its interface, which `scripts/checks/seams.py` holds in Python. The tests play a whole program, such as the Front desk or a session, and not the modules inside it, so its inside can be redesigned while they stay as they are.

Code kept for tests that isn't a fake is a program of its own, behind its own seam: it gives back facts, and a test states what must hold of them. We rejected a central list of seams, which had to be kept in step with the files by hand and left such code no home, so what drew the Phone page grew to 2,301 lines inside one test's file and five parallel tickets conflicted; and a helper folder owned by a seam, which has no interface, so a test can reach anything in it.
