## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T11:24:09Z
- Candidate: 1b633e737798b6b351608c93c62f2c2b4c2dd58e
- Effort: medium
- Lenses: plan
- Lines: 26
- Digest: e3090ce01547ae3c

1. **P1.** The new theme bypasses drawing approval and quality verification. §5 lines 169-174 and 178. Path: A contributor builds and publishes `desktop` with a displaced click point, indistinct drawing or defective animation. Evidence: traced `tools/pack.py:20,145-152`, `tools/cursor_quality.py:117-128,192` and `tools/pack_inputs.py:29-39`. Only Mac and Windows 11 receive the drawn-theme approval and verification checks. Register `desktop` throughout that pipeline, create its design record, measurements and visual verdicts, and require the check to reject defective pixels, click points and animation frames.

2. **P1.** The threat model promises recovery the builder does not provide. §5 line 165. Path: A build is killed, runs out of disk space or encounters a locked file halfway through replacing the Windows exports. Evidence: traced `tools/cursors.py:160-192` and `docs/cursors.md:36`. Files are replaced individually with a pending inventory. Specify interruption, disk-full and sharing-violation behaviour, prohibit distribution of incomplete output, and prove recovery by retry without losing unrelated files. Either implement whole-set preservation or correct the stated guarantee.

3. **P1.** The Windows installation check excludes the fourth set. §5 lines 165, 174 and 178. Path: A visitor downloads the new Windows archive and installs a scheme with missing files or incorrect role assignments. Evidence: traced `.github/workflows/cursor-install.yml:42`, `tests/test_wincursor.py:161-165` and `docs/drawing.md:19`. Extend the threat model to disposable Windows installation and registry verification. Add `desktop` to the loader and installation matrices, verify all 17 registered paths and copied files from the actual archive, and demonstrate failure with a wrong assignment. §7 owns the subsequent one-step installer.

4. **P1.** The website can offer a fourth choice without delivering a working fourth set. §5 line 174. Path: A visitor selects Desktop, opens a pointer page, shares its address or returns to the gallery. Evidence: traced `tools/website.py:18,39,92-96,179-181`, `tools/browser/product.mjs:35-43` and `design/SPEC.md:8-21`. The folder lookup has only three entries, and the acceptance condition checks appearance alone. Require the fourth mapping and browser coverage for all 25 pointers, supported sizes, click points, high-density displays, keyboard and touch selection, address restoration, reduced motion, light and dark layouts, and functioning pages and downloads without scripts. Verify that existing choices retain their identities.

5. **P1.** Archive contents and release integrity have no fourth-set proof. §5 lines 174 and 178. Path: A visitor receives an incomplete Linux archive, incorrect PNG click coordinates, a mismatched Windows export or a download absent from the published checksums. Evidence: traced `tools/website.py:118-125`, `tests/test_site.py:74,95-99`, `SHA256SUMS:1-9` and `tools/release.py:86`. Extend archive verification to all twelve downloads, unpack and compare the new files, aliases, animation timing, licences and click points with their sources, load the Linux files independently, and verify the versioned checksums and published downloads. Preserve Adwaita and its notices unchanged.

6. **P2.** The build order requires a successful check before registration. §5 lines 172-174. Path: The implementer creates `cursors/desktop/src/` and runs the prescribed checkpoint. Evidence: traced `tools/pack.py:69-76,121` and `tools/check.py:111-114`. The unregistered directory fails catalogue validation. Register the theme before its first pack check, create `hotspots.json` and animation timing records, generate Windows and Xcursor outputs in the documented order, rebuild the manifest, then check the complete set.

7. **P2.** The size contract is unresolved. §5 lines 160, 172-174. Path: A user selects the new hand-drawn Linux theme at a scale introduced by §4. Evidence: traced `todo/01-cursors/TODO-01-cursors.md:39-40,148-152` and `docs/drawing.md:7`. §4 explicitly leaves Linux at five sizes until it is drawn here, but §5 neither depends on §4 nor specifies how the new set inherits its nine-size support. Define the exact sizes for each export and website surface, coordinate the dependency, and test native rendering and fallback at each size.

8. **P2.** The alias checkpoint can miss the entire new theme. §5 line 178. Path: A build omits one Desktop alias or maps a resize direction to the wrong drawing. Evidence: traced `tests/test_cursor_names.py:21-28,37-50,53-67,70-80`. The inventory, target tests and fixture explicitly enumerate the two existing drawn sets. Extend them to Desktop and prove that deleting a Desktop alias, swapping valid aliases or shifting a click point fails while the unchanged set passes.

9. **P2.** Counting drawings and comparing outlines does not establish usable or original artwork. §5 lines 169-173. Path: A contributor supplies 25 distinct shapes with an ambiguous resize direction, invisible edge, misplaced fingertip or jumping busy ring. Evidence: traced `design/SPEC.md:26` and `docs/drawing.md:7-19`. Require independent source artwork for all 25, recognition at 24 pixels on all four grounds, correct visual click targets at every size, and both 24-frame loops at 30 milliseconds with stationary click points and seamless wraparound. Record individual visual verdicts. GNOME Adwaita is the strongest direct alternative. To beat it here, require side-by-side proof of clearer small-size recognition and contrast with equally accurate targeting.

10. **P2.** Finished-work review and the adoption request occur in the wrong order. §5 lines 172-176. Path: The operator receives only four previews and Impossible OS receives a request before the deliverable has a commit to adopt. Evidence: traced `AGENTS.md:18-19` and the candidate's checkbox order. Publish every finished cursor on the existing private progress page in light and dark with its commit, then send the verified adoption commit and default recommendation. Record the request and resulting plan reference without changing the consumer's default locally.

11. **P3.** The governing documents still define three sets. §5 line 174. Update `AGENTS.md:13-16`, `design/SPEC.md:8,13`, the guides and generated descriptions to distinguish the new MIT Desktop set from GNOME Adwaita, including their respective sizes, installation choices and licences.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

- Planned: gap 1, registered in the whole approval and quality pipeline before it is drawn, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 2, the threat model says what the builder really does: pending, refused, finished by the same command, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 3, in the matrix of the installation check, with all 17 roles and a wrong one, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 4, the browser check covers the choice, the address, touch, keyboard, light, dark and still, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 5, twelve archives compared with their sources and in SHA256SUMS, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 6, registration first, then drawing, then the build, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 7, nine sizes and a dependency on §4, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 8, a missing name, two exchanged and a moved point fail the test of names, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 9, each of the 25 recognised at 24 on four grounds, with its own verdict, both rings without a jump, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 10, the page with commits first, the request to Impossible OS after it, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
- Planned: gap 11, AGENTS.md, the specification and the guides name four sets and both licences, in the corrected §5 of todo/01-cursors/TODO-01-cursors.md
