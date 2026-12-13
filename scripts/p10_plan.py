"""Print portable p10 argument vectors for review. No launches or machine access."""
import json
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[1] / "recipes" / "p10-dual.json"


def plans(profile):
    if profile["ranks"] != 4:
        raise ValueError("p10 is a four-rank recipe")
    for rank in range(4):
        head = profile["head_only"] if rank == 0 else []
        argv = profile["common"] + head + profile["tail"]
        yield [str(rank) if value == "${RANK}" else value for value in argv]


if __name__ == "__main__":
    for plan in plans(json.loads(PROFILE.read_text())):
        print(json.dumps(plan))
