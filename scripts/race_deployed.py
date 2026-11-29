"""Race-condition test against the DEPLOYED app (real network, gunicorn workers, Lakebase).

Fires concurrent POST /api/holds through the app's public API and checks that no seat is ever
held twice. It only holds and releases; it never confirms, so it leaves no permanent bookings.
Every hold it wins is released at the end, even if a check fails.

Auth: a Databricks OAuth U2M token from `databricks auth token -p <profile>` sent as a Bearer
token (docs: dev-tools/databricks-apps/connect-local). You need CAN USE on the app.

    python3 scripts/race_deployed.py                     # defaults below
    python3 scripts/race_deployed.py --showtime 3 --threads 30 --rounds 3

Exit code 0 = all checks passed, 1 = a check failed, 2 = setup problem (auth, no free seats).
Standard library only, so it runs without the venv.
"""

import argparse
import json
import random
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

DEFAULT_URL = "https://movie-booking-dpp-7474646390352053.aws.databricksapps.com"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    # An expired or rejected token makes Apps redirect to the login page; fail loudly instead.
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    def __init__(self, base_url: str, token: str):
        self.base = base_url.rstrip("/")
        self.token = token
        self.opener = urllib.request.build_opener(NoRedirect)

    def call(self, method: str, path: str, body=None, key=None) -> tuple[int, dict | None]:
        headers = {"Authorization": f"Bearer {self.token}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if key:
            headers["X-Reservation-Key"] = key
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=30) as res:
                status, raw, ctype = res.status, res.read(), res.headers.get("Content-Type", "")
        except urllib.error.HTTPError as err:
            status, raw, ctype = err.code, err.read(), err.headers.get("Content-Type", "")
        if status in (301, 302, 303, 307, 308):
            raise SetupError(f"{method} {path}: redirected to login ({status}); token rejected?")
        if not raw:
            return status, None
        if "json" not in ctype:
            raise SetupError(f"{method} {path}: {status} non-JSON response ({ctype})")
        return status, json.loads(raw)


class SetupError(Exception):
    pass


def get_token(profile: str) -> str:
    out = subprocess.run(
        ["databricks", "auth", "token", "-p", profile], capture_output=True, text=True
    )
    if out.returncode != 0:
        raise SetupError(f"databricks auth token failed: {out.stderr.strip()}")
    return json.loads(out.stdout)["access_token"]


