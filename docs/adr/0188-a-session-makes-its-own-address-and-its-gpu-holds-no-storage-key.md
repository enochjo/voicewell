# 188. Each session gets its own address, and its GPU holds no storage key

Each session gets its own Cloudflare tunnel. We rejected RunPod's own proxy, because it drops connections after 100 seconds.

The GPU asks the Front desk for its Group's Enrolled voices, with a secret that only this session has, so a GPU never holds a key that opens another Group's.
