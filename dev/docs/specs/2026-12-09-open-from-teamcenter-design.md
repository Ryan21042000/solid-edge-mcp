# open_from_teamcenter - design (2026-12-09)

## Intent
The user wants the server to open a Teamcenter document by item ID (and revision) itself, instead of finding and
opening it in Solid Edge by hand. **Open only, nothing else** (user 2026-12-09). Whatever happens to the document
afterwards follows the existing rules (read tools on anything open; writes only with allow_editing; never saved).

## Goals
- `open_from_teamcenter(item_id, revision=None, file=None)` opens the document READ-ONLY in the running session.
- Default revision = the LATEST (user: "always pull the latest revision"); a given revision opens that one
  ("option for other revisions just in case").
- Always a FRESH copy from Teamcenter (user: "don't use cache, it can be deleted anytime"): the tool never opens
  a file just because it is already in the SEEC cache.

## Non-goals / anti-goals
- No check-out, check-in, revise, save, delete, workflow, project or Teamcenter-mode change - ever.
- No search by name / description, no BOM / where-used, no listing of the library.
- No offline variant (offline has no Teamcenter); no opening of local files.
- Failure = a document opened read-WRITE without the user knowing, or any Teamcenter call outside the allowlist.

## Constraints (from the spike, gotchas G63)
- Solid Edge always places Teamcenter files in the SEEC cache when it opens them (also by hand): "no cache" means
  "never rely on an existing copy", not "never touch the cache folder".
- `GetAllRevisions` CRASHED Solid Edge (heap corruption) - banned.
- The download returns no file list; an up-to-date file is not rewritten, but its `<file>.xml` sidecar is.
- `Documents.Open` has no read-only argument; the download's vbReadOnly does not make the open read-only.
- Safety rule today: `SolidEdgeTCE` is a hard ban (unit test greps for it). This tool lifts it for an ALLOWLIST only.

## Approaches
- **A. Download read-only, then open (CHOSEN by the user).** Exists-check, download a fresh copy, open the
  downloaded file with SE's read-only-open setting. Smallest allowlist; always current.
- B. Use the cached copy when present, download otherwise. Rejected: can open a stale revision; the user ruled the
  cache out.
- C. `CheckOutDocumentsFromTeamCenterServer(bOnlyDownload=True)`. Rejected: the check-out method; one wrong flag
  = a real check-out.

## Design
New module `se/tc_open.py` (the ONLY place that may touch `app.SolidEdgeTCE`); tool in `tools/` (document area);
ONLINE only (new POLICY action, refused offline with the usual message). Runs as a write job (`_write`: logged
to actions.log, never retried).

1. **Teamcenter on:** `GetTeamCenterMode()` must be True, else refuse.
2. **Revision:** given -> `DoesTeamCenterFileExists(item, rev)` must be True. Not given -> probe
   `DoesTeamCenterFileExists` on 1, 2, 3, ... then A, B, C, ... (each sequence stops after 2 misses); latest =
   the last numeric hit, else the last letter hit (~0.25 s per probe). Nothing found -> refuse, "item not found".
3. **File:** `GetListOfFilesFromTeamcenterServer(item, rev)`. `file` given -> must be in the list. Not given ->
   the one 3D document (.par / .psm / .asm); if none, the one .dft; if several candidates -> refuse and list them.
4. **Download:** `DownladDocumentsFromServerWithOptions(item, rev, file, "Latest Working", "", True, all_levels,
   level, [])` - part / sheet metal: top level (2); draft: first level (1, the linked model); assembly: all
   levels (0).
5. **Freshness:** path = `GetPDMCachePath()` + file; open only if the file exists AND `<file>.xml` was written
   during this download (mtime >= start - 2 s). Else refuse ("Teamcenter did not confirm a fresh copy").
6. **Already open** (checked BEFORE step 4, so a download never replaces a file under an open document): a
   document with that cache FullName is open -> no download, no open; reply "already open, not reloaded" with
   its name and read_only.
7. **Open read-only:** set global 89 (3D; 90 for .dft; also 95 / 96 = indirect files for assemblies / drafts) to
   True, `Documents.Open(path)`, restore every changed global in `finally`. Verify `doc.ReadOnly`; if False the
   reply says so plainly (warning, not silent).
8. **Reply:** name, full_path, item_id, revision, revisions_found, file, read_only, downloaded level, elapsed_s.

**Allowlist (only these SolidEdgeTCE members, by name):** GetTeamCenterMode, GetPDMCachePath,
DoesTeamCenterFileExists, GetListOfFilesFromTeamcenterServer, DownladDocumentsFromServerWithOptions.
Plus `Application.Get/SetGlobalParameter` for keys 89 / 90 / 95 / 96 only, always restored.

**Safety updates:** the grep test changes from "no SolidEdgeTCE anywhere" to "SolidEdgeTCE only in se/tc_open.py,
and only allowlisted member names there; GetAllRevisions / CheckOut* / CheckIn* / Revise* / SaveAs* / Delete* /
SetTeamCenterMode / ExecuteWorkflow nowhere". CLAUDE.md safety rule 1 + hard-ban list updated to name the
allowlist. Tool description stays generic (no company names).

## Left to the builder
- Unit tests with a fake app/tce: revision probing, file choice, freshness refusal, globals restored on error.
- Live test (ONLINE, user present): a part (done in the spike), then a draft and an assembly - levels 1 / 0 and
  the 90 / 95 / 96 read-only behavior are UNVERIFIED until then.
- Exact refusal wording; timing fields.
