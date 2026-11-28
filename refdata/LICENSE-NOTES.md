# Reference font licensing

Every reference face's licence is recorded per face in `refdata/fonts.yaml` -- `licence:`, `licence_url:` and, where the terms need saying, `licence_note:`. That manifest is the one tracked file that names a face; this note refers to the faces by role.

- **The open faces** (`OFL-1.1`, `Apache-2.0` and the other permissive licences the manifest records) are fetched by `tools/fetch_fonts.py`. Their licences would allow redistribution; the repository stores none of them anyway, because no font binary is ever tracked (`.gitignore`). The OFL drop-in face is one of these.
- **The two proprietary drop-in faces** (`licence: proprietary`) are copied from a local macOS installation for LOCAL MEASUREMENT ONLY. Do NOT redistribute, do NOT commit to any public repository.

Extracted numeric metrics (`refdata/metrics/`) are facts and fine to keep.
