"""不带既有结果重建 01–07，并与已交付指标、表格逐项比对；08 的墙钟不能做字节比较。"""
import json
import os
import shutil
import subprocess
import tempfile
import venv
from pathlib import Path

from audit import CHECKS, HERE, INPUTS, ROOT, digest, publish


def extra_inputs(snap):
    # 各任务允许附带不同的摘要布局；只复制显式登记的现行资料，不递归复制项目。
    if "files" in snap:
        return [r["path"] for r in snap["files"].values()]
    return list(snap.get("sha256", snap.get("source_sha256", {})))


def compare(task, rebuilt):
    expected = [p.relative_to(task) for p in (task / "tables").glob("*.csv")]
    assert set(expected) == {p.relative_to(rebuilt) for p in (rebuilt / "tables").glob("*.csv")}
    for path in [Path("summary.md"), *expected]:
        assert digest(task / path) == digest(rebuilt / path), (task.name, path)
    original = json.loads((task / "metrics.json").read_bytes())
    fresh = json.loads((rebuilt / "metrics.json").read_bytes())
    if task.name == "TASK-06":
        original.pop("generated_at")
        fresh.pop("generated_at")
    assert original == fresh, task
    return {"csv_byte_identical": len(expected), "summary_byte_identical": True,
            "metrics_values_identical": True, "excluded_metadata": ["generated_at"] if task.name == "TASK-06" else []}


def main():
    checks = {}
    with tempfile.TemporaryDirectory(prefix="everrealm-astra-rebuild-") as tmp:
        root = Path(tmp)
        venv.EnvBuilder(with_pip=False).create(root / "venv")
        tasks = [HERE / f"TASK-{i:02}" for i in range(1, 8)]
        inputs = set(CHECKS + INPUTS)
        for task in tasks:
            snap = json.loads((task / "metrics.json").read_bytes())["source_snapshots"]
            inputs.update(ROOT / p for p in extra_inputs(snap))
            inputs.update(p for p in task.iterdir() if p.suffix in (".py", ".cpp", ".sh"))
        for src in inputs:
            assert src.is_relative_to(ROOT) and "废弃" not in src.parts
            dst = root / src.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        for task in tasks:
            rebuilt = root / task.relative_to(ROOT)
            assert not (rebuilt / "tables").exists() and not (rebuilt / "metrics.json").exists()
            # 不继承用户 Python 包、路径、解释器注入或生成时间覆盖。
            env = dict(PATH=str(root / "venv/bin") + os.pathsep + os.environ["PATH"], HOME=str(root),
                       PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONHASHSEED="0",
                       PYTHONDONTWRITEBYTECODE="1", JOBS="4")
            run = subprocess.run(["bash", str(rebuilt / "reproduce.sh")], env=env, cwd=root,
                                 capture_output=True, encoding="utf-8")
            if run.returncode:
                raise RuntimeError(f"{task.name} clean rebuild\n{run.stdout}\n{run.stderr}")
            checks[task.name] = compare(task, rebuilt)
            print(f"{task.name}: clean rebuild PASS", flush=True)
    publish({"evidence": "[实测脚本]", "seed": 20261231, "tasks": checks}, "clean-check.json")


if __name__ == "__main__":
    main()
