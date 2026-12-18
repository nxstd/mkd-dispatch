"""Compare planner cores, excluding process startup, protocol and SQL."""
import csv
import random
import statistics
import sys
import time

from bridge import compile_java, run_java
from planner import assign


def case(n):
    rng = random.Random(47 + n)
    jobs = [(t, rng.randint(6, 30)) for t in range(n)]
    options = [(t, c, rng.randint(3, 25)) for t, _ in jobs for c in range(n // 2)
               if rng.random() < 0.25]
    return jobs, options


def main():
    compile_java()
    repeats = 101
    cases = [case(n) for n in (20, 100, 300)]
    results = run_java(cases, repeats)
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['tickets', 'crews', 'candidates', 'feasible', 'matched',
                     'python_median_us', 'java_median_us'])
    for (jobs, edges), (plan, java_times) in zip(cases, results, strict=True):
        for _ in range(50):
            assign(jobs, edges)
        samples = []
        for _ in range(repeats):
            start = time.perf_counter_ns()
            result = assign(jobs, edges)
            samples.append(time.perf_counter_ns() - start)
            if result != plan:
                raise RuntimeError('Plan mismatch')
        limits = dict(jobs)
        writer.writerow([len(jobs), len(jobs) // 2, len(edges),
                         sum(d <= limits[t] for t, _, d in edges), len(plan),
                         statistics.median(samples) / 1000, statistics.median(java_times) / 1000])


if __name__ == '__main__':
    main()
