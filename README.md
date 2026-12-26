# pocket-unreal
Runs Unreal Engine on a free GitHub machine, with no PC. Results are locked with `lock.pem` before they leave the machine, so only the owner can open them.
Setup: link Epic and GitHub, then save a classic token with only `read:packages` as the Actions secret `EPIC_TOKEN`.
A run starts when `run/request.json` changes, or from the Actions tab.
