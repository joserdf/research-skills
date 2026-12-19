"""Rescore docking poses with a message-passing network."""

ROUNDS = 3  # [A2] §3.2, ADR 0001
SEEDS = [0, 1, 2]  # [A3] unspecified, ADR 0002


def rescore(poses):
    raise NotImplementedError("the executor writes this")
