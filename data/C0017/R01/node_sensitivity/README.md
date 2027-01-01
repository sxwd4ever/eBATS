# C0017 axial-node sensitivity

Owner: Sui Xin

TargetRevID: R01

Selected axial nodes: 64; tolerance: 0.1 K.

Required result files: summary.csv, histories.csv, refinement.csv, metadata.json, README.md.

summary.csv contains end-of-run temperatures, peak metrics, runtime and energy residual. histories.csv contains every time state at every tested node count. refinement.csv compares complete histories at N_z and 2*N_z; differences are in K. metadata.json records geometry, source hashes, environment and actual command.

Archived on 2027-01-01 under Xin explicit instruction; approval covers the submitted node-sensitivity data. Spatial refinement does not establish physical accuracy, radial resolution or time-step independence.
