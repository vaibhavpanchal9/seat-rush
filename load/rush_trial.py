"""The trial of the rush with a tenth of a processor, by the rule in entry 60 of the log.

load/rush_trial.sh runs it. One line for each rush, then the rule. During every rush one visitor asks for maps, one after the
other, each time for another evening, so that no answer is a copy. It ends with 1 if the rule is
broken.
"""

import http.client
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

ROUNDS = int(os.environ.get("ROUNDS") or 20)
LONGEST_RUSH, LONGEST_MAP = 6.0, 3.0  # the rule, in seconds


def ask(method: str, path: str) -> tuple[int, dict | list, float]:
    connection = http.client.HTTPConnection("service:8000", timeout=60)
    begin = monotonic()
    connection.request(method, path)
    answer = connection.getresponse()
    body = json.loads(answer.read())
    seconds = monotonic() - begin
    connection.close()
    return answer.status, body, seconds


def visitor(evenings: list[int], over: Event) -> list[float]:
    """The seconds of every map that was asked for while the rush was running."""
    times = []
    while not over.is_set():
        status, _, seconds = ask("GET", f"/shows/{evenings[len(times) % len(evenings)]}/seats")
        assert status == 200, status
        times.append(seconds)
    return times


def main() -> None:
    evenings = [show["id"] for show in ask("GET", "/shows")[1]]
    for evening in evenings:  # the first requests of a new service are slower
        ask("GET", f"/shows/{evening}/seats")
    print(f"commit {os.environ['COMMIT']}, on {os.environ['MACHINE']}")
    print("The service has a tenth of a processor. Seconds, except where it says ms.\n")
    print("round  buyers  won  no answer  winner ms  last ms  whole rush  maps  slowest map")
    good, rushes, maps = True, [], []
    for number in range(1, ROUNDS + 1):
        over = Event()
        with ThreadPoolExecutor(1) as threads:
            looking = threads.submit(visitor, evenings, over)
            status, body, seconds = ask("POST", "/rush")
            over.set()
            seen = looking.result()
        if status != 200:
            print(f"{number:5}  {status} {body}")
            good = False
            sleep(11)
            continue
        buyers = body["buyers"]
        won = [one["ms"] for one in buyers if one["result"] == "won"]
        nothing = sum(one["result"] == "no answer" for one in buyers)
        last = max((one["ms"] for one in buyers if one["ms"] is not None), default=0)
        print(
            f"{number:5}  {len(buyers):6}  {len(won):3}  {nothing:9}  {(won or [0])[0]:9.1f}"
            f"  {last:7.1f}  {seconds:10.2f}  {len(seen):4}  {max(seen):11.2f}",
            flush=True,
        )
        good = good and len(won) == 1 and nothing == 0 and body["seat_is_free"]
        rushes.append(seconds)
        maps += seen
        sleep(10.5)  # the pause of the service
    good = good and max(rushes) <= LONGEST_RUSH and max(maps) <= LONGEST_MAP
    print(f"\nslowest rush  {max(rushes):.2f}  (rule: at most {LONGEST_RUSH:.0f})")
    print(f"slowest map   {max(maps):.2f}  (rule: at most {LONGEST_MAP:.0f})")
    print("GOOD: the rule is kept." if good else "NOT GOOD: the rule is broken.")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
