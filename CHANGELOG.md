# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.0]

### Security
- Raised the `msgpack` floor to `>=1.2.3` (Unpacker reuse out-of-bounds read, and a memory leak when `strict_map_key` fails) and refreshed `uv.lock` to `msgpack` 1.2.4 and the transitive `anyio` 4.14.2 (TLS stream certificate name check, and a process-pool stderr hang).

### Changed
- **`.env` is no longer read implicitly.** `Cachetronaut()` used to load `.env` from the current working directory on every construction, so an unrelated project's `.env` could pick the database path. Environment variables (`CACHE_*`) are still read. Pass `env_file=` to load a file.

### Added
- `owner_only=` (or `CACHE_OWNER_ONLY=true`) creates the database with mode `0600` and its new directory with mode `0700`, and tightens an existing database and its sidecar files. It narrows existing files by path without opening them, so locks held by other connections in the process stay in place. It refuses symlinked sidecar files, sets POSIX mode bits only (ACLs are left alone), and raises `NotImplementedError` on Windows.

### Fixed
- The CLI no longer opens a database at import time to discover its commands. `cachetronomy --help` no longer creates `cachetronomy.db` in the working directory, and `--db-path` is the only database a command opens.

## [0.4.1]

### Security
- Raised dependency floors to pull in upstream fixes flagged by Dependabot:
  `python-dotenv>=1.2.2` (symlink follow in `set_key`, CVE-2026-28684) and
  `orjson>=3.11.6` (unbounded recursion on deeply nested JSON, CVE-2025-67221).
- Refreshed `uv.lock` so transitive `idna` (>=3.17, CVE-2026-45409) and
  `pygments` (>=2.20.0, CVE-2026-4539) resolve to patched releases, and the dev
  `pytest` floor moved to `>=9.0.3` (CVE-2025-71176).

## [0.4.0]

### Fixed
- **Expired entries are no longer served.** `get()` returned stale data after
  deleting an expired entry in non-CLI mode; it now returns the `default`.
- **In-memory `max_items` eviction now works.** The cap was bypassed because the
  async eviction coroutine was never awaited, and the active profile's
  `max_items_in_memory` was never propagated to the in-memory store.
- **In-memory entries now respect TTL.** A still-resident expired entry is
  treated as a miss instead of being served stale.
- **Pydantic results from the persistent store no longer raise.** `get()` passed
  the model positionally to `deserialize()`, whose `model_type` is keyword-only.
- **The `@cache` decorator works on a freshly-constructed client** (previously
  raised `AttributeError: time_to_live` before any profile was applied).
- `clear_by_tags` no longer re-runs the same delete once per matched key.
- `delete_many` returns the number of keys that actually existed, not the input
  length.
- `import cachetronomy` no longer hard-fails where uvloop has no wheels
  (e.g. Windows); the accelerator is now optional and guarded.
- `serialization`'s msgpack loader round-trips `str` input via `latin-1`.
- Removed deprecation/portability warnings (`uvloop.install()`, an un-awaited
  `BatchLogger` coroutine) and a Python 3.13-only import in `protocols.py`.

### Added
- **`None` is now cacheable.** `get()` gained a `default` parameter; pass a
  sentinel to distinguish a genuine miss from a cached `None`. The decorator,
  `get_many`, and `get_or_compute` use this internally.
- `health_check()` reports a real `degraded` status under memory pressure and
  uses an efficient `COUNT(*)` instead of fetching all keys.
- `cachetronomy.__version__`.
- GitHub Actions CI (pytest matrix on 3.10–3.13 + ruff).
- `AGENTS.md` contributor guide and a regression test suite.

### Changed
- `get_or_compute` is documented as a read-through helper; it does **not**
  provide cache-stampede protection (the previous docs over-claimed this).
