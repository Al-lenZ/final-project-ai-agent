Finished episodes: 369; excluded: {}

### By model and condition

| Group | Condition | Success | Recall | Wall s | LLM calls | $/ep | Peak prompt tok |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek-flash | sequential | 74% (25/34) | 0.87 | 620 | 51.1 | 0.023 | 38580 |
| deepseek-flash | multitab | 85% (29/34) | 0.93 | 724 | 36.7 | 0.038 | 133636 |
| deepseek-flash | multitab_parallel | 79% (27/34) | 0.93 | 679 | 25.1 | 0.041 | 112485 |
| deepseek-flash | orchestrated | 68% (23/34) | 0.90 | 597 | 77.9 | 0.035 | 14183 |
| glm-flash | sequential | 81% (21/26) | 0.92 | 894 | 33.9 | 0.027 | 22824 |
| glm-flash | multitab | 92% (22/24) | 0.93 | 739 | 25.4 | 0.027 | 62838 |
| glm-flash | multitab_parallel | 88% (22/25) | 0.93 | 729 | 17.3 | 0.031 | 69399 |
| glm-flash | orchestrated | 86% (19/22) | 0.90 | 1073 | 54.9 | 0.040 | 20479 |
| kimi | sequential | 71% (24/34) | 0.91 | 442 | 37.0 | 0.442 | 32148 |
| kimi | multitab | 85% (29/34) | 0.93 | 409 | 25.5 | 0.554 | 96616 |
| kimi | multitab_parallel | 76% (26/34) | 0.88 | 422 | 15.6 | 0.585 | 107871 |
| kimi | orchestrated | 76% (26/34) | 0.92 | 425 | 64.6 | 0.891 | 23090 |

### By model, template, condition

