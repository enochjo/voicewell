# Accounts

Each key lives only with the program that uses it, and nowhere else. A lost key is made again, never looked up. Claude's keys are its own, so any of them can be cancelled without touching the live server.

## The live server: Fly's secrets

On [fly.io](https://fly.io/apps/voicewell-front-desk/secrets). `_FrontDeskSettings` in `src/voicewell/front_desk/main.py` lists them, and the Front desk won't start without them all.

| Secret | Where it is made | What it must allow |
|---|---|---|
| `RUNPOD_API_KEY` | [RunPod](https://console.runpod.io/user/settings) | All: a restricted key can't run commands on a GPU |
| `CLOUDFLARE_API_TOKEN` | [Cloudflare](https://dash.cloudflare.com/profile/api-tokens) | Zone Read and DNS Edit for voicewell.stream, and Cloudflare Tunnel Edit for the account |
| `STRIPE_SECRET_KEY` | [Stripe](https://dashboard.stripe.com/test/apikeys) | A test key until launch |
| `STRIPE_WEBHOOK_SECRET` | [Stripe](https://dashboard.stripe.com/test/webhooks) | A webhook to `https://voicewell.stream/stripe` for `checkout.session.completed` |
| `GOOGLE_CLIENT_ID` | [Google](https://console.cloud.google.com/auth/clients) | A Web application in production, with `https://voicewell.stream`, `http://localhost` and `http://localhost:8080` as its JavaScript origins |
| `TIGRIS_HOME_BUCKET`, `TIGRIS_HOME_KEY_ID`, `TIGRIS_HOME_SECRET` | [Tigris](https://console.tigris.dev) | Editor of the bucket that holds the database's copy, and of no other |
| `OWNER_EMAIL` | | The owner's Google email |

## Rented GPUs: RunPod's secrets

On [RunPod](https://console.runpod.io/user/secrets), under exactly these names.

| Secret | Where it is made | What it must allow |
|---|---|---|
| `anthropic_api_key` | [Anthropic](https://console.anthropic.com/settings/keys) | Claude Haiku |
| `huggingface_token` | [Hugging Face](https://huggingface.co/settings/tokens) | Read |

## Deploys: GitHub's secrets

| Secret | Where it is made | What it must allow |
|---|---|---|
| `FLY_API_TOKEN` | Fly, under the app's Tokens | Deploy of this one app |

## Claude: the cloud environment

At [claude.ai/code](https://claude.ai/code), in the environment `voicewell`, whose network access is Full. Claude can use a network secret but never sees it, so a key goes there whenever it can.

| Network secret for | Where it is made | What it must allow |
|---|---|---|
| `api.runpod.io` | RunPod, as above | All |
| `api.machines.dev` | Fly, under the app's Tokens | Deploy of this one app, for `scripts/desk`. Made by `fly tokens create deploy`; its first word, `FlyV1`, goes in the secret's Prefix in place of `Bearer`, and the rest in its Token |

| Environment variable | Where it is made | Why Claude must see it |
|---|---|---|
| `HAIKU_API_KEY` | Anthropic, as above, with a low spending limit | No network secret reaches Anthropic, and the cloud hides any `ANTHROPIC_API_KEY` |
| `BENCHMARK_SHELF_KEY_ID`, `BENCHMARK_SHELF_SECRET` | Tigris, as a read-write access key of the bucket `voicewell-benchmark`, and of no other | Each request is signed with them |

The Mac holds no key.
