# 171. Languages are data behind one seam

Each language is one entry in the `languages` module (its codes, scripts, scoring unit, text clean-up and how far it is offered), and the rest of the app passes language codes around rather than naming languages. Adding a language is then an entry plus its test Clips, not new code paths; the cost is that an entry's facts need measuring before they are trusted.
