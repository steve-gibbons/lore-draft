# PQC transition readiness review — author-signature trust path

**Date:** 2027-01-01  
**Status:** candidate research note; not an accepted LORE decision  
**Scope:** public LORE draft's OpenPGP author-signature and trusted-signer path  
**Related private work:** the private `lore` repository's `WORKBENCH/PQC-TRANSITION-2026-12-30/ASSESSMENT.md`

## 1. Executive finding

The public LORE draft's current author-authentication design is an experimental OpenPGP test harness built around an Ed25519 author key, detached `.asc` signatures, and a trusted-signer registry. It is not a PQC design and must not be described as post-quantum ready.

The current key is an OpenPGP version-4 key with a 160-bit (40-hex-character) fingerprint. The public `TOOLS/lore_verify_author_sig.py` delegates cryptographic verification to the installed `gpg` executable. The repository's own documents label this trust infrastructure experimental/provisional and explicitly call for stronger key custody, rotation, revocation, and multi-party controls.

This note does not propose replacing the accepted identity decision, generating or importing keys, modifying the trusted-signer registry, or re-signing historical artifacts.

## 2. Observed repository state

- `KEYS/steve-gibbons-D9B04B5C.asc` is present and is the public OpenPGP key referenced by `KEYS/README.md`.
- `KEYS/README.md` identifies the primary key as Ed25519 and gives a 40-hex-character fingerprint. The trusted-signer registry contains 40-hex-character entries and documents a 40-hex format.
- `DECISION-AUTH-IDENTITY.accepted.md` records the layered Option C design: detached content signatures are the source of truth; signed commits are defense-in-depth; delegation is planned/deferred.
- `TOOLS/lore_verify_author_sig.py` invokes GnuPG and compares signing-key fingerprints and signer lineage with the registry. Its signer-fingerprint parsing accepts strings of 40 or more hexadecimal characters; the registry loader itself does not enforce a fixed fingerprint length.
- `.github/workflows/validate.yml` imports public keys if `KEYS/*.asc` exists and invokes the strict author-signature gate.
- The public repository describes the mechanism as an experimental/provisional test harness, not production trust infrastructure.

These observations describe repository files. They do not establish that the deployed verifier environment supports PQC OpenPGP signatures, that the CI gate has exercised a real signature on every relevant artifact, or that the key is held by the legitimate author.

## 3. Current standards implications

### 3.1 Government migration priorities

The 2026-12-30 USG Follow-Up Joint Statement prioritizes DSA, deprecated IKE DH groups 22/23/24, pairing-based ECC, and prime-field ECC other than P-384/P-521, including P-256 and Ed25519. DSA, the named deprecated DH groups, and pairing-based cryptography are the most urgent immediate-mitigation categories. The ECC category requires accelerated migration.

Ed25519 is therefore a current migration dependency for LORE's author-signature path. P-384/P-521 are interim classical choices, not a post-quantum end state.

### 3.2 OpenPGP version 6 and fingerprints

RFC 9580 defines OpenPGP v4 fingerprints as 160 bits (20 octets / 40 hexadecimal characters) and v6 fingerprints as 256 bits (32 octets / 64 hexadecimal characters).

RFC 9980 defines PQC algorithms and composite signature schemes for OpenPGP. In particular, its composite ML-DSA + EdDSA key and signature packet formats require v6 keys and v6 signatures. RFC 9980 also defines standalone SLH-DSA signature algorithm code points.

The distinction between **hybrid** and **PQC-only** matters. RFC 9980's ML-DSA+EdDSA composite requires both component signatures to validate; the EdDSA component remains classical (Ed25519 or Ed448). It is therefore a hybrid/transition signature, not a PQC-only signature. RFC 9980's standalone SLH-DSA signature option does not retain an ECC signature component, but has materially larger signatures and slower signing. For encryption/key establishment, RFC 9980 similarly defines ML-KEM+X25519 and ML-KEM+X448 composite KEMs; those retain classical ECC components. X25519 is not named in the USG statement's examples, but should be assessed under its broad ECC transition language and protocol-specific guidance. Do not describe either composite as eliminating the classical ECC dependency.

