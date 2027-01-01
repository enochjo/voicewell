# 197. A session is written down before its GPU is rented, and it is rented once

RunPod can't tell a repeated ask from a new one, so asking again could rent a second GPU for one session. If its answer is lost, the Front desk looks for a GPU by the name it saved beforehand, and never asks for another. The cost is that a start may fail though a GPU was free.
