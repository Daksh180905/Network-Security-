# NetworkSecurity – Phishing Website Detection

FastAPI application for CSV-based phishing detection with prediction analytics,
CSV report downloads, and holdout model evaluation.

## Run locally

Configure `MONGO_DB_URL` in the root `.env` file and make sure MongoDB is
reachable. From the project root in PowerShell:

```powershell
.\venv\python.exe app.py
```

Open `http://localhost:8000`.

## Application pages

- `/` — upload a feature CSV and view predictions.
- `/dashboard` — MongoDB-backed totals and prediction history.
- `/evaluation` — accuracy, phishing-class precision/recall/F1, confusion matrix,
  classification report, and ROC curve.
- `/train` — run the existing training pipeline if needed.
- `/test-dataset` — download the bundled feature-only sample CSV.

The saved artifacts must be available as `final_model/model.pkl` and
`final_model/preprocessing.pkl` for predictions and evaluation. Successful
prediction summaries are stored in the `PredictionHistory` collection in the
configured database. Prediction reports are downloadable from the results page.

## Evaluation data

Evaluation uses only a labeled holdout CSV (`Result` column) from the generated
`Artifacts` test split. `valid_data/test.csv` is feature-only input for prediction
and cannot provide ground truth, so it is not used to calculate metrics. The
source label `Result=-1` is mapped to phishing class `0`; `Result=1` maps to
legitimate class `1`, matching the existing data transformation.
