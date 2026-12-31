"""The recorded rush of the page: the middle round of a trial (entry 66 of the log).

    docker compose run --rm --no-deps -T race python -m load.recorded \\
        results/rush_50_outside.txt > web/src/recorded.json

A test compares web/src/recorded.json with what this makes.
"""

import json
import re
import sys
from pathlib import Path


def recorded(file: str) -> str:
    text = Path(file).read_text()
    [date] = re.findall(r"^commit .*, (\d{4}-\d\d-\d\d)$", text, re.MULTILINE)
    [buyers] = re.findall(r"^(\[\{.*\}\])$", text, re.MULTILINE)
    lines = ",\n".join(f"    {json.dumps(one)}" for one in json.loads(buyers))
    return f'{{\n  "date": "{date}",\n  "buyers": [\n{lines}\n  ]\n}}\n'


if __name__ == "__main__":
    print(recorded(sys.argv[1]), end="")
