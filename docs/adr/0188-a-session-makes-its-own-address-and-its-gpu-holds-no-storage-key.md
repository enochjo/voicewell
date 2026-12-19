# 188. Each session gets its own address, and its GPU holds no storage key

Each session gets its own Cloudflare tunnel and address under voicewell.stream, made at its start and removed at its end, so several sessions can run at once; RunPod's own proxy was rejected because it drops connections after 100 seconds. The GPU reaches its Group's Enrolled voices through the Front desk, because Tigris can't make a key limited to one Group's files.
