import sys

from voicewell.shared.locks import taken_while_open

if __name__ == "__main__" and not taken_while_open(int(sys.argv[1])):
    sys.exit(
        "Voicewell is already running here, so nothing was changed. Stop it with Ctrl-C where it runs, then run this again."
    )
