# Demo video source

The demo video (`docs/giftline-demo.mp4`, 3:41) is a [HyperFrames](https://hyperframes.heygen.com) composition built from real screens of a fresh Giftline install.

1. Install Giftline (`python3 install.py`) and leave it running.
2. In a HyperFrames project (`npx hyperframes init demo --example blank`), copy `gsap.min.js` from the `gsap` npm package into `demo/assets/`.
3. Capture the screens: `node shots.mjs <chrome> demo/assets <user> <password>` and `node portal.mjs <chrome> demo/assets <user> <password>` (Chrome from `npx hyperframes browser path`, user and password from `.env`). Save the `/giftline/swap-desk` and two `/giftline/next-lot` answers as `swapdesk.json`, `fefo21.json` and `fefo14.json`, and crop `production.png` to `production-crop.png` (1240x340 from the top left).
4. `python3 make.py` writes `demo/index.html`; then `npx hyperframes render`.

The video has captions and no voice track, so a narration can be laid over it.
