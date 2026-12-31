"""The trial of the rush with a tenth of a processor, by the rule in entry 60 of the log.

load/rush_trial.sh runs it, and says who asks /health: Docker with a program inside the container,
or this script from outside, every 5 seconds, as the host of the live service does. One line for
each rush, then the rule. During every rush one visitor asks for maps, one after the other, each
time for another evening, so that no answer is a copy. It ends with 1 if the rule is broken.
"""

import http.client
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import gmtime, monotonic, sleep, strftime

OUTSIDE = os.environ.get("HEALTH") != "inside"
EVERY = 5  # seconds between two questions for /health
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


def host(over: Event) -> None:
    """Ask /health from outside, as Render does. That starts no program in the container."""
    while not over.wait(EVERY):
        status, _, _ = ask("GET", "/health")
        assert status == 200, status


def main() -> None:
    over = Event()
    with ThreadPoolExecutor(1) as threads:
        asking = threads.submit(host, over) if OUTSIDE else None
        try:
            good = trial()
        finally:
            over.set()
        if asking:
            asking.result()
    sys.exit(0 if good else 1)


def trial() -> bool:
    evenings = [show["id"] for show in ask("GET", "/shows")[1]]
    for evening in evenings:  # the first requests of a new service are slower
        ask("GET", f"/shows/{evening}/seats")
    today = strftime("%Y-%m-%d", gmtime())
    print(f"commit {os.environ['COMMIT']}, on {os.environ['MACHINE']}, {today}")
    print("The service has a tenth of a processor. Seconds, except where it says ms.")
    who = "from outside, every 5 s" if OUTSIDE else "by a program inside the container"
    print(f"/health is asked {who}. The clock is UTC.\n")
    print(
        "round     clock  buyers  won  no answer  winner ms  last ms  whole rush  maps  slowest map"
    )
    good, rushes, maps, all_buyers = True, [], [], []
    for number in range(1, ROUNDS + 1):
        over, clock = Event(), strftime("%H:%M:%S", gmtime())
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
            f"{number:5}  {clock}  {len(buyers):6}  {len(won):3}  {nothing:9}"
            f"  {(won or [0])[0]:9.1f}  {last:7.1f}  {seconds:10.2f}"
            f"  {len(seen):4}  {max(seen):11.2f}",
            flush=True,
        )
        good = good and len(won) == 1 and nothing == 0 and body["seat_is_free"]
        rushes.append(seconds)
        all_buyers.append(buyers)
        maps += seen
        sleep(10.5)  # the pause of the service
    good = good and max(rushes) <= LONGEST_RUSH and max(maps) <= LONGEST_MAP
    print(f"\nslowest rush  {max(rushes):.2f}  (rule: at most {LONGEST_RUSH:.0f})")
    print(f"slowest map   {max(maps):.2f}  (rule: at most {LONGEST_MAP:.0f})")
    print("GOOD: the rule is kept." if good else "NOT GOOD: the rule is broken.")
    if rushes:
        # The middle one by its duration. Of an even number it is the slower one of the two.
        middle = sorted(range(len(rushes)), key=rushes.__getitem__)[len(rushes) // 2]
        print(f"\nThe middle round is number {middle + 1}, with {rushes[middle]:.2f} s. Its times:")
        print(json.dumps(all_buyers[middle]))
    return good


if __name__ == "__main__":
    main()
