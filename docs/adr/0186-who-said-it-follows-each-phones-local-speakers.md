# 186. Who said it follows each Phone's Local speakers

Each Phone's diarizer tells apart the people in its own audio (Local speakers), and one learned Voice decision links them into Voices across Phones, Enrolled voices included, from how alike their pooled voiceprints sound and how much speech each holds. The decision is asked again as a Local speaker's speech grows, so a wrong early guess can move later, with its lines.

We chose this over deciding each short turn by its own voiceprint, which split one person into many Voices, as a voiceprint from under a second of speech is too fuzzy to tell people apart. We also dropped subtracting each Phone's average voice ("room removal"): where one person does most of the talking, it erases that person's voice.

Three smaller choices follow published work. A word heard while the Diarizer marks nobody goes to whoever was last heard rather than being dropped, much as in [DiarizationLM](https://arxiv.org/abs/2401.03506). Nothing in the decision assumes that whoever was talking goes on talking, because such a rule, [when learned from data](https://arxiv.org/abs/2310.02732), went to zero. And a Local speaker may move at any time, not only in its first seconds, because sorting again with all the evidence [removed 3 to 14 times more wrong labels](https://arxiv.org/abs/2611.31735) than waiting 5 seconds before deciding.
