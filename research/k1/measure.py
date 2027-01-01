"""Instrument the original receiver runner without changing its scoring logic."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from time import perf_counter_ns

parser = argparse.ArgumentParser()
parser.add_argument("receiver", type=Path)
parser.add_argument("site", type=Path)
parser.add_argument("out", type=Path)
args = parser.parse_args()
sys.path.insert(0, str(args.receiver.resolve()))
import evaluate_receivers as study

timings = {}
original = study.replay


async def timed(case, *rest):
    from deploom_mcp import server
    handler = server.get_shared_migration_knowledge_batch_tool

    async def measured(**kw):
        start = perf_counter_ns()
        result = await handler(**kw)
        timings[case["id"]] = {"ms": (perf_counter_ns() - start) / 1e6,
                               "bytes": len(result.content[0].text.encode())}
        return result

    server.get_shared_migration_knowledge_batch_tool = measured
    try:
        return await original(case, *rest)
    finally:
        server.get_shared_migration_knowledge_batch_tool = handler


study.replay = timed
args.test_key = None
asyncio.run(study.run(args))
if len(timings) != 75:
    raise ValueError("Missing timing measurements, inspect original failed cases")
(args.out / "performance.json").write_text(json.dumps(timings))
