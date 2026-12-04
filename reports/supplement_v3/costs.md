# Cost and cleanup record

Sail recorded-token estimate: **$27.7367** across 38,330 calls, including the probe and all pilot/primary phases. This uses provider-reported token usage and the route prices in the frozen source, not a Sail invoice. A small number of canceled in-flight pilot calls may not appear in the ledger; the plan reserved $3 for the legacy phase. Phase-by-phase costs are in [sail_costs.json](sail_costs.json).

AWS infrastructure estimate: **$7.71**, before taxes/credits and minor network charges. Actual lifetime was at most 18.302 hours, from 2026-11-10T22:47:46+00:00 until termination was verified at 2026-11-11T17:05:53.144122+00:00. The estimate conservatively charges the full interval:

| Resource | Formula | Estimate USD |
|---|---|---:|
| m7i.2xlarge Linux | 18.302h × $0.4032/h (official pricing API queried Nov10) | 7.3794 |
| 120GB gp3 root disk | 120 × $0.08/GB-month × hours/720 | 0.2440 |
| One public IPv4 | hours × $0.005/h | 0.0915 |

Storage rate: [AWS gp3 pricing guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html); address rate: [AWS VPC pricing](https://aws.amazon.com/vpc/pricing/). These are estimates rather than billing-statement totals; both remain well below the authorized $50 AWS / $100 Sail ceilings.

The complete 30MB compressed results archive was downloaded and SHA256 matched before cleanup. Unique-grid audit passed: smoke7, main1995, timing54, GLM252; no infrastructure/budget/crashed records were excluded in v3. Source snapshot and all valid model failures are retained. The uploaded cloud `.env` was removed, the instance was terminated, its root EBS volume was verified deleted, and this task's security group and key pair were deleted. No VPC/subnet or unrelated resource was changed. The cleanup receipt is in [cloud_cleanup.json](../../results/supplement_v3/cloud_cleanup.json).
