# Week 6 : Resume Upload Rejected by the Server

# Multipart Boundaries

## Error:

Uploading a resume from the profile page failed with:

```
400 {"detail":"Missing boundary in multipart."}
```

## Relevant Context

The upload sent a `FormData` body, and the request helper
set a content type for it like any other body:

``` ts
headers['Content-Type'] = 'multipart/form-data';
await fetch(url, { method: 'POST', headers, body: formData, credentials: 'include' });
```

## Key Observation

A multipart body is split by a random *boundary* string
that must appear in the header:
`multipart/form-data; boundary=----WebKitFormBoundary...`.
Setting the header by hand replaces the one the browser
would have generated, so the server cannot find the
parts.

## Solution

`src/services/apiClient.ts` never sets a content type for
`FormData`:

``` ts
const headers: Record<string, string> = {};
// Never set Content-Type for FormData: fetch must add the multipart boundary.
if (body !== undefined) headers['Content-Type'] = 'application/json';
if (blob) headers['Content-Type'] = 'application/octet-stream';
```

**Because**

When `body` is a `FormData`, `fetch` writes the correct
header, boundary included, by itself.