Consequences for LORE:
- A v4-only registry format description is insufficient for future v6 OpenPGP keys.
- Any verifier, signer registry, artifact schema, key-import path, and test fixture must preserve the full versioned fingerprint and distinguish key version from algorithm.
- Historical v4 signatures must remain verifiable; no silent rewriting or re-signing of historical evidence is acceptable.
- A v6 fingerprint is not itself proof of PQC: the actual key algorithm and signature profile must also be checked.

### 3.3 Tooling and protocol fit

The private LORE assessment found that the inspected GnuPG 2.5.25 release notes document ML-DSA signing/verification in `gpgsm` for CMS/S/MIME, but do not document OpenPGP PQC signature creation/verification in `gpg`. RFC 9980's existence therefore does not make the current GnuPG-based detached OpenPGP `.asc` workflow a drop-in PQC implementation.

Do not substitute CMS/`gpgsm` signatures for the current OpenPGP detached-signature contract without an explicit format, interoperability, verifier, and governance decision.

## 4. Required migration work before any PQC claim

1. Establish an interoperable OpenPGP PQC implementation that can create and verify the selected RFC 9980 signature profile across the actual author and CI toolchains.
2. Determine whether the intended signature profile is composite ML-DSA + EdDSA (hybrid, retaining a classical ECC signature) or standalone SLH-DSA (PQC-only signature); assess NIST transition implications, security level, provider support, signature size/performance, and ecosystem compatibility.
3. For any OpenPGP encryption use, separately evaluate RFC 9980's ML-KEM+X25519 / ML-KEM+X448 hybrid KEMs and their residual classical ECC dependency; do not assume they satisfy a PQC-only end state.
3. Define how v6 fingerprints, key version, algorithm identifiers, signer role, and root lineage are represented in the trusted-signer registry and artifact provenance.
4. Define key custody, hardware protection, backup/recovery, rotation, revocation, delegation, and multi-party controls independently of the algorithm choice.
5. Test detached signature creation and verification across independent implementations, including malformed keys, invalid signatures, unknown signers, wrong roles, wrong lineage, altered artifact bytes, and rollback/historical cases.
6. Establish reproducible CI key distribution and explicit keyring isolation. A registry fingerprint is not public-key material, and ambient user keyrings are not a reproducible trust source.
7. Preserve all existing historical Ed25519 signatures and validation evidence. Define a coexistence and cutover policy; do not silently re-sign or rewrite old artifacts.
8. Keep the mechanism marked experimental until the owner accepts a tested architecture and the relevant governance, custody, and operational requirements are satisfied.

## 5. Related repositories and inherited dependency

- Private `steve-gibbons/lore` has a separate PQC assessment and a follow-up CI-observability record. Its current author-signature path also depends on Ed25519 and GnuPG/OpenPGP; its own assessment records unresolved key-distribution and CI-verification questions.
- `steve-gibbons/ai-perspectives` and `steve-gibbons/ai-perspectives-public` both use a `lore` submodule pointing to `steve-gibbons/lore-draft`. Their README governance explanation describes the detached OpenPGP signature path. Their own transformation pipeline uses SHA-256 for provenance; SHA-256 is not the public-key migration issue identified here.
- Those deployment repositories currently describe their decision records as proposed and pending author signature. No claim is made that they currently contain accepted signed artifacts requiring an immediate re-sign.

Any public release of a migrated LORE design must be author-governed and coordinated with submodule consumers; this candidate note alone does not authorize publication or submodule updates.

## 6. Owner decisions still required

- Which interoperable OpenPGP PQC signature profile should be evaluated and potentially adopted?
- Is the current OpenPGP detached-signature container to be retained, or is a separately versioned signature envelope acceptable?
- What is the target key-custody and recovery model?
- What coexistence period and historical-verification policy should govern transition?
- When, if ever, should the public draft and its pinned submodule consumers receive the migration?

