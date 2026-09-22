"""Result schema.

Every number this repo publishes carries its provenance in the same record that carries
the number, so "real" and "modeled" cannot drift apart in prose. Four values:

MEASURED  the number is computed from a public measured dataset with no behavioural model
          in between (e.g. a Kaplan-Meier curve over LBNL queue dates, a kWh distribution
          over ACN-Data charging sessions, degree-days over TMY3 dry-bulb temperatures).
MODELED   the number comes out of a physical or economic model this repo implements, run
          on a synthetic feeder population or a scenario (e.g. a saturation penetration).
          The model's inputs may be measured; the output is not.
ASSUMED   the number IS an input assumption (a price, a program cost, an adoption share).
          Reported so the reader can re-run with their own.
BLOCKED   the track could not be answered from reachable public data. The record states
          what was needed, what was tried, and what would unblock it. No number.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any

MEASURED = "measured"
MODELED = "modeled"
ASSUMED = "assumed"
BLOCKED = "blocked"

_VALID = {MEASURED, MODELED, ASSUMED, BLOCKED}


@dataclass
class Result:
    """One published number (or one blocked track)."""

    track: str                      # e.g. "1.2"
    name: str                       # snake_case key, unique within the repo
    value: Any                      # number, dict or list; None when provenance == BLOCKED
    units: str
    provenance: str
    what: str                       # one sentence a stranger can read
    scope: str = ""                 # the conditions under which the number holds
    inputs: dict = field(default_factory=dict)   # assumptions that drive it
    blocker: str = ""               # required when provenance == BLOCKED

    def __post_init__(self) -> None:
        if self.provenance not in _VALID:
            raise ValueError(f"provenance must be one of {sorted(_VALID)}, got {self.provenance!r}")
        if self.provenance == BLOCKED:
            if self.value is not None:
                raise ValueError(f"{self.name}: a BLOCKED result must not carry a value")
            if not self.blocker:
                raise ValueError(f"{self.name}: a BLOCKED result must state its blocker")
        else:
            if self.value is None:
                raise ValueError(f"{self.name}: non-blocked result carries no value")
        if self.provenance == MEASURED and not self.inputs.get("dataset"):
            raise ValueError(
                f"{self.name}: a MEASURED result must name inputs['dataset']; "
                "if a model stands between the data and the number it is MODELED"
            )

    def to_dict(self) -> dict:
        return asdict(self)


def dump(results: list[Result], path) -> None:
    payload = {r.name: r.to_dict() for r in results}
    if len(payload) != len(results):
        raise ValueError("duplicate result names")
    with open(path, "w") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True, default=float)


def load(path) -> dict:
    with open(path) as fh:
        return json.load(fh)
