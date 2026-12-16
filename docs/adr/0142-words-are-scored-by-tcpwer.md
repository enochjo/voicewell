# 142. Words are scored by tcpWER

Its headline is superseded by [ADR 172](0172-hearing-is-scored-in-words-or-characters.md) for languages scored in characters; for languages scored in words it stands.

The Benchmark's headline is the Word error rate as tcpWER counts it, the score CHiME-8 and NOTSOFAR rank meeting transcription by: a word is wrong if it is a substitution, deletion or insertion, given to the wrong Voice, or placed more than 5 s from when it was said. Changing the headline, its tolerance or its text clean-up makes old scores incomparable, so it takes a new ADR.

We chose this so our numbers mean what published meeting-transcription results mean, and because it counts the right person, which the goal puts first.
