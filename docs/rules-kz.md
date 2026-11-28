# Legal basis for the parking module

The system is parking only: it measures paid-parking sessions and shows amounts owed. It does **not** issue fines.

## Sources
- Traffic Rules of the Republic of Kazakhstan (ПДД РК), Order of the Minister of Internal Affairs No. 534 of 30.06.2023.
- MRP (monthly calculation index) for 2026 = 4,325 ₸, set in `settings.mrp_kzt`.

## Definitions (ПДД, basic terms)
- **stop**: a deliberate stop of up to five minutes, or longer for passengers or loading.
- **parking**: a deliberate stop of more than five minutes for other reasons.

## Unpaid parking reference
An unpaid parking fine is 1 MRP (4,325 ₸ in 2026). It is shown in the parking receipt footer as information only. Check the amount against the current code on adilet.zan.kz before quoting it.
