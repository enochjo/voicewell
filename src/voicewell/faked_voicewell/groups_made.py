from collections.abc import Mapping, Sequence

__all__ = ["GROUP", "MANY_GROUPS", "REMEMBERED"]

GROUP = "Book club"
MANY_GROUPS = (
    "Family",
    "Work",
    "Neighbours",
    "Choir",
    "Running club",
    "Korean class",
    "Parents",
    "Old friends",
    "Climbing",
    "Volunteers",
    "Film night",
    "Cousins",
    "Garden",
    "Chess",
    "Book swap",
    "Cooking",
    "Hiking",
    "Football",
    "School run",
    "Band",
    "Study group",
    "Travel",
    "Flatmates",
    "Office",
)
REMEMBERED: Mapping[str, Sequence[str]] = {
    GROUP: ("Ann", "Bob", "Cho", "민준", "Alexandria Papadopoulos-Montgomery"),
    "Neighbours of the old harbour on Saturdays": (
        "Dana",
        "Eun-ji",
        "Femi",
        "Grandmother",
        "Hiro",
        "Ines",
        "Jonas",
        "Klara",
        "Lars",
        "Mum",
        "Noor",
        "Olu",
    ),
}
