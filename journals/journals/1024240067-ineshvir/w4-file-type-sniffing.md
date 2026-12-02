# Week 4 : Trusting the Browser's File Type

# Magic Bytes, Not Content-Type

## Error:

A check on the request's `Content-Type: image/png`
accepts any file the browser labels as an image, and the
browser takes that label from the file *extension*.  Any
file renamed to `photo.png` would be stored and later
served as an image.

## Relevant Context

``` python
if upload.content_type not in {"image/jpeg", "image/png"}:
    raise UnsupportedFileType()
path = media_root / upload.filename
```

The naive version also used the original filename on
disk.

## Key Observation

Both the content type and the filename are chosen by the
client.  The first bytes of the file are not: a PNG starts
with `\x89PNG\r\n\x1a\n` and a PDF with `%PDF-`.

## Solution

`app/services/storage_service.py` reads the head of the
file and decides from that:

``` python
# Magic bytes, not the client-supplied content type. A browser will happily
# label a .exe as image/png; the first bytes of the file will not lie.
IMAGE_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
)
PDF_SIGNATURE = b"%PDF-"
```

and stores the file under a generated name:

``` python
# The client's filename is never used: it is attacker-controlled and can
# carry path separators or a second extension.
relative = f"{folder}/{uuid.uuid4().hex}.{extension}"
```

Anything else returns 415 `unsupported_file_type`, and
the size limit is enforced while streaming, not after.

**Because**

The stored extension comes from what the file actually
is, and no client-supplied name ever reaches the disk.
