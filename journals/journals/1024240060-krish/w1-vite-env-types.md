# Week 1 : TypeScript Did Not Know About import.meta.env

# Typing Vite's Environment

## Error:

Running the type check on the new React + Vite project:

```
src/services/apiClient.ts(10,31): error TS2339: Property 'env' does
not exist on type 'ImportMeta'.
```

## Relevant Context

The API client reads the backend address from a Vite
environment variable:

``` ts
const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/$/, '');
```

`npm run dev` worked, but `tsc --noEmit` (our CI gate)
failed.

## Key Observation

Vite injects `import.meta.env` at build time, but
TypeScript only knows about it if the project includes
Vite's client type declarations.  The dev server does not
type-check, which is why it looked fine.

## Solution

`src/vite-env.d.ts`:

``` ts
/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
```

**Because**

The reference pulls in Vite's types, and declaring our
own variable makes a typo such as `VITE_API_BASE_ULR` a
compile error instead of a silent `undefined`.
