# Second Brain 5.4.1 release preparation evidence

This directory records evidence for the 5.4.1 patch separately from the published 5.4.0 evidence. It does not replace or relabel the 5.4.0 authorization, test results, native-client observations, or interrupted soak.

The 5.4.1 patch fixes three reproduced defects: read-only CLI mutation paths and direct sync calls; large HTML capture with little visible text; and text extraction from a mutable source path after its original bytes had already been preserved. The streaming HTML path uses the standard parser with explicit 256 MB input and 6 MB visible-output limits. An input or output over the bound keeps the original and leaves extraction pending.

The current full suite and targeted regressions for 5.4.1 are recorded in `tests-summary.json`: 435 tests ran, 431 passed, 0 failed, and 4 encoder tests were skipped because the fixture did not include a public model. NumPy and FastEmbed were available; no personal instance or model download was used. This is evidence for this version only. It does not pass R17 or establish native-client, service, platform, restore, or long-running acceptance. Those conditions remain open in the 5.4.1 acceptance snapshot and version-specific publication record.

The installer resolves versioned release assets through GitHub's `latest` manifest. This evidence summary records the 5.4.1 source checks; it is not itself a readback of release assets.
