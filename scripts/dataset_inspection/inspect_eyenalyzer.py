"""Inspect all supplied Eyenalyzer workbooks; never change a workbook."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from pathlib import Path
import numpy as np
import pandas as pd
from openpyxl import load_workbook

from research_common import arguments, digest_file, folders, locate, numeric_summary, table, write_json

PURPOSES = {
    "performance": "One participant-subtask: graded outcome, duration, counts and reported difficulty.",
    "questionnaire": "One participant: background and post-study SUS/UEQ scores; exclude from behavioral baseline.",
    "navigation_method": "One participant-major-task: manually coded navigation choice; no event timestamps.",
    "dialog_boxes": "One manually coded dialog triggering; repeated rows can represent repeated occurrences.",
    "info_fields": "One manually coded info-field triggering; repeated rows can represent repeated occurrences.",
}


def inspect(input_root, output_root):
    folders(output_root)
    processed = output_root / "processed"
    inventory, profiles, categories, nums, histograms, metadata, frames = [], [], [], [], [], {}, {}
    sections = []
    for name, purpose in PURPOSES.items():
        path = locate(input_root, name + ".xlsx")
        wb = load_workbook(path, read_only=False, data_only=False)
        metadata[name] = {
            "sheets": wb.sheetnames,
            "comments": [{"sheet": ws.title, "cell": c.coordinate, "text": c.comment.text}
                         for ws in wb for row in ws for c in row if c.comment],
            "formula_count": sum(c.data_type == "f" for ws in wb for row in ws for c in row),
            "hidden_sheets": [ws.title for ws in wb if ws.sheet_state != "visible"],
            "merged_ranges": {ws.title: list(map(str, ws.merged_cells.ranges)) for ws in wb},
        }
        wb.close()
        for sheet, d in pd.read_excel(path, sheet_name=None).items():
            if len(metadata[name]["sheets"]) != 1:
                raise ValueError("Multiple sheets require an explicit grain decision before feature extraction")
            frames[name] = d
            row = {"file": str(path.relative_to(input_root)), "sheet": sheet, "rows": len(d),
                   "columns": len(d.columns), "participants": d.participant.nunique(),
                   "tasks": d.task.nunique() if "task" in d else None,
                   "duplicate_rows": int(d.duplicated().sum()), "bytes": path.stat().st_size,
                   "sha256": digest_file(path), "purpose": purpose}
            inventory.append(row)
            cols = []
            for c in d:
                info = {"dataset": name, "column": c, "pandas_dtype": str(d[c].dtype),
                        "missing": int(d[c].isna().sum()), "missing_pct": float(d[c].isna().mean() * 100),
                        "unique_nonmissing": d[c].nunique()}
                profiles.append(info)
                cols.append(info)
                if pd.api.types.is_numeric_dtype(d[c]):
                    nums.append({"dataset": name, "column": c, **numeric_summary(d[c])})
                    a = d[c].dropna().to_numpy(dtype=float)
                    if len(a):
                        counts, edges = np.histogram(a, bins=10)
                        histograms.extend({"dataset": name, "column": c, "left": edges[i],
                                           "right": edges[i+1], "count": int(n)} for i, n in enumerate(counts))
                else:
                    categories.extend({"dataset": name, "column": c, "value": str(v), "count": int(n)}
                                      for v, n in d[c].value_counts(dropna=False).items())
            sections.append(f"### {name}.xlsx\n\n{purpose}\n\n{table([row])}\n\n{table(cols)}\n")
    perf = frames["performance"]
    expected = pd.MultiIndex.from_product([perf.participant.unique(), perf.task.unique()])
    observed = pd.MultiIndex.from_frame(perf[["participant", "task"]])
    checks = {
        "duplicate_participant_task": int(perf.duplicated(["participant", "task"]).sum()),
        "missing_participant_task_pairs": len(expected.difference(observed)),
        "difficulty_counts": perf.difficulty.value_counts().to_dict(),
        "score_counts": perf.score.value_counts().to_dict(),
        "participant_rating_counts": perf.groupby("participant").size().to_dict(),
        "orphan_support_participants": {n: sorted(set(d.participant) - set(perf.participant)) for n,d in frames.items()},
        "orphan_support_subtasks": {n: sorted(set(frames[n].task) - set(perf.task)) for n in ["dialog_boxes", "info_fields"]},
        "invalid_numeric": {c: int((pd.to_numeric(perf[c], errors="coerce").isna() | (perf[c] < 0)).sum())
                            for c in ["time", "clicks", "keys"]},
    }
    for n in ["dialog_boxes", "info_fields"]:
        checks[n + "_duplicate_participant_task_id"] = int(frames[n].duplicated(["participant", "task", "id"]).sum())
        checks[n + "_id_range"] = [int(frames[n].id.min()), int(frames[n].id.max())]
    pd.DataFrame(inventory).to_csv(processed / "eyenalyzer_inventory.csv", index=False)
    pd.DataFrame(profiles).to_csv(processed / "eyenalyzer_column_profile.csv", index=False)
    pd.DataFrame(categories).to_csv(processed / "eyenalyzer_categorical_counts.csv", index=False)
    pd.DataFrame(nums).to_csv(processed / "eyenalyzer_numeric_summary.csv", index=False)
    pd.DataFrame(histograms).to_csv(processed / "eyenalyzer_numeric_histograms.csv", index=False)
    write_json(processed / "eyenalyzer_quality.json", checks)
    write_json(processed / "eyenalyzer_workbook_metadata.json", metadata)
    body = "# Eyenalyzer: observed file inspection\n\nGenerated by `analysis/inspect_eyenalyzer.py`; rows exclude the header. Original files were opened read-only for analysis. No session ID or raw event log is supplied. Participant is a grouping key, not a verified session identifier.\n\n"
    body += "\n".join(sections)
    body += "\n## All categorical values and counts\n\n" + table(pd.DataFrame(categories))
    body += "\n\n## Numerical distributions\n\n" + table(pd.DataFrame(nums))
    body += "\n\nTen-bin histograms are in `processed/eyenalyzer_numeric_histograms.csv`. Outliers are descriptive IQR flags; none are deleted.\n\n## Structural checks\n\n```json\n" + __import__("json").dumps(checks, indent=2) + "\n```\n"
    (output_root / "reports" / "eyenalyzer_file_inspection.md").write_text(body, encoding="utf-8")
    print(f"Inspected {len(inventory)} Eyenalyzer sheets; performance {perf.shape}; rating counts {checks['difficulty_counts']}")


if __name__ == "__main__":
    args = arguments(__doc__).parse_args()
    inspect(args.input_root.resolve(), args.output_root.resolve())
