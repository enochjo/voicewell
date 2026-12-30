# 230. CTC 300M also hears with a faint hiss

CTC 300M can lose a whole clean sentence. It wrote nothing of an 11-second clip, though it wrote most of the first 10 seconds. The LLM then began from an empty draft and was stopped after 12 letters.

Length wasn't the cause, as the last 5.5 seconds alone gave nothing either. Nor were precision, loudness, or the letters it may write. A faint hiss brought the sentence back. So did a little silence after some cuts, but not all.

So CTC 300M hears each sound twice at once, as it is and with that hiss, and whichever gives more letters counts, live and at each pause. Always adding the hiss was tried on 4 clips. It got a few more Korean letters wrong.

The other Sizes hear each sound once, as it is. We haven't tried whether CTC 1B loses sound too.

Where CTC 300M still writes nothing, the LLM isn't asked and the turn goes. From an empty draft LLM 300M made up words for silence, noise, coughs and scraps of the clips. It never wrote what was said, save the start of that long sentence.

With the other Sizes the LLM is still asked then, as before, since we haven't tried whether it is right.

The cost: what CTC 300M can't hear at all is lost. A Korean clip cut in the middle of a word gave nothing with the hiss either.
