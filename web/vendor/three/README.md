# Three.js browser preview runtime

- Upstream: [three.js](https://github.com/mrdoob/three.js)
- Version: 0.187.0 (npm package)
- License: MIT; see `LICENSE`.
- The local preview uses the Three.js ES module build and its core module, `GLTFLoader`, `OrbitControls`, and the two utility modules imported by `GLTFLoader`. It is vendored to keep the action preview independent of a CDN at runtime.

Only the modules required by this preview are included.
