"""Build the no-server demo from the same website and the ads in the database.

    python -m scripts.build_demo OUT_DIR MODEL_DIR ORT_RUNTIME.wasm
"""

import asyncio
import base64
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.models.job import Job
from app.services.resume_service import job_facts

ORT = "https://cdn.jsdelivr.net/npm/onnxruntime-web@{v}/dist/ort.wasm.min.js"


def pack(v) -> str:
    """384 numbers in 512 characters."""

    a = np.asarray(v, dtype=np.float32)
    return base64.b64encode((a / np.abs(a).max() * 127).round().astype(np.int8).tobytes()).decode()


def demo_job(j: Job) -> dict:
    facts = job_facts(j)
    for r, row in zip(facts["requirements"], j.requirements):
        r["v"] = pack(row.embedding)
    return {**facts, "id": j.source_id, "v": [round(float(x), 4) for x in j.embedding]}


async def main(out: Path, model: Path, runtime: Path, version: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    html = Path("frontend/index.html").read_text()
    scripts = "".join(f'<script src="{s}"></script>' for s in (ORT.format(v=version), "engine.js", "resume-engine.js", "demo.js"))
    (out / "index.html").write_text(re.sub(r"<!--backend-->.*?<!--/backend-->", scripts, html))
    for f in ("frontend/app.js", "frontend/rules.js", "frontend/resume-file.js", "frontend/resume.js", "demo/engine.js", "demo/resume-engine.js", "demo/demo.js"):
        shutil.copy(f, out)
    vocab = json.loads((model / "tokenizer.json").read_text())["model"]["vocab"]
    (out / "vocab.json").write_text(json.dumps(sorted(vocab, key=vocab.get), ensure_ascii=False))
    shutil.copy(model / "model.onnx", out / "model.wasm")
    shutil.copy(runtime, out / "runtime.wasm")
    engine = create_engine(get_settings().database_url)
    async with create_session_factory(engine)() as s:
        rows = (await s.scalars(select(Job).options(selectinload(Job.requirements)).order_by(Job.posted_on.desc()))).all()
        jobs = [demo_job(j) for j in rows]
    (out / "jobs.json").write_text("[\n" + ",\n".join(json.dumps(j, ensure_ascii=False) for j in jobs) + "\n]")
    await engine.dispose()
    print(len(jobs), "jobs ->", out)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]))