| Group | Condition | Success | Recall | Wall s | LLM calls | $/ep | Peak prompt tok |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek-flash | add_to_cart | sequential | 100% (2/2) | 1.00 | 223 | 36.0 | 0.012 | 9891 |
| deepseek-flash | add_to_cart | multitab | 100% (2/2) | 1.00 | 224 | 29.5 | 0.012 | 18243 |
| deepseek-flash | add_to_cart | multitab_parallel | 100% (2/2) | 1.00 | 200 | 15.0 | 0.015 | 25598 |
| deepseek-flash | add_to_cart | orchestrated | 50% (1/2) | 0.88 | 1450 | 147.5 | 0.068 | 14183 |
| deepseek-flash | add_with_options | sequential | 100% (10/10) | 1.00 | 201 | 37.5 | 0.011 | 13937 |
| deepseek-flash | add_with_options | multitab | 100% (10/10) | 1.00 | 289 | 38.1 | 0.015 | 33326 |
| deepseek-flash | add_with_options | multitab_parallel | 100% (10/10) | 1.00 | 164 | 13.3 | 0.015 | 112485 |
| deepseek-flash | add_with_options | orchestrated | 70% (7/10) | 0.99 | 462 | 80.0 | 0.027 | 12298 |
| deepseek-flash | cheapest_in_search | sequential | 20% (2/10) | 0.66 | 1386 | 67.0 | 0.043 | 38580 |
| deepseek-flash | cheapest_in_search | multitab | 50% (5/10) | 0.76 | 1958 | 65.2 | 0.098 | 133636 |
| deepseek-flash | cheapest_in_search | multitab_parallel | 30% (3/10) | 0.75 | 1990 | 59.4 | 0.113 | 107826 |
| deepseek-flash | cheapest_in_search | orchestrated | 30% (3/10) | 0.71 | 1148 | 102.9 | 0.064 | 13597 |
| deepseek-flash | cheapest_rated_to_cart | sequential | 90% (9/10) | 0.90 | 270 | 36.0 | 0.012 | 22344 |
| deepseek-flash | cheapest_rated_to_cart | multitab | 100% (10/10) | 1.00 | 146 | 14.3 | 0.011 | 61924 |
| deepseek-flash | cheapest_rated_to_cart | multitab_parallel | 100% (10/10) | 1.00 | 101 | 8.6 | 0.008 | 31597 |
| deepseek-flash | cheapest_rated_to_cart | orchestrated | 100% (10/10) | 1.00 | 113 | 42.2 | 0.011 | 6291 |
| deepseek-flash | price_lookup | sequential | 100% (2/2) | 1.00 | 1021 | 131.0 | 0.052 | 30772 |
| deepseek-flash | price_lookup | multitab | 100% (2/2) | 1.00 | 122 | 7.0 | 0.013 | 64077 |
| deepseek-flash | price_lookup | multitab_parallel | 100% (2/2) | 1.00 | 77 | 5.5 | 0.005 | 58048 |
| deepseek-flash | price_lookup | orchestrated | 100% (2/2) | 1.00 | 84 | 51.5 | 0.013 | 5014 |
| glm-flash | add_with_options | sequential | 100% (10/10) | 1.00 | 230 | 43.7 | 0.018 | 12967 |
| glm-flash | add_with_options | multitab | 100% (10/10) | 1.00 | 224 | 33.9 | 0.016 | 24389 |
| glm-flash | add_with_options | multitab_parallel | 100% (10/10) | 1.00 | 179 | 18.9 | 0.017 | 69399 |
| glm-flash | add_with_options | orchestrated | 100% (9/9) | 1.00 | 523 | 62.1 | 0.036 | 20479 |
| glm-flash | cheapest_in_search | sequential | 17% (1/6) | 0.67 | 3256 | 45.8 | 0.074 | 22824 |
| glm-flash | cheapest_in_search | multitab | 50% (2/4) | 0.56 | 3516 | 36.0 | 0.099 | 42680 |
| glm-flash | cheapest_in_search | multitab_parallel | 40% (2/5) | 0.65 | 3080 | 36.0 | 0.101 | 60666 |
| glm-flash | cheapest_in_search | orchestrated | 0% (0/3) | 0.25 | 5563 | 111.0 | 0.144 | 13537 |
| glm-flash | cheapest_rated_to_cart | sequential | 100% (10/10) | 1.00 | 140 | 16.9 | 0.007 | 8813 |
| glm-flash | cheapest_rated_to_cart | multitab | 100% (10/10) | 1.00 | 143 | 12.6 | 0.008 | 62838 |
| glm-flash | cheapest_rated_to_cart | multitab_parallel | 100% (10/10) | 1.00 | 105 | 6.4 | 0.010 | 58539 |
| glm-flash | cheapest_rated_to_cart | orchestrated | 100% (10/10) | 1.00 | 222 | 31.5 | 0.012 | 7287 |
| kimi | add_to_cart | sequential | 100% (2/2) | 1.00 | 281 | 47.5 | 0.306 | 13046 |
| kimi | add_to_cart | multitab | 100% (2/2) | 1.00 | 214 | 24.5 | 0.287 | 30744 |
| kimi | add_to_cart | multitab_parallel | 100% (2/2) | 1.00 | 210 | 23.5 | 0.278 | 61351 |
| kimi | add_to_cart | orchestrated | 50% (1/2) | 0.97 | 1387 | 145.0 | 2.177 | 18284 |
| kimi | add_with_options | sequential | 90% (9/10) | 0.90 | 154 | 35.9 | 0.212 | 15189 |
| kimi | add_with_options | multitab | 100% (10/10) | 1.00 | 210 | 37.8 | 0.290 | 55795 |
| kimi | add_with_options | multitab_parallel | 100% (10/10) | 1.00 | 128 | 11.6 | 0.262 | 73189 |
| kimi | add_with_options | orchestrated | 100% (10/10) | 1.00 | 152 | 62.7 | 0.453 | 12007 |
| kimi | cheapest_in_search | sequential | 20% (2/10) | 0.80 | 1125 | 56.5 | 1.046 | 32148 |
| kimi | cheapest_in_search | multitab | 50% (5/10) | 0.77 | 1013 | 33.3 | 1.341 | 96616 |
| kimi | cheapest_in_search | multitab_parallel | 20% (2/10) | 0.58 | 1157 | 29.4 | 1.475 | 107871 |
| kimi | cheapest_in_search | orchestrated | 40% (4/10) | 0.85 | 909 | 80.9 | 1.872 | 23090 |
| kimi | cheapest_rated_to_cart | sequential | 100% (10/10) | 1.00 | 136 | 20.0 | 0.153 | 10914 |
| kimi | cheapest_rated_to_cart | multitab | 100% (10/10) | 1.00 | 102 | 9.7 | 0.160 | 59392 |
| kimi | cheapest_rated_to_cart | multitab_parallel | 100% (10/10) | 1.00 | 76 | 6.2 | 0.145 | 59203 |
| kimi | cheapest_rated_to_cart | orchestrated | 90% (9/10) | 0.90 | 95 | 36.1 | 0.213 | 7231 |
| kimi | price_lookup | sequential | 50% (1/2) | 0.94 | 160 | 19.0 | 0.156 | 9126 |
| kimi | price_lookup | multitab | 100% (2/2) | 1.00 | 112 | 5.5 | 0.172 | 55997 |
| kimi | price_lookup | multitab_parallel | 100% (2/2) | 1.00 | 155 | 5.5 | 0.248 | 56188 |
| kimi | price_lookup | orchestrated | 100% (2/2) | 1.00 | 54 | 54.0 | 0.286 | 4634 |

### By model, N, condition

