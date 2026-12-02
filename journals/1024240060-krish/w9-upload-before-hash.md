# Week 9 : "Upload It First"

# Ordering the Deliverable Steps

## Error:

If the deliverable record reaches the API before the file
upload has finished, the server answers:

```
422 {"detail": {"code": "upload_not_found",
     "message": "No uploaded file was found for this deliverable. Upload it first."}}
```

## Relevant Context

Delivery has three steps: ask the API for a signed upload
address, `PUT` the file bytes to it, then submit the
object key and the file's SHA-256 so the server can
re-hash what it stored.  Started without waiting, the
upload and the submission race each other.

## Key Observation

The server checks that the object exists *and* that its
hash matches before it accepts the deliverable.  The
record must be sent only after the bytes have landed.
Hashing and uploading, however, do not depend on each
other and can run in parallel.

## Solution

`src/components/contracts/ContractActions.tsx`:

``` tsx
setStage('Preparing upload');
const ticket = await contractApi.uploadTicket(contract.id);
if (file.size > ticket.max_bytes) {
  setError(`The file must be at most ${formatBytes(ticket.max_bytes)}.`);
  return;
}
setStage('Uploading');
const [sha256] = await Promise.all([sha256Hex(file), contractApi.uploadFile(ticket, file)]);
setStage('Recording delivery');
onDelivered(await contractApi.submitDeliverable(contract.id, { object_key: ticket.object_key, sha256, ... }));
```

with the hash computed in the browser by WebCrypto
(`crypto.subtle.digest('SHA-256', ...)`).  The frontend
test *uploads to the signed address and submits the file
hash* checks the order of calls.

**Because**

`Promise.all` waits for both the hash and the upload, so
the deliverable record is only sent once the file exists,
and the size check fails fast before any bytes are sent.
