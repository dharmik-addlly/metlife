# Approved web toolchain inputs

Before building `typescript-web.Dockerfile`, stage these operator-owned files here:

- `package.json`: exact approved versions of TypeScript, React, React DOM, Vite,
  Next.js, `@types/node`, `@types/react` and `@types/react-dom`.
- `package-lock.json`: the matching real npm lockfile resolved through JFrog.
- `npm-cache/`: the complete npm cache populated through that approved registry.

Prepare the cache on the target Linux architecture, including optional native packages
such as Next.js SWC and the bundler dependencies. Do not copy macOS node_modules into
a Linux image. Do not stage `.npmrc`, tokens, credentials, node_modules or application
source. All installation steps in this Dockerfile run without network access and fail
when a required package is absent. The staged inputs are ignored by Git.

Read `../../docs/build-runtime-profiles.md` for profiles and verification limits.
