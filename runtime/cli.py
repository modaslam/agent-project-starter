"""Shared argparse configuration options for execution and local diagnostics."""

import argparse


def add_runtime_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", help="JSON configuration; never put credentials here")
    for key in (
        "provider",
        "model",
        "service",
        "skill",
        "store",
        "database",
        "project",
        "user",
        "agent",
        "session",
        "action",
        "fact_id",
        "fact",
        "source",
        "instructions_file",
        "agent_definition",
        "log_backend",
        "log_level",
        "log_file",
        "metrics_backend",
        "metrics_file",
    ):
        parser.add_argument("--" + key.replace("_", "-"), default=argparse.SUPPRESS)
    for key in (
        "max_rounds",
        "max_calls",
        "ttl_seconds",
        "max_context_bytes",
        "max_output_tokens",
        "log_max_bytes",
        "log_backup_count",
    ):
        parser.add_argument("--" + key.replace("_", "-"), type=int, default=argparse.SUPPRESS)
    parser.add_argument("--request-timeout", type=float, default=argparse.SUPPRESS)
    parser.add_argument("--deadline", type=float, default=argparse.SUPPRESS)
    for key in ("resume", "enable_memory", "recover_read_only"):
        parser.add_argument(
            "--" + key.replace("_", "-"),
            action=argparse.BooleanOptionalAction,
            default=argparse.SUPPRESS,
        )
    parser.add_argument(
        "--memory-id", dest="memory_ids", action="append", default=argparse.SUPPRESS
    )
