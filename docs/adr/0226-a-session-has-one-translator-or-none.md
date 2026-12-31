# 226. A session has one Translator, or none

Someone at home may not want Haiku: it needs a key, costs money and is sent every word. So a session is handed Haiku, any server that speaks OpenAI's `/v1/chat/completions`, or no Translator. voicewell.stream always hands over Haiku, as its Receipts use Haiku's prices.

One writer holds the prompts, and a Translator only fills in a form. Asking again and reading the form are written once.

Servers differ in what they take. So the first question asks for a JSON schema, a limit and no reasoning, and what a server refuses by name isn't sent again. The schema is also in the instructions, and the answer is found among any thinking or code fence.

A slow server loses captions, never the session. After 8 seconds readers are left with the words as heard, though a later caption still shows. After 60 a question is dropped, and once replaced it is withdrawn, so old work doesn't pile up.

With no Translator, each turn is settled by its sound and stands as written at once, in every language. Each Phone says once that the session isn't translated.

We rejected:

- **A Translator that always fails.** Bubbles blinked for up to 8 seconds, then carried a note.
- **Renaming Haiku's use in what a session says.** Saved records hold that name, and only Haiku is paid for. Other Translators say Haiku used nothing.

The cost: how well other models translate isn't measured.