| Group | Condition | Success | Recall | Wall s | LLM calls | $/ep | Peak prompt tok |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek-flash | N=16 | sequential | 70% (7/10) | 0.84 | 945 | 89.6 | 0.039 | 38580 |
| deepseek-flash | N=16 | multitab | 80% (8/10) | 0.91 | 915 | 52.1 | 0.058 | 133636 |
| deepseek-flash | N=16 | multitab_parallel | 90% (9/10) | 0.99 | 704 | 31.8 | 0.048 | 112485 |
| deepseek-flash | N=16 | orchestrated | 50% (5/10) | 0.90 | 756 | 118.5 | 0.049 | 14183 |
| deepseek-flash | N=4 | sequential | 83% (10/12) | 0.94 | 311 | 24.8 | 0.011 | 16546 |
| deepseek-flash | N=4 | multitab | 92% (11/12) | 0.96 | 401 | 21.2 | 0.016 | 44160 |
| deepseek-flash | N=4 | multitab_parallel | 75% (9/12) | 0.92 | 524 | 16.0 | 0.023 | 47540 |
| deepseek-flash | N=4 | orchestrated | 67% (8/12) | 0.88 | 515 | 47.3 | 0.024 | 13597 |
| deepseek-flash | N=8 | sequential | 67% (8/12) | 0.83 | 658 | 45.5 | 0.022 | 20644 |
| deepseek-flash | N=8 | multitab | 83% (10/12) | 0.92 | 888 | 39.4 | 0.043 | 76059 |
| deepseek-flash | N=8 | multitab_parallel | 75% (9/12) | 0.89 | 814 | 28.7 | 0.054 | 93435 |
| deepseek-flash | N=8 | orchestrated | 83% (10/12) | 0.94 | 547 | 74.7 | 0.033 | 13386 |
| glm-flash | N=16 | sequential | 100% (4/4) | 1.00 | 319 | 60.8 | 0.026 | 12967 |
| glm-flash | N=16 | multitab | 100% (4/4) | 1.00 | 313 | 34.2 | 0.024 | 62838 |
| glm-flash | N=16 | multitab_parallel | 100% (4/4) | 1.00 | 200 | 23.0 | 0.026 | 69399 |
| glm-flash | N=16 | orchestrated | 100% (3/3) | 1.00 | 828 | 92.0 | 0.068 | 20479 |
| glm-flash | N=4 | sequential | 75% (9/12) | 0.88 | 953 | 23.2 | 0.023 | 16365 |
| glm-flash | N=4 | multitab | 83% (10/12) | 0.85 | 1251 | 22.8 | 0.038 | 42680 |
| glm-flash | N=4 | multitab_parallel | 75% (9/12) | 0.85 | 961 | 15.4 | 0.032 | 57915 |
| glm-flash | N=4 | orchestrated | 73% (8/11) | 0.80 | 1653 | 49.2 | 0.047 | 13537 |
| glm-flash | N=8 | sequential | 80% (8/10) | 0.95 | 1052 | 36.0 | 0.030 | 22824 |
| glm-flash | N=8 | multitab | 100% (8/8) | 1.00 | 185 | 24.8 | 0.011 | 12886 |
| glm-flash | N=8 | multitab_parallel | 100% (9/9) | 1.00 | 656 | 17.3 | 0.032 | 60666 |
| glm-flash | N=8 | orchestrated | 100% (8/8) | 1.00 | 368 | 48.8 | 0.020 | 9820 |
| kimi | N=16 | sequential | 70% (7/10) | 0.96 | 528 | 53.3 | 0.592 | 32148 |
| kimi | N=16 | multitab | 90% (9/10) | 0.98 | 393 | 28.8 | 0.644 | 96616 |
| kimi | N=16 | multitab_parallel | 80% (8/10) | 0.89 | 498 | 17.1 | 0.729 | 107871 |
| kimi | N=16 | orchestrated | 60% (6/10) | 0.84 | 557 | 98.9 | 1.271 | 18284 |
| kimi | N=4 | sequential | 67% (8/12) | 0.83 | 318 | 20.9 | 0.260 | 15846 |
| kimi | N=4 | multitab | 92% (11/12) | 0.94 | 216 | 16.2 | 0.278 | 33247 |
| kimi | N=4 | multitab_parallel | 83% (10/12) | 0.92 | 292 | 12.8 | 0.391 | 44271 |
| kimi | N=4 | orchestrated | 92% (11/12) | 0.96 | 328 | 36.8 | 0.529 | 13526 |
| kimi | N=8 | sequential | 75% (9/12) | 0.94 | 494 | 39.4 | 0.499 | 22481 |
| kimi | N=8 | multitab | 75% (9/12) | 0.89 | 615 | 32.2 | 0.755 | 59082 |
| kimi | N=8 | multitab_parallel | 67% (8/12) | 0.82 | 489 | 17.2 | 0.658 | 79220 |
| kimi | N=8 | orchestrated | 75% (9/12) | 0.96 | 411 | 63.7 | 0.937 | 23090 |