## 7. Sources

- USG Follow-Up Joint Statement on Post-Quantum Cryptography (2026-12-30): https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4687735/usg-follow-up-joint-statement-on-post-quantum-cryptography/
- NIST Cryptographic Algorithm Transitions: https://csrc.nist.gov/Projects/crypto-transitions
- RFC 9580, OpenPGP (2024): https://www.rfc-editor.org/rfc/rfc9580.html
- RFC 9980, Post-Quantum Cryptography in OpenPGP (2026): https://www.rfc-editor.org/rfc/rfc9980.html
- NIST FIPS 204, ML-DSA: https://csrc.nist.gov/pubs/fips/204/final
- NIST FIPS 205, SLH-DSA: https://csrc.nist.gov/pubs/fips/205/final

## 8. Candidate OpenPGP implementation evaluation — rPGP 0.23.1

A current implementation candidate is available for evaluation; this is a research lead, not an accepted LORE architecture decision.

The upstream [rPGP](https://github.com/rpgp/rpgp) project publishes the Rust crate `pgp` version 0.23.1 (2026-12-23) and states that RFC 9980 support is enabled by the `pqc` feature. Its implementation-status document marks v6 key generation/import/export and RFC 9980 ML-DSA, SLH-DSA and ML-KEM support. Its `tests/pqc.rs` includes ML-DSA-65+Ed25519 v6 key fixtures and signed-message generation/verification, positive/negative detached-signature verification, and standalone SLH-DSA detached-signature verification.

This is a more concrete RFC 9980 signature implementation candidate than the current GnuPG 2.5.24/2.5.25 release notes, which document RFC 9980 ML-KEM encryption support but do not document ML-DSA detached-signature generation/verification. rPGP is a low-level Rust library, not a drop-in GPG CLI replacement; it leaves higher-level OpenPGP semantics to the application.

Important constraints:
- Composite ML-DSA+Ed25519 retains classical Ed25519. Standalone SLH-DSA is the PQC-only signature option in RFC 9980; benchmark size and performance before selecting it.
- rPGP's security-status document identifies a known Marvin/side-channel issue in its RSA dependency. Any LORE integration must enforce an explicit algorithm allowlist and reject RSA/legacy algorithms rather than relying on library parse capability.
- The listed rPGP security audits date from 2024 and predate the RFC 9980 implementation; they are not an independent audit of the PQC feature.
- rPGP's `deny.toml` still ignores RUSTSEC-2025-0144 for `ml-dsa`, while its current `Cargo.lock` pins `ml-dsa 0.1.3` and the advisory lists `0.1.0-rc.3` and later as patched. This appears to be a stale exception, but must be confirmed by running `cargo deny`/`cargo audit` against the exact release/lockfile.
- A LORE prototype must test detached-signature generation, verification, wrong-key/artifact failures, downgrade rejection, v6 fingerprints, and independent implementation interoperability. rPGP self-tests alone are not interoperability evidence.

Recommended next step: evaluate rPGP 0.23.1 with the `pqc` feature in a disposable prototype, without changing the accepted signer, production trust registry, or pinned LORE submodule. Keep all key-custody, trust-root, rotation/revocation, rollback, and profile decisions with the owner.

No dependency, key, signature, accepted decision, or release artifact is changed by this research note.

**Upstream references:** [rPGP repository](https://github.com/rpgp/rpgp) · [RFC 9980 implementation overview](https://github.com/rpgp/rpgp/blob/main/docs/openpgp.md) · [implementation status](https://github.com/rpgp/rpgp/blob/main/docs/IMPL_STATUS.md) · [PQC tests](https://github.com/rpgp/rpgp/blob/main/tests/pqc.rs) · [security status](https://github.com/rpgp/rpgp/blob/main/docs/SECURITY_STATUS.md) · [Cargo.lock](https://github.com/rpgp/rpgp/blob/main/Cargo.lock) · [RustSec RUSTSEC-2025-0144](https://rustsec.org/advisories/RUSTSEC-2025-0144.html) · [GnuPG 2.5.25 release notes](https://lists.gnupg.org/pipermail/gnupg-announce/2026q4/000518.html).

### RNP 0.19.0-rc.2 — CLI-first candidate

RNP is a second, and potentially more direct, candidate for LORE because it provides both an OpenPGP CLI and a library. The upstream RNP 0.19.0-rc.2 prerelease (2026-12-24) implements RFC 9580 v6 and RFC 9980 ML-KEM, ML-DSA and SLH-DSA, enabled by default when the crypto backend supports them.

Relevant capabilities documented upstream:
- `rnp --sign --detach --armor` creates detached ASCII-armored signatures; `rnp --verify` verifies detached `.sig` or `.asc` files with an explicit `--source`.
- `rnpkeys --generate-key --alg SLH-DSA-SHAKE-128s` can generate a standalone SLH-DSA v6 signing key. It also supports the RFC 9980 composite ML-DSA algorithms.
- `rnp --capabilities` reports algorithm availability, backend/build gates, and policy status; `rnp --explain-policy` explains action-specific decisions; `rnpkeys --audit` audits keyrings.
- The security profile is action-aware: signing, verifying, encryption, decryption and key generation can have different rules. The project documents legacy SHA-1 signatures as insecure for new signing while preserving verification of existing data.
- RNP supports GnuPG-style keyring layouts and documents a dual detached-signature release workflow, producing classical `.asc` and PQ `.pq.asc` signatures.

Build/runtime constraints:
- PQC requires Botan 3.10+ or OpenSSL 3.5+; `ENABLE_PQC=Auto` turns it on when the backend exposes the required algorithms.
- The current PQC-capable release is still a **prerelease**: v0.19.0-rc.2. GitHub's latest stable release remains v0.18.1, which predates RFC 9980 support. Do not treat the prerelease as production-ready without target-platform testing and owner approval.
- The 0.19.0-rc.2 release line needs testing against LORE's exact detached-signature contract, keyring format, CI platform and historical Ed25519 artifacts. Do not assume command-line similarity makes it a drop-in replacement.

**Assessment:** RNP is the first CLI candidate to prototype because it most closely matches LORE's current GPG subprocess model and includes algorithm-policy reporting. Test standalone SLH-DSA as the PQC-only option; evaluate ML-DSA+Ed25519 only if the owner accepts a hybrid profile. Keep rPGP 0.23.1 as a Rust-library alternative if RNP packaging or prerelease status is unacceptable. No implementation is selected.

**RNP upstream references:** [0.19.0-rc.2 prerelease](https://github.com/rnpgp/rnp/releases/tag/v0.19.0-rc.2) (the latest stable release remains [v0.18.1](https://github.com/rnpgp/rnp/releases/tag/v0.18.1)) · [RNP 0.19 feature overview](https://www.rnpgp.org/blog/2026-12-11-rnp-openpgp-for-everyone/) · [RNP CLI manual](https://github.com/rnpgp/rnp/blob/main/src/rnp/rnp.1.adoc) · [key-management manual](https://github.com/rnpgp/rnp/blob/main/src/rnpkeys/rnpkeys.1.adoc) · [security profile](https://github.com/rnpgp/rnp/blob/main/docs/security.adoc) · [crypto-backend requirements](https://github.com/rnpgp/rnp/blob/main/docs/crypto-backends.adoc) · [RNP security and release signing](https://www.rnpgp.org/security/).

## 9. Limitations

This is a static repository review and standards analysis. No GnuPG command, signature verification, key generation, key import, keyring inspection, private-key operation, CI run, or production signing operation was performed for this note. The referenced private LORE assessment contains separate CI observations; those observations do not substitute for a live verification test on the current public branch.
