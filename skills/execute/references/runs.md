# Runs in detail

The rules for runs in the research-skills rules hold here too: every result
comes from a run started with `record_run.py`. This file adds what a long or
remote execution needs. Commands are written from inside the experiment
folder.

## Outputs and checks

- `{run_dir}/outputs/` exists when the command starts. Git ignores it. It is a
  link to `outputs/<experiment>/<run>/` in the project folder, so the files
  outlive the worktree.
- A command reads a large file of an earlier run under `runs/<run>/outputs/`,
  or under `../<experiment>/runs/<run>/outputs/` for another experiment. Name
  each file that the command reads with `--input <name>=<path>`, which records
  its size and hash.
- The recorder checks all output files, simulations included. Read
  `extra.checks.rng` in `run.json`, and tell the user about matches and gaps
  that affect a result.

## Runs on other machines

A machine is a git remote of this clone, and `git remote -v` lists the ones
that are set up. Set a machine up once, from the project folder:

    python3 .agents/skills/harness/remote.py add <machine> <user>@<host>:<folder>

To run there, put `remote.py run <machine> --` in front of the command:

    python3 ../../.agents/skills/harness/remote.py run <machine> -- python3 ../../.agents/skills/harness/record_run.py --label <label> --purpose "<one sentence>" -- <command>

- On a machine without a job scheduler, add `--detach` to a command that takes
  long, so that it goes on after the connection closes.
- On a cluster, the command is the submission, such as `sbatch job.sbatch`. The
  job script is a file of the experiment, and it calls `record_run.py` as above.
- Where the nodes that run jobs have no internet, build the environment on the
  login node before the submission, with `remote.py run <machine> -- <command>`.
  Prepare the checker's dependencies and index there too, using
  `uv run --no-config --no-project --script ../../.agents/skills/harness/output_checks.py --prepare`
  with the same `XDG_CACHE_HOME` and `UV_CACHE_DIR` as the job.
- To learn when a run is over, start `wait` as a background command and go on
  with other work. It takes the number that `sbatch` or `run --detach` printed:

      python3 ../../.agents/skills/harness/remote.py wait <machine> --job <number>
      python3 ../../.agents/skills/harness/remote.py wait <machine> --process <number>

  When the job or the process is over, it brings the run folders back and
  prints one line for each run.
- When the user asked for a message at the end of a run, put the command that
  sends it after `wait` on the same line, and send what `wait` printed.
- A run that is still `running` after `wait` ended was killed outright. Mark it
  with `python3 ../../.agents/skills/harness/mark_dead.py <run>`.
- `python3 ../../.agents/skills/harness/remote.py fetch <machine>`
  brings the run folders back at any other time. After either, update the table
  of runs and commit. The `outputs/` folders stay on the machine, so a run that
  reads one of them runs there too.
- Do not edit anything on the machine. Change it here, commit and run again.

## Long executions

- A watchdog on each machine that holds long runs writes down the runs in
  trouble while nobody looks: DEAD (the `record_run.py` of a running record is
  gone), STALE (no file of the run changed for 30 minutes, or `--stale-after`)
  and IDLE (its GPUs unused). Register the experiment folder and start it,
  there or through `remote.py run <machine> --detach --`:

      python3 ../../.agents/skills/harness/watchdog.py add . --start

  Read `watchdog.py status` and `watchdog.py alerts` at every check and at the
  start of a session. It only reports: you decide, mark a dead run with
  `mark_dead.py`, and record a blocker.
- A wave with more runs than can start at once runs as a queue. Write its
  manifest, `queues/<wave>.json` (the jobs or a grid of them, a parallel cap,
  GPU slots, out-of-memory retries; the format is at the top of
  `wave_queue.py`), commit it, check it and start it in the background, there
  or through `remote.py run <machine> --detach --`:

      python3 ../../.agents/skills/harness/wave_queue.py check queues/W2.json
      python3 ../../.agents/skills/harness/wave_queue.py run queues/W2.json

  `wave_queue.py show` prints each job's state. A stuck or blocked job is a
  blocker. On a Slurm cluster, `wave_queue.py slurm queues/W2.json --submit`
  submits the wave as one job array; follow it with `remote.py wait --job`.

## The stop gate

In Claude Code a Stop hook (`stop_gate.py`, in `.claude/settings.json`)
reminds you once of the open waves of an active experiment when you end a
turn. Go on with what does not wait on them; when only background runs are
left, say which ones and stop. `RESEARCH_STOP_GATE=off` turns it off.
