# 217. What decides on a session never waits

A session waits for the Translator, the speech models, the Front desk and timers. Meanwhile someone talks on, changes language or leaves. Code that waited and decided at once met this halfway through, and each handler had to remember all that followed. Five bugs came of forgotten cases. One threw a Phone out.

So `src/voicewell/session/conversation.py` and what it holds decide, and never wait. They are told what happened, change what they know, and work out from that what to ask and what each Phone should know. It is told only what is new to it. All that takes time is asked through `Asks`, and its answer is one more thing that happened. A question and its limit stop together. `Session` does the waiting.

`played_orders` plays every short order of events and thousands of long ones. Its test works out what each Phone is owed from the events alone, as the session's answers would hide its mistakes. Hearing, connections and the page stay out.

A class that waits keeps no changing fact, in any program. Lint holds that, except for adapters, code that plays, and the tasks and signals a class waits on.

We rejected locks, as one slow answer would hold up every reader, and one keeper for all that is known of a turn, as its words, voice and captions change for different reasons.

The cost is that following a question to its answer takes two functions.
