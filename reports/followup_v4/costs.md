# Follow-up costs and cleanup

Recorded-token Sail estimates and conservative AWS lifetime estimates; not invoices.

| Phase | Sail estimate USD | Ledger entries |
|---|---:|---:|
| smoke_mechanism | 0.014069 | 17 |
| smoke_qwen | 0.035859 | 55 |
| mechanism | 4.166957 | 5570 |
| qwen | 5.598445 | 7202 |
| probe | 0.000100 | 2 |
| additional_glm_ai_review | 6.343794 | 170 |

This follow-up: Sail **$16.1592**; AWS **$18.4318**.
Cumulative supplemental work, including v3: Sail **$43.8959 / $200**; AWS **$26.1467 / $75**.
The original project's approximately $205 Sail run is a separate earlier allocation.

AWS lifetime upper bound: 43.726 hours, from launch through verified termination and disk deletion. Compute is $0.4032/hour; gp3 is 120 × $0.08/(30 × 24) per hour; public IPv4 is $0.005/hour.

The full website grids and both separate 100-case AI reviews were audited and locally backed up before the recorded temporary instance, root volume, security group and SSH key pair were deleted. Sail/AWS keys stayed local. Cloud state and the verified raw-data archive remain git-ignored.

The backup contains the measured raw data, provider usage, review replies, validated reviews and frozen source archive. Final cost and cleanup receipts were generated afterward and are linked by hashes in [costs.json](costs.json).

- Sail cost uses provider-reported token usage and repository route prices; this is not an account invoice.
- Canceled in-flight pilot requests may incur a small additional charge outside the saved ledger.
- AWS estimate conservatively uses the time until termination was verified; excludes taxes, credits, and minor network charges.
