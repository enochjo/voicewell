from collections.abc import Mapping

SAID = (
    ("Ann", "Good morning everyone, shall we start?"),
    ("Bob", "Yes, I think we are all here."),
    ("Ann", "The train was late again this morning."),
)
SAID_AT_LENGTH = (
    ("Ann", "Good morning everyone, shall we start?"),
    ("Bob", "Yes, I think we are all here."),
    ("Cho", "Almost, Dana is parking the car."),
    ("Ann", "Then let us begin with the book."),
    ("Bob", "I finished it on the train yesterday."),
    (
        "Ann",
        (
            "Wonderful, because this chapter surprised me. Everything the grandmother remembered about the village "
            "turned out to belong to somebody else, and nobody had ever corrected her."
        ),
    ),
    (
        "Ann",
        (
            "Her daughter understood immediately, of course, but she waited until the funeral before saying anything "
            "to the neighbours."
        ),
    ),
    ("Ann", "That silence felt more honest than the apology."),
    ("Cho", "I cried at that part."),
    ("Bob", "Me too."),
    (
        "Cho",
        (
            "Although the translation sometimes sounded uncomfortable, especially whenever the brothers argued "
            "about their inheritance beside the harbour."
        ),
    ),
    ("Ann", "Which translation did you read?"),
    ("Cho", "The older one, from the library."),
    ("Bob", "Mine was the newer one."),
    (
        "Bob",
        (
            "Comparing them would be interesting, because the opening paragraph describes completely different "
            "weather, and afterwards the whole conversation seems friendlier."
        ),
    ),
    (
        "Bob",
        "Even the grandmother laughs there, which I never expected after reading your version of it.",
    ),
    ("Bob", "You will see, it changes everything about her."),
    ("Ann", "Let us compare them next week."),
    ("Cho", "Good idea."),
    ("Bob", "I can bring both."),
    ("Ann", "Perfect, thank you Bob."),
    ("Cho", "Who is choosing the next book?"),
)
THEN_SAID = (
    ("Bob", "It is my turn, I believe."),
    ("Ann", "Then surprise us again."),
)
MISHEARD_AS: Mapping[str, str] = {
    "Yes, I think we are all here.": "Yes, I think we are all near.",
    "Let us compare them next week.": "Let us compare them next weekend.",
    "I can bring both.": "I can bring boats.",
}
