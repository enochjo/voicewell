#!/usr/bin/env bash
front_desk_app() { sed -n 's/^app = "\(.*\)"$/\1/p' fly.toml; }
