# C0014R01 updated selected AC CFD

Replaces old R01 under Xin's 2027-01-01 explicit archive instruction; old package recoverable from Git 918662f615b470ebc1eb443a0b8db7078914767f:data/C0014/R01 and local out/archive_update_20270101/C0014R01_before. Current workspace reports are copied byte-identically.

2m/s,6mm,initial/inlet25°C,1764s,A2,single-column periodic domain. Hottest/coldest cell volume means confirmed by Xin; cell IDs and full Fluent native settings not submitted. Old 30-cell setup, old monitor IDs, old CSV and old input manifests are not attributed to this new run. Peak high43.387169°C, low40.129617°C; monitored mean-spread max3.275137K.

results/ contains raw K reports and converted per-time cell-mean CSV. input/ describes known settings and current 1D reference, whose two-position air supply differs from fixed CFD inlet; C0008 provides a fixed2m/s thermal cross-check. This is data archival, not an assertion that missing full-domain/mesh/conservation evidence exists. Task progress is in the Obsidian card.
