"""Time the demo and generated factories on this computer. Prints Markdown.

Times cover Python work only: no browser, network or database. Generated
factories test size, and say nothing about a real plant.
"""
import csv
import json
import os
import platform
import statistics
import subprocess
import sys
import tracemalloc
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import app
import scenario
import witness
from engine import DATA, simulate

START = date(2027, 1, 4)


def factory(root, operations, shape):
    """Write a factory with the same files as data/. It is fully determined by size and shape."""
    orders = max(1, operations // 5)
    tasks, links = [], []
    for i in range(operations):
        tasks.append([f"T{i}", f"Operation {i}", 1 + i % 4, ""])
        if shape == "chain":
            links.append([f"T{i - 1}" if i else "P0", f"T{i}"])
        else:
            # Lines of 10 operations. Each also needs an order, and every third takes a part from the line before.
            links.append([f"P{i % orders}", f"T{i}"])
            if i % 10:
                links.append([f"T{i - 1}", f"T{i}"])
            if i % 3 == 0 and i >= 10:
                links.append([f"T{i - 10}", f"T{i}"] if i % 100 >= 10 else [f"P{(i + 1) % orders}", f"T{i}"])
    ends = [operations - 1] if shape == "chain" else range(9, operations, 10)
    for i in ends:
        tasks.append([f"S{i}", f"Delivery {i}", 0, (START + timedelta(days=60)).isoformat()])
        links.append([f"T{i}", f"S{i}"])
    seen = {tuple(x) for x in links}
    for name, head, rows in (("orders.csv", ["id", "name", "eta"], [[f"P{i}", f"Order {i}", (START + timedelta(days=i % 15)).isoformat()] for i in range(orders)]),
                             ("tasks.csv", ["id", "name", "days", "due"], tasks), ("dependencies.csv", ["before", "after"], sorted(seen))):
        with (root / name).open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([head, *rows])
    event = {**json.loads((DATA / "witness.json").read_text(encoding="utf-8")), "blocks": "T0"}
    (root / "witness.json").write_text(json.dumps(event), encoding="utf-8")
    return orders + len(tasks), len(seen)


def measure(work, runs):
    work()
    times = []
    for _ in range(runs):
        start = perf_counter()
        work()
        times.append((perf_counter() - start) * 1000)
    return statistics.median(times), max(times)


def peak(work):
    tracemalloc.start()
    work()
    size = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return size / 1e6


def processor():
    if sys.platform == "darwin":
        return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    return platform.processor() or platform.machine()


def ask(path, query=""):
    status, _, body = app.answer(path, query)
    if status != 200:
        raise RuntimeError(f"{path} returned {status}: {body}")


def main():
    base = dict(order="PO-71", delay=14, hold=False, materials=True, source="curated", import_snapshot=None, option=None, witness=None)
    demo = [("Schedule", lambda: ask("/api/scenario", "delay=14")), ("Schedule with material check", lambda: ask("/api/scenario", "delay=14&materials=1")),
            ("Import preview", lambda: ask("/api/import")), ("Recovery comparison", lambda: ask("/api/recovery", "delay=14")),
            ("Briefing", lambda: ask("/api/briefing", "delay=14")), ("Replay from stored files", lambda: scenario.run(base, scenario.read_files()))]
    if witness.AVAILABLE:
        demo.insert(4, ("Schedule with 9 signed events", lambda: ask("/api/scenario", "delay=14&witness=9")))
    print("# Benchmark\n\nMeasured by benchmark.py. Results apply to this computer and these inputs only.\n")
    print("| Setting | Value |\n|---|---|")
    for k, v in (("Date", date.today()), ("Processor", processor()), ("Logical cores", os.cpu_count()), ("System", platform.platform()),
                 ("Python", platform.python_version()), ("Engine", scenario.engine_version()), ("Command", "`python benchmark.py`")):
        print(f"| {k} | {v} |")
    print("\n## Demo requests\n\nEach row is 50 runs after one warm-up, including file reads and JSON output.\n\n| Request | Median ms | Slowest ms |\n|---|---:|---:|")
    for name, work in demo:
        mid, worst = measure(work, 50)
        print(f"| {name} | {mid:.1f} | {worst:.1f} |")
    print("\n## Generated factories\n\nEach row is 5 runs of one full schedule after one warm-up, including file reads and JSON output. Memory is the peak Python allocation in a separate run.\n")
    print("| Shape | Operations | Items | Links | Median ms | Slowest ms | Peak MB | JSON MB |\n|---|---:|---:|---:|---:|---:|---:|---:|")
    for shape, sizes in (("Lines", (100, 1000, 10000)), ("Single chain", (100, 500, 1000))):
        for size in sizes:
            with TemporaryDirectory() as tmp:
                items, links = factory(Path(tmp), size, "chain" if shape == "Single chain" else "lines")
                work = lambda: json.dumps(simulate("P0", 14, root=Path(tmp)), default=str)
                mid, worst = measure(work, 5)
                print(f"| {shape} | {size:,} | {items:,} | {links:,} | {mid:,.0f} | {worst:,.0f} | {peak(work):,.0f} | {len(work()) / 1e6:,.1f} |", flush=True)


if __name__ == "__main__":
    main()
