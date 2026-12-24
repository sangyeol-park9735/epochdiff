# JSON fields

`epochdiff explain NETUID UID --json` prints one object. Shares are fractions of the subnet's miner incentive, so 0.18 means 18%.

| field | meaning |
|---|---|
| `netuid`, `uid`, `hotkey` | who |
| `epoch_a`, `epoch_b` | the two epoch blocks |
| `before`, `after`, `change` | incentive share |
| `verdict` | the one-sentence reading |
| `causes[]` | `kind` (`scores`, `other scores`, `stake`, `voice`, `registrations`, `rules`), `validator` (UID or null), `text`, `share`, `undone` |
| `votes[]` | `validator`, `hotkey`, `power_before`, `power_after`, `score_before`, `score_after`, `raw_before`, `raw_after`, `clipped` |
| `consensus_a`, `consensus_b` | the agreed score for this UID |
| `audit` | largest difference from the chain in the two epochs, in steps of 1/65535; `[0, 0]` is exact |

If the UID changed hands, the object is `{"replaced": "..."}` and the exit code is 3. `watch --json` prints the same object once per fall, one per line.
