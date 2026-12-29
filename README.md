# Voicewell

Voicewell gives live captions and translation to people who share a room but not a language. Each person reads on their own phone, in their own language, what was said and who said it.

It runs at [voicewell.stream](https://voicewell.stream).

## How it works

- **The Phone page** (`phone_page/`) records what a phone hears and shows the captions.
- **The Front desk** (`src/voicewell/front_desk/`) is the website. It signs people in, takes payments and rents a GPU for each session.
- **A session** (`src/voicewell/session/`) runs on that GPU. It works out the words and who said them, and has Claude Haiku translate them.

`GLOSSARY.md` defines the project's words, and `docs/adr/` records its decisions.

## Contributing

Pull requests are welcome, though not every one is merged. For a large change, open an issue first, so that you don't spend time on something that doesn't fit.

For help or to report a security problem, write to [support@voicewell.stream](mailto:support@voicewell.stream).

## Licence

Voicewell's code is under the [MIT licence](LICENSE). The models it downloads have [their own licences](https://voicewell.stream/about/#models).
