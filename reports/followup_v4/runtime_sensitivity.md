# Browser-distribution sensitivity (post-hoc)

198 valid outcomes retain installed Google Chrome; 138 use repo-contained Chrome for Testing at the exact same Chrome version. The installed browser had auto-updated; no different patch version was mixed into the paid mechanism grid. The distribution/launcher change can still confound timing.

For each task and repetition, keep a contrast only when both cells use the same distribution. Average eligible repetition differences within task, then bootstrap task instances (2,000 draws; 95% pointwise intervals). Wall times use log differences and exponentiated ratios. Task counts and repetition pairs vary by contrast; these are post-hoc sensitivity estimates, not replacements for the prespecified all-28/27-instance primary analyses. They do not eliminate provider queue, time-of-run, or site-history effects.

## all28

| Contrast / metric | Point [95% CI] | Task instances | Same-distribution rep pairs |
|---|---:|---:|---:|
| parallel_with_retention / success | 1.923 [-9.615, 13.462] | 26 | 45 |
| parallel_with_retention / wall_s | 1.016 [0.822, 1.284] | 26 | 45 |
| parallel_without_retention / success | 8.333 [-0.641, 19.872] | 26 | 49 |
| parallel_without_retention / wall_s | 0.765 [0.524, 1.097] | 26 | 49 |
| retention_with_serial / success | 16.049 [5.556, 27.778] | 27 | 50 |
| retention_with_serial / wall_s | 0.526 [0.398, 0.681] | 27 | 50 |
| retention_with_parallel / success | 9.722 [-4.861, 23.611] | 24 | 44 |
| retention_with_parallel / wall_s | 0.720 [0.538, 0.959] | 24 | 44 |

## sensitivity27

| Contrast / metric | Point [95% CI] | Task instances | Same-distribution rep pairs |
|---|---:|---:|---:|
| parallel_with_retention / success | 2.000 [-10.000, 14.000] | 25 | 44 |
| parallel_with_retention / wall_s | 1.025 [0.825, 1.315] | 25 | 44 |
| parallel_without_retention / success | 8.667 [-0.667, 19.350] | 25 | 48 |
| parallel_without_retention / wall_s | 0.769 [0.525, 1.124] | 25 | 48 |
| retention_with_serial / success | 16.667 [5.769, 28.846] | 26 | 48 |
| retention_with_serial / wall_s | 0.514 [0.390, 0.665] | 26 | 48 |
| retention_with_parallel / success | 10.145 [-4.348, 24.638] | 23 | 42 |
| retention_with_parallel / wall_s | 0.713 [0.532, 0.957] | 23 | 42 |
