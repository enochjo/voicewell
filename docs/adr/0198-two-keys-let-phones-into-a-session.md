# 198. Two keys let Phones into a session, and each works until it ends

The Host's Phone gets in with the Host key, which the Phone page makes before it asks for a start. Everyone else gets in with the Guests' key, which the Invite link carries. The Front desk gives a session's GPU both as it starts. Each key works again and again until the session ends, so a Phone that lost its connection gets back in by itself.

The keys replace a pass that let the Host in once, an invite the GPU made, and a mark for each role, which the page, the Front desk and the GPU had to keep in step. A Phone says its key in its first message and never in an address, because addresses are logged. The Invite link holds it after the `#`, which a browser never sends. The cost is that a copied Host key lets someone in as the Host until the session ends, where a pass worked once.
