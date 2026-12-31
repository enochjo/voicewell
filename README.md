# Voicewell

Voicewell gives live captions and translation to people who share a room but not a language. Each person reads on their own phone, in their own language, what was said and who said it.

It runs at [voicewell.stream](https://voicewell.stream).

## Run it on your own machine

You can run Voicewell privately, for phones on the same Wi-Fi. There is no sign-in and nothing to pay us, and voicewell.stream has no part in it. Clone this repository, then run:

```
scripts/run-at-home
```

It asks a few questions, installs what is missing and shows a QR code. Scan that with your phone to host. Everyone else joins by the Invite link in the session. The first start downloads the speech models from Hugging Face, about 21 GB for the usual pair. Later starts ask it for nothing, and work offline unless your translator is on the internet.

**What it needs.** Linux on a 64-bit PC with an NVIDIA graphics card, or a Mac with Apple Silicon and macOS 14 or later. On NVIDIA the usual models need 16 GB of graphics memory, and the smallest, in 8 bits, about 8 GB. A Mac is offered the smallest: 8 GB of memory is enough for them in 8 bits, and 7 in 4 bits, counting about 3 for macOS and other programs. We tried those on an M1 with 8 GB, and haven't tried bigger ones on a Mac.

**What leaves your machine.** The sound goes only from the phones to it. On Wi-Fi or by Tailscale, nobody on the way can hear or read it. If you use an address of your own through a service that opens the encryption itself, such as a Cloudflare Tunnel, that service can hear the sound and read the words. For translation, the words go to Anthropic with your own key, or to any server you name that speaks OpenAI's API, which can run on the same machine. Such a program may send them on, as Ollama's cloud models do. Ollama also asks ollama.com for its list of models when it starts, unless `OLLAMA_NO_CLOUD=1` is set. You can also choose none, and everyone reads the words as they were spoken.

**If you translate with a model of your own.** Start its server, such as Ollama, before Voicewell. Voicewell waits until the model has translated a short sentence, which can take minutes the first time. If that fails, it says which setting to correct and stops. It keeps the model loaded during a session and for half an hour around it, so the graphics card needs memory for that model as well as the speech models.

**If a phone can't reach the page.** On Linux, let the port in its address through the firewall, usually 8443, such as with `sudo ufw allow 8443/tcp`. On a Mac, allow incoming connections when it asks. Then check that the phone is on the same Wi-Fi, and not on a guest network.

**The warning on phones.** Phones turn on the mic only over HTTPS, so your machine makes its own certificate, and each phone warns that it doesn't know it. Go on to the page all the same. If a phone still can't join, as some iPhones may not, open `/voicewell.crt` at the page's address and let the phone trust it. On an iPhone, that takes installing it in Settings and then turning it on in General, About, Certificate Trust Settings.

**Your own address.** If your machine has an HTTPS address, such as Tailscale's, there is no warning. Give that address when asked, and have it lead to `http://127.0.0.1:8443`, or to the port Voicewell shows if 8443 was taken. With Tailscale, that is `tailscale serve --bg 8443`.

Your answers, your Groups and the voices they remember are kept in the folder `own-machine`, which Git ignores. To be asked again, run `scripts/run-at-home --ask`.

**If someone else gets your Host link**, or you lose a phone that used it, stop Voicewell and run `scripts/run-at-home --new-host-link`. The old link then opens nothing, and every phone that hosted has to scan the new one.

## Contributing

Pull requests are welcome.

## Licence

Voicewell's code is under the [MIT licence](LICENSE). The models it downloads have [their own licences](https://voicewell.stream/about/#models).
