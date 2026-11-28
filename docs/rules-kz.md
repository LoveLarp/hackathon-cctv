# Legal basis encoded in the rules engine

The system flags candidate violations for an operator to review. It does **not** issue fines.

## Sources
- Traffic Rules of the Republic of Kazakhstan (ПДД РК), approved by Order of the Minister of Internal Affairs No. 534 of 30.06.2023, registry code `V2300033003` (adilet.zan.kz / zakon.uchet.kz). Text checked 2026-11-26.
- Code of the Republic of Kazakhstan on Administrative Offences (КоАП РК), article 597.
- MRP (monthly calculation index) for 2026 = 4,325 ₸, set in `settings.mrp_kzt`.

## Definitions (ПДД, basic terms)
- **остановка (stop)**, item 7): a deliberate stop of up to **five minutes**, or longer if needed for passengers to get in or out or for loading or unloading.
- **стоянка (parking)**, item 58): a deliberate stop of **more than five minutes** for reasons other than passengers getting in or out or loading.

## Yellow horizontal markings (Appendix 2: "Lines 1.4, 1.10 and 1.17 are yellow only")
| Code | Look | Meaning | Rule in `modules/yellow_line` |
|---|---|---|---|
| 1.4 | solid yellow at the road edge or on the kerb | stopping prohibited (with sign 3.27) | violation when a car is stationary longer than `grace_s` (default 60 s; avoids flagging cars queuing in traffic) |
| 1.10 | dashed yellow at the road edge or on the kerb | parking prohibited (with signs 3.28–3.30) | violation when a car is stationary longer than `300 s` (the legal stop/park boundary; configurable) |
| 1.17 | yellow zigzag | route-transport stops and taxi stands | ПДД §87(7): stopping is banned on stop areas and within 15 m of them, except categories M2/M3 (buses). Bus class and violations an operator marks as taxi / route transport are exempt; other cars are flagged after `grace_s` (default 30 s) |

Related: §88(1) parking is prohibited wherever stopping is prohibited.

## Fines shown for reference (КоАП art. 597)
- Breaking the stopping or parking rules: **5 MRP** (21,625 ₸ in 2026).
- A repeat within one year: **10 MRP** (43,250 ₸). Repeats cannot be detected without plates, so the system always shows the base 5 MRP.
- Unpaid parking (part 4-1): **1 MRP** (4,325 ₸). Shown in the Parking module as info only.
- These amounts come from news summaries of art. 597, not from the code's own text. Check them against the current КоАП on adilet.zan.kz before quoting them in a pitch.

## What a camera cannot know → operator review
Passengers getting in or out, loading, a forced stop, an emergency, being directed by police. So every candidate goes to the review queue (confirm / reject plus a reason). Congestion heuristic: if at least 60% of the tracked cars in the zone, or in a configurable lane polygon, are stationary at the same moment, the zone timers pause.
