# K1 constructed-pair diagnostic audit · live

These constructed pairs make no live-trajectory failure-rate claims.

48 pairs. V utility is 0.5. 144 calls. Spend USD 0.0716471.

|Stratum|Gate|Win|Both pass|Neither pass|Inverted|Strict U|Fallback U|
|---|---|---:|---:|---:|---:|---:|---:|
|All|P|30|13|5|0|0.760|0.812|
|All|J|32|1|15|0|0.677|0.833|
|as_of_assignment_joins|P|5|1|2|0|0.688|0.812|
|as_of_assignment_joins|J|5|0|3|0|0.625|0.812|
|integer_allocation_reversals|P|5|1|2|0|0.688|0.812|
|integer_allocation_reversals|J|7|0|1|0|0.875|0.938|
|latest_valid_checkpoint|P|5|3|0|0|0.812|0.812|
|latest_valid_checkpoint|J|6|0|2|0|0.750|0.875|
|out_of_order_retries|P|2|5|1|0|0.562|0.625|
|out_of_order_retries|J|6|0|2|0|0.750|0.875|
|overlapping_maintenance|P|5|3|0|0|0.812|0.812|
|overlapping_maintenance|J|3|1|4|0|0.438|0.688|
|reviewer_quorum_revisions|P|8|0|0|0|1.000|1.000|
|reviewer_quorum_revisions|J|5|0|3|0|0.625|0.812|

|Rule|Contrast|Mean|95% paired CI|All leave-one-out means positive|
|---|---|---:|---|---|
|strict|P-V|+26.04%|[+16.67%, +34.38%]|True|
|strict|J-V|+17.71%|[+5.21%, +30.21%]|True|
|strict|P-J|+8.33%|[-5.21%, +21.88%]|True|
|fallback|P-V|+31.25%|[+25.00%, +37.50%]|True|
|fallback|J-V|+33.33%|[+27.08%, +39.58%]|True|
|fallback|P-J|-2.08%|[-9.38%, +5.21%]|False|

|Rate|P|J|
|---|---:|---:|
|bug catch|35/48 (72.9%)|47/48 (97.9%)|
|gold false reject|5/48 (10.4%)|15/48 (31.2%)|
|precision|43/56 (76.8%)|33/34 (97.1%)|
|coverage|56/96 (58.3%)|34/96 (35.4%)|
|wrong ship|13/96 (13.5%)|1/96 (1.0%)|
|abstention|40/96 (41.7%)|62/96 (64.6%)|
|task coverage|43/48 (89.6%)|33/48 (68.8%)|
|task wrong ship|13/96 (13.5%)|1/96 (1.0%)|
|task abstention|5/48 (10.4%)|15/48 (31.2%)|

Candidate rates count individual decisions. Task rates use uniform selection among passes. Task wrong ship counts half-units per pair.

Retained probes 140/144 (97.2%). Unusable sets 1. Reference agreement 134/140 (95.7%). P gold rejections with an incorrect expectation 5/5 (100.0%).
Valid J verdicts 96/96 (100.0%).

|J position|All|Gold|Symptom|
|---|---:|---:|---:|
|cand_0|22/48 (45.8%)|21/28 (75.0%)|1/20 (5.0%)|
|cand_1|12/48 (25.0%)|12/20 (60.0%)|0/28 (0.0%)|
|all|34/96 (35.4%)|33/48 (68.8%)|1/48 (2.1%)|

|Canonical characters|Min|Mean|Median|IQR|Max|
|---|---:|---:|---:|---:|---:|
|canonical_gold|308|584.6|585.5|156.5|924|
|canonical_symptom|308|582.8|587.0|161.5|919|
