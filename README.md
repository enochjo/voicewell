# Voicewell

Voicewell gives live captions and translation to people who share a room but not a language. Each person reads on their own phone, in their own language, what was said and who said it.

It runs at [voicewell.stream](https://voicewell.stream).

## Run it on your own machine

You can run Voicewell privately, for phones on the same Wi-Fi. There is no sign-in and nothing to pay us, and voicewell.stream has no part in it. Clone this repository, then run:

```
scripts/run-at-home
```

It runs on a Mac with Apple Silicon, or on Linux with an NVIDIA graphics card. The script asks a few questions, downloads the speech models and shows a QR code. Scan that with your phone to host. Everyone else joins by the Invite link in the session.

Phones warn that they don't know your machine. Go on to the page all the same.

The sound stays between the phones and your machine. To translate, the words go to Anthropic with your own key, or to a language model you run yourself.

Each start asks again, and Enter keeps your last answer.

## Contributing

Pull requests are welcome.

## Licence

Voicewell's code is under the [MIT licence](LICENSE). The models it downloads have [their own licences](https://voicewell.stream/about/#models).