### By model, similarity, condition

| Group | Condition | Success | Recall | Wall s | LLM calls | $/ep | Peak prompt tok |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek-flash | diverse | sequential | 68% (15/22) | 0.85 | 675 | 59.0 | 0.026 | 38580 |
| deepseek-flash | diverse | multitab | 82% (18/22) | 0.89 | 807 | 40.3 | 0.043 | 133636 |
| deepseek-flash | diverse | multitab_parallel | 77% (17/22) | 0.91 | 716 | 26.2 | 0.043 | 112485 |
| deepseek-flash | diverse | orchestrated | 64% (14/22) | 0.91 | 543 | 85.2 | 0.036 | 14183 |
| deepseek-flash | similar | sequential | 83% (10/12) | 0.92 | 518 | 36.8 | 0.018 | 18440 |
| deepseek-flash | similar | multitab | 92% (11/12) | 0.99 | 572 | 30.2 | 0.029 | 76059 |
| deepseek-flash | similar | multitab_parallel | 83% (10/12) | 0.95 | 612 | 23.1 | 0.039 | 93435 |
| deepseek-flash | similar | orchestrated | 75% (9/12) | 0.89 | 696 | 64.6 | 0.033 | 13597 |
| glm-flash | diverse | sequential | 86% (12/14) | 0.91 | 509 | 35.9 | 0.021 | 16365 |
| glm-flash | diverse | multitab | 93% (13/14) | 0.93 | 680 | 26.6 | 0.027 | 62838 |
| glm-flash | diverse | multitab_parallel | 86% (12/14) | 0.89 | 527 | 16.9 | 0.025 | 69399 |
| glm-flash | diverse | orchestrated | 92% (11/12) | 0.92 | 824 | 60.0 | 0.038 | 20479 |
| glm-flash | similar | sequential | 75% (9/12) | 0.94 | 1342 | 31.5 | 0.033 | 22824 |
| glm-flash | similar | multitab | 90% (9/10) | 0.93 | 822 | 23.6 | 0.026 | 41170 |
| glm-flash | similar | multitab_parallel | 91% (10/11) | 0.98 | 987 | 17.8 | 0.039 | 60666 |
| glm-flash | similar | orchestrated | 80% (8/10) | 0.88 | 1373 | 48.7 | 0.042 | 13537 |
| kimi | diverse | sequential | 64% (14/22) | 0.90 | 468 | 40.1 | 0.464 | 32148 |
| kimi | diverse | multitab | 86% (19/22) | 0.93 | 423 | 26.1 | 0.590 | 96616 |
| kimi | diverse | multitab_parallel | 73% (16/22) | 0.86 | 492 | 17.1 | 0.684 | 107871 |
| kimi | diverse | orchestrated | 68% (15/22) | 0.89 | 415 | 69.1 | 0.883 | 18284 |
| kimi | similar | sequential | 83% (10/12) | 0.92 | 394 | 31.2 | 0.402 | 20983 |
| kimi | similar | multitab | 83% (10/12) | 0.93 | 384 | 24.4 | 0.488 | 40711 |
| kimi | similar | multitab_parallel | 83% (10/12) | 0.91 | 292 | 12.8 | 0.402 | 67109 |
| kimi | similar | orchestrated | 92% (11/12) | 0.99 | 443 | 56.2 | 0.907 | 23090 |

### Failure tags by model and condition (an episode can carry several)

- deepseek-flash / multitab: wrong_value 5
- deepseek-flash / multitab_parallel: wrong_value 7
- deepseek-flash / orchestrated: wrong_value 6, not_submitted 5, missing_write 2, duplicate_write 1
- deepseek-flash / sequential: wrong_value 8, missing_write 1
- glm-flash / multitab: not_submitted 1, wrong_value 1
- glm-flash / multitab_parallel: wrong_value 2, not_submitted 1
- glm-flash / orchestrated: not_submitted 2, wrong_value 1
- glm-flash / sequential: wrong_value 4, not_submitted 1
- kimi / multitab: wrong_value 5, ignored_keyword 1
- kimi / multitab_parallel: wrong_value 8
- kimi / orchestrated: wrong_value 6, missing_write 2, not_submitted 1, duplicate_write 1, extra_items 1
- kimi / sequential: wrong_value 9, missing_write 1

### Confident-incomplete (submitted but wrong) by model and condition

- deepseek-flash: sequential 26% (9/34); multitab 15% (5/34); multitab_parallel 21% (7/34); orchestrated 18% (6/34)
- glm-flash: sequential 15% (4/26); multitab 4% (1/24); multitab_parallel 8% (2/25); orchestrated 5% (1/22)
- kimi: sequential 29% (10/34); multitab 15% (5/34); multitab_parallel 24% (8/34); orchestrated 21% (7/34)
