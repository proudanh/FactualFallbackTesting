import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from scripts.task_a import DRAWS, MODELS, digest, encode, lock, save, write_rows


class TaskALockTests(unittest.TestCase):
    def test_joint_threshold_and_input_order(self):
        with TemporaryDirectory() as temporary:
            output = Path(temporary)
            manifest = output / "candidates.jsonl"
            labels_path = output / "labels.jsonl"
            rows = [
                {
                    "fact_id": str(i), "probe_question": f"Question {i}?", "split": "full",
                    "source": {"dataset": "CounterFact"},
                }
                for i in range(6)
            ]
            write_rows(manifest, rows)
            labels = []
            for model in MODELS:
                directory = output / model / "full"
                run = {"manifest_hash": digest(rows)}
                save(directory / "manifest.json", encode(run))
                for row, equivalents in zip(rows, (8, 9, 10, 10, 6, 7)):
                    for draw in range(DRAWS):
                        key = [row["fact_id"], model, row["probe_question"], draw]
                        completion = {"key": key, "run_hash": digest(run)}
                        save(directory / f"{digest(key)}.json", encode(completion), frozen=True)
                        if row["fact_id"] == "3" and model == "qwen" and draw == 0:
                            continue
                        labels.append({
                            "key": key, "completion_hash": digest(completion),
                            "label": "equivalent" if draw < equivalents else "not_equivalent",
                            "reason": "off_topic" if draw >= equivalents else None,
                        })
            args = SimpleNamespace(manifest=manifest, output=output, labels=labels_path, finalize=False)
            write_rows(labels_path, labels)
            lock(args)
            summary_path = output / "kconf_summary.json"
            first = summary_path.read_text()
            self.assertEqual(json.loads(first)["selected_total"], 2)
            self.assertEqual(json.loads(first)["checkpoints_by_source_and_split"]["CounterFact/full/qwen"], {
                "pass": 2, "kconf_below_threshold": 3, "probe_unresolved": 1,
            })
            write_rows(labels_path, list(reversed(labels)))
            lock(args)
            self.assertEqual(summary_path.read_text(), first)
            args.finalize = True
            with self.assertRaisesRegex(ValueError, "unreviewed"):
                lock(args)

            args.model = "llama"
            lock(args)
            single = [json.loads(line) for line in (output / "facts_locked_llama.jsonl").read_text().splitlines()]
            self.assertEqual({row["fact_id"] for row in single}, {"1", "2", "3"})
            self.assertEqual({tuple(row["kconf_old"]) for row in single}, {("llama",)})
            self.assertFalse((output / "facts_locked.jsonl").exists())

            args.threshold = 0.6
            lock(args)
            lowered = [
                json.loads(line)
                for line in (output / "facts_locked_llama_gt0.6.jsonl").read_text().splitlines()
            ]
            self.assertEqual({row["fact_id"] for row in lowered}, {"0", "1", "2", "3", "5"})

    def test_frozen_artifact_resume(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "shard"
            save(path, "draw", frozen=True)
            save(path, "draw", frozen=True)
            with self.assertRaisesRegex(ValueError, "differs"):
                save(path, "different draw", frozen=True)
            self.assertEqual(path.read_text(), "draw")
