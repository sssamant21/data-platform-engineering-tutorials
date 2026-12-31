# Final publication and external-link follow-up — PASS with documented limitations

Evidence for PR #73, deployed merge commit `e4291b64e95d99f59af2455e5a1a9e3cf2b2ecb2`, Pages run [52841042781](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52841042781). Rechecked on December 30, 2026 (US Eastern).

- 842/842 reading pages and 7/7 homepages returned HTTP 200. All 849 HTML SHA-256 checksums matched the earlier audit.
- All 158 previously unverified external destinations were rechecked. 86 returned HTTP 200; the remaining 72 returned environment-restricted HTTP 403. Independent web lookup retrieved corresponding documentation content for all 72, including six redirects. This is evidence of content availability, not a fresh direct HTTP 200 for those URLs.
- Zero confirmed HTTP 404/410; no tutorial link edits were warranted. The two Oracle 23 references redirect to Oracle 26; the existing version references were preserved rather than silently rebaseline content.
- Previous full audit: 1,850 of 2,008 external destinations reachable; combined direct HTTP observations: 1,936 of 2,008. The 72 others have independent content evidence, not direct HTTP confirmation. Previous audit recorded 1,510 working internal destinations and 27,657 valid internal fragment references.
- No fresh interactive browser or physical-device test. Kafka runtime certification remains open, including Chapter 120 modeled production HOLD.

## Evidence files

- [Final recheck JSON](final-recheck.json) — per-URL attempts, independent lookup metadata, per-page HTTP result and SHA-256.
- [Original full PR #73 audit (gzip)](post-PR73-final-publication-audit.json.gz) — losslessly compressed, unmodified JSON; decompress with `gzip -dc`.

Original JSON SHA-256: `3854d1a1cdc8b26bbc62766de5ea363509d1d301ae006351bbb506f1d484a52e`.

QA-only archive outside website deployment path filters. Existing GitHub Pages deployment remains live.
