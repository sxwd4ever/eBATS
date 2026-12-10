# Project working agreement

eBATS is the thermal-design authority: design and validate cooling components and system evaluations in Python first.

- For C0003/C0009/C0024 and thermal-design changes, update and validate eBATS first, freeze parameters, then synchronize eBATSC and check identical inputs/results. Do not independently redesign the two projects.
- Keep historical/candidate/CFD-source geometries identified; only current active configurations follow the selected design. Do not relabel old CFD as a new geometry.
- Controller settings belong to eBATSC. Current approved spread penalty threshold and upper limit are both 5 K; temperature upper limit is 45 C. Changing these design/control boundaries requires an explicit project decision.
- Human-authored design/review documents and their fixed figure snapshots belong in doc; out is regenerable output. Avoid temporary compatibility scripts; merge useful tested logic and remove one-off scripts.
- Prefer attribute-style parameter objects when appropriate. Use mathematical local names with units/comments for equations, one statement per line, and blank lines between related calculation groups.
