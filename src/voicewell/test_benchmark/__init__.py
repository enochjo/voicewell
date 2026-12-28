from typing import Never


def never_asked(*_given: object) -> Never:
    raise AssertionError("this job has no use for it")