def fire_together(fns):
    """Run every fn on its own thread, released at the same instant. Returns (results, timings)."""
    barrier = threading.Barrier(len(fns))
    results, timings = [None] * len(fns), [None] * len(fns)

    def worker(i, fn):
        barrier.wait()
        start = time.monotonic()
        try:
            results[i] = fn()
        except Exception as err:  # noqa: BLE001 - reported as a failure below
            results[i] = err
        timings[i] = (start, time.monotonic())

    threads = [threading.Thread(target=worker, args=(i, fn)) for i, fn in enumerate(fns)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results, timings


def max_in_flight(timings) -> int:
    """Most requests that were open at the same moment: shows the race really happened."""
    events = sorted([(s, 1) for s, _ in timings] + [(e, -1) for _, e in timings])
    best = current = 0
    for _, delta in events:
        current += delta
        best = max(best, current)
    return best


class Run:
    def __init__(self, client: Client, showtime_id: int):
        self.client = client
        self.showtime_id = showtime_id
        self.failures: list[str] = []
        self.to_release: list[dict] = []

    def check(self, ok: bool, message: str):
        print(("  PASS " if ok else "  FAIL ") + message)
        if not ok:
            self.failures.append(message)

    def seat_map(self) -> dict[int, dict]:
        status, body = self.client.call("GET", f"/api/showtimes/{self.showtime_id}/seats")
        if status != 200:
            raise SetupError(f"seat map: {status} {body}")
        return {s["seat_id"]: s for s in body["seats"]}

    def hold(self, seat_ids):
        return self.client.call(
            "POST", "/api/holds", {"showtime_id": self.showtime_id, "seat_ids": seat_ids}
        )

    def release_all(self):
        while self.to_release:
            hold = self.to_release.pop()
            status, body = self.client.call(
                "DELETE", f"/api/holds/{hold['booking_id']}", key=hold["reservation_key"]
            )
            self.check(status == 204, f"release {hold['booking_id'][:8]} -> {status}")

    def classify(self, results):
        wins, conflicts, other = [], 0, []
        for r in results:
            if isinstance(r, Exception):
                other.append(repr(r))
            elif r[0] == 201:
                wins.append(r[1])
                self.to_release.append(r[1])
            elif r[0] == 409 and r[1] and r[1].get("error") == "SEAT_UNAVAILABLE":
                conflicts += 1
            else:
                other.append(f"{r[0]} {r[1]}")
        return wins, conflicts, other

    def same_seat(self, seat_id: int, threads: int):
        print(f"\n[same seat] {threads} concurrent holds on seat_id {seat_id}")
        results, timings = fire_together([lambda: self.hold([seat_id])] * threads)
        wins, conflicts, other = self.classify(results)
        print(f"  {len(wins)} won, {conflicts} got 409, max {max_in_flight(timings)} in flight")
        self.check(len(wins) == 1, f"exactly one hold won (got {len(wins)})")
        self.check(conflicts == threads - 1, f"all others got 409 SEAT_UNAVAILABLE ({conflicts})")
        self.check(not other, f"no unexpected responses {other[:3]}")
        if len(wins) == 1:
            self.check(self.seat_map()[seat_id]["status"] == "HELD", "seat map shows it HELD")

    def overlapping(self, seat_ids: list[int], threads: int, rng: random.Random):
        print(f"\n[overlapping] {threads} concurrent holds over seat_ids {seat_ids}")
        max_size = min(3, len(seat_ids))
        requests = [rng.sample(seat_ids, rng.randint(1, max_size)) for _ in range(threads)]
        results, timings = fire_together([lambda s=s: self.hold(s) for s in requests])
        wins, conflicts, other = self.classify(results)
        print(f"  {len(wins)} won, {conflicts} got 409, max {max_in_flight(timings)} in flight")
        claimed = [seat for w in wins for seat in w["seat_ids"]]
        self.check(len(claimed) == len(set(claimed)), "no seat is in two winning holds")
        self.check(not other, f"no unexpected responses {other[:3]}")
        seats = self.seat_map()
        self.check(all(seats[s]["status"] == "HELD" for s in claimed), "every won seat shows HELD")

    def all_available(self, seat_ids):
        seats = self.seat_map()
        still = [s for s in seat_ids if seats[s]["status"] != "AVAILABLE"]
        self.check(not still, f"after release, all test seats are AVAILABLE again {still}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--profile", default="lakebase")
    parser.add_argument("--showtime", type=int, help="showtime_id (default: first upcoming)")
    parser.add_argument("--threads", type=int, default=20)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    try:
        client = Client(args.url, get_token(args.profile))
        status, health = client.call("GET", "/api/health")
        if status != 200:
            raise SetupError(f"/api/health: {status} {health}")
        if args.showtime is None:
            status, catalog = client.call("GET", "/api/catalog")
            if status != 200 or not catalog["showtimes"]:
                raise SetupError(f"/api/catalog: {status}, no upcoming showtimes")
            args.showtime = catalog["showtimes"][0]["showtime_id"]
        run = Run(client, args.showtime)
        free = sorted(s for s, seat in run.seat_map().items() if seat["status"] == "AVAILABLE")
        if len(free) < 2:
            raise SetupError(f"showtime {args.showtime} has {len(free)} free seats; need 2+")
    except SetupError as err:
        print(f"SETUP: {err}", file=sys.stderr)
        return 2

    print(f"{args.url}  showtime {args.showtime}  free seat_ids {free}")
    rng = random.Random(args.seed)
    test_seats = free[:6]
    try:
        for r in range(args.rounds):
            if args.rounds > 1:
                print(f"\n=== round {r + 1}/{args.rounds} ===")
            run.same_seat(rng.choice(test_seats), args.threads)
            run.release_all()
            run.overlapping(test_seats, args.threads, rng)
            run.release_all()
            run.all_available(test_seats)
    except SetupError as err:
        run.failures.append(str(err))
        print(f"  FAIL {err}")
    finally:
        run.release_all()  # never leave holds behind

    print(f"\n{'FAILED' if run.failures else 'PASSED'}: {len(run.failures)} failure(s)")
    return 1 if run.failures else 0


if __name__ == "__main__":
    sys.exit(main())
