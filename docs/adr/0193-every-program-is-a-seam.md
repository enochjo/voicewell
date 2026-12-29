# 193. Every program is a seam

Every program's public interface is its seam: its tests sit beside it and reach every program only through its interface, which `lint/import_graph.py` holds in Python. `pyproject.toml` names each interface that isn't a program itself, a port or a fake. The tests play a whole program, such as the Front desk or a session, and not the modules inside it, so its inside can be redesigned while they stay as they are.

Code kept for tests that isn't a fake is a program of its own, behind its own seam: it gives back facts, and a test states what must hold of them. Such code once had no home, so what drew the Phone page grew to 2,301 lines inside one test's file and five parallel tickets conflicted. We rejected a helper folder owned by a seam, which has no interface, so a test can reach anything in it.
