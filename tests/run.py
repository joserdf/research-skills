"""Run the test modules in parallel processes, one process per module.

    python3 tests/run.py                 every tests/test_*.py
    python3 tests/run.py claimcheck paper  only test_claimcheck.py and test_paper.py
    python3 tests/run.py --jobs 4        at most 4 modules at once (default: the CPU count)

Run it with numpy for the numerical modules: uv run --with numpy python3 tests/run.py.
RESEARCH_SLOW=1 also runs the long calibrations. Exit 0 when every module passes, 1 otherwise.
Standard library only, Python 3.6 syntax.
"""

import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
SKIPPED = re.compile(r"skipped=(\d+)")


def modules(names):
    found = sorted(name[:-3] for name in os.listdir(HERE) if name.startswith("test_") and name.endswith(".py"))
    if not names:
        return found
    wanted = [name if name.startswith("test_") else "test_" + name for name in names]
    unknown = [name for name in wanted if name not in found]
    if unknown:
        print("run: there is no tests/{}.py.".format(unknown[0]), file=sys.stderr)
        sys.exit(2)
    return wanted


def run(module):
    start = time.time()
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", HERE, "-p", module + ".py"],
                          cwd=os.path.dirname(HERE), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          universal_newlines=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return module, done.returncode, done.stdout, time.time() - start


def main():
    parser = argparse.ArgumentParser(description="Run the test modules in parallel processes.")
    parser.add_argument("names", nargs="*", help="modules to run, with or without the test_ prefix")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="modules at once")
    arguments = parser.parse_args()
    if arguments.jobs < 1:
        print("run: --jobs must be 1 or more.", file=sys.stderr)
        return 2
    chosen = modules(arguments.names)
    # Larger modules first, so the slow ones do not start last.
    chosen.sort(key=lambda name: -os.path.getsize(os.path.join(HERE, name + ".py")))
    start, tests, failed = time.time(), 0, []
    with concurrent.futures.ThreadPoolExecutor(max_workers=arguments.jobs) as pool:
        futures = [pool.submit(run, module) for module in chosen]
        for future in concurrent.futures.as_completed(futures):
            module, code, output, seconds = future.result()
            ran = RAN.search(output)
            count = int(ran.group(1)) if ran else 0
            tests += count
            skipped = SKIPPED.search(output)
            note = ", {} skipped".format(skipped.group(1)) if skipped else ""
            if code == 0 and ran:
                print("ok    {:<28} {:>4} tests {:6.1f}s{}".format(module, count, seconds, note))
            else:
                failed.append(module)
                print("FAIL  {:<28} {:>4} tests {:6.1f}s\n{}".format(module, count, seconds, output.rstrip()))
    print("{} modules, {} tests in {:.1f}s: {}".format(
        len(chosen), tests, time.time() - start, "FAILED " + ", ".join(failed) if failed else "OK"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
