"""Build the no-server demo from the same website and the ads in the database.

    python -m scripts.build_demo OUT_DIR MODEL_DIR ORT_RUNTIME.wasm
"""

import asyncio
import json
import re
import shutil
import sys
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.models.job import Job
from app.services.search_service import to_out

ORT = "https://cdn.jsdelivr.net/npm/onnxruntime-web@{v}/dist/ort.wasm.min.js"


async def main(out: Path, model: Path, runtime: Path, version: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    html = Path("frontend/index.html").read_text()
    scripts = "".join(f'<script src="{s}"></script>' for s in (ORT.format(v=version), "rules.js", "engine.js", "demo.js"))
    (out / "index.html").write_text(re.sub(r"<!--backend-->.*?<!--/backend-->", scripts, html))
    for f in ("frontend/app.js", "demo/rules.js", "demo/engine.js", "demo/demo.js"):
        shutil.copy(f, out)
    vocab = json.loads((model / "tokenizer.json").read_text())["model"]["vocab"]
    (out / "vocab.json").write_text(json.dumps(sorted(vocab, key=vocab.get), ensure_ascii=False))
    shutil.copy(model / "model.onnx", out / "model.wasm")
    shutil.copy(runtime, out / "runtime.wasm")
    engine = create_engine(get_settings().database_url)
    async with create_session_factory(engine)() as s:
        rows = (await s.scalars(select(Job).order_by(Job.posted_on.desc()))).all()
        jobs = [{**to_out(j).model_dump(mode="json"), "id": j.source_id, "v": [round(float(x), 4) for x in j.embedding]} for j in rows]
    (out / "jobs.json").write_text("[\n" + ",\n".join(json.dumps(j, ensure_ascii=False) for j in jobs) + "\n]")
    await engine.dispose()
    print(len(jobs), "jobs ->", out)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]))
