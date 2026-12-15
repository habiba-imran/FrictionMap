# Frozen model and source attribution

Source: Lisa Grabinger, *Empirical data on the usability of eyenalyzer*, version 1, 2024, https://doi.org/10.5281/zenodo.14287285. The source dataset is licensed under Creative Commons Attribution 4.0 International, https://creativecommons.org/licenses/by/4.0/. No endorsement by the author is implied.

FrictionMap transformed the source performance table into three predictors (duration in milliseconds, click count, and keypress count), encoded the seven difficulty categories as 1–7, created a participant-separated split, and fitted an experimental StandardScaler–Linear Regression pipeline on the 429 training observations. The resulting frozen artifact is an adaptation; it is not the original dataset. It is experimental and has not been validated for new websites. The local copy of `linear_pipeline.joblib` must have SHA-256 `37670ee93df16d25dc0e7ac786c4eee90d2ab2f280fc3c731937fe396035e15b`. The model contains fitted parameters and must be handled as a trusted executable pickle; never load an untrusted replacement.

The Zenodo archive MD5 and all five workbook SHA-256 values matched the project's recorded original-source manifest during deployment preparation. The original workbook files were not retained by this clone and no participant rows are included in this artifact notice or runtime image.
