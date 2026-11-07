# Zainab: start here
This folder is independently usable. Copy the entire folder, install `requirements.txt`, then run:
```powershell
python scripts/load_datasets.py
python scripts/validate_package.py
```
No raw data, website, sibling workspace or machine-specific path is required.

Read [the handoff report](DATASET_HANDOFF_REPORT.md), [feature dictionary](documentation/FEATURE_DICTIONARY.md), [training guidance](documentation/09_ML_TRAINING_GUIDELINES.md) and [final preparation report](documentation/FINAL_DATA_PREPARATION_REPORT.md).

```python
import sys
sys.path.insert(0, 'scripts')
from load_datasets import load_eyenalyzer, load_dux, load_synthetic
X_train, y_train, train_groups, train_metadata = load_eyenalyzer('train')
X_test, y_test, test_groups, test_metadata = load_eyenalyzer('test')
dux_tables = load_dux()  # no difficulty y
X_sim, assigned_condition, sim_groups, sim_metadata = load_synthetic()
```
Eyenalyzer X has only duration_ms, click_count and keypress_count. Preserve 429 train/104 test rows and participant groups. Synthetic X has the 19 named candidate features from the dictionary; returned y is explicitly an assigned condition, never human difficulty. Both tasks of one seeded context belong to the same fold. Labels, IDs, profiles, seeds, outcomes and variant/scenario metadata are excluded from X. No preprocessing is fitted by the loaders.

`datasets/human` contains empty header files solely for mode-separation validation. No genuine human custom observations exist in this package. All 500 synthetic human ratings are missing. Do not construct a unified target or merge these sources.
