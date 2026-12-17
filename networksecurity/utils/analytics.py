from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

from networksecurity.constant.training_pipeline import TARGET_COLUMN

PHISHING_CLASS = 0
LEGITIMATE_CLASS = 1
CLASS_NAMES = {
    PHISHING_CLASS: "Phishing",
    LEGITIMATE_CLASS: "Legitimate",
}


class EvaluationDataError(ValueError):
    """Raised when an honest evaluation cannot be calculated from available data."""


def store_prediction_summary(collection, *, total, phishing, legitimate):
    collection.insert_one(
        {
            "created_at": datetime.now(timezone.utc),
            "total_records": int(total),
            "phishing_predictions": int(phishing),
            "legitimate_predictions": int(legitimate),
        }
    )


def get_prediction_dashboard(collection):
    summary = next(
        collection.aggregate(
            [
                {
                    "$group": {
                        "_id": None,
                        "total_records": {"$sum": "$total_records"},
                        "phishing_predictions": {"$sum": "$phishing_predictions"},
                        "legitimate_predictions": {"$sum": "$legitimate_predictions"},
                    }
                }
            ]
        ),
        {},
    )

    total = int(summary.get("total_records", 0))
    phishing = int(summary.get("phishing_predictions", 0))
    legitimate = int(summary.get("legitimate_predictions", 0))
    events = list(
        collection.find(
            {},
            {
                "_id": 0,
                "created_at": 1,
                "total_records": 1,
                "phishing_predictions": 1,
                "legitimate_predictions": 1,
            },
        )
        .sort("created_at", -1)
        .limit(30)
    )
    events.reverse()

    timestamps = []
    analyzed_records = []
    for event in events:
        created_at = event.get("created_at")
        if created_at is None:
            continue
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        timestamps.append(created_at.astimezone(timezone.utc).isoformat())
        analyzed_records.append(int(event.get("total_records", 0)))

    return {
        "total": total,
        "phishing": phishing,
        "legitimate": legitimate,
        "phishing_percentage": (phishing / total * 100) if total else 0,
        "has_data": total > 0,
        "history_timestamps": timestamps,
        "history_records": analyzed_records,
    }


def _find_labeled_test_dataset(base_dir, model_path):
    artifacts_dir = base_dir / "Artifacts"
    candidates = []
    if artifacts_dir.is_dir():
        candidates.extend(artifacts_dir.glob("*/data_validation/validated/test.csv"))
        candidates.extend(artifacts_dir.glob("*/data_ingestion/ingested/test.csv"))

    user_test_path = base_dir / "valid_data" / "test.csv"
    if user_test_path.is_file():
        candidates.append(user_test_path)

    unique_candidates = {path.resolve() for path in candidates if path.is_file()}
    model_mtime = model_path.stat().st_mtime
    before_model = [
        path for path in unique_candidates if path.stat().st_mtime <= model_mtime
    ]
    ordered_candidates = sorted(
        before_model or unique_candidates,
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    unlabeled_paths = []
    for path in ordered_candidates:
        try:
            columns = pd.read_csv(path, nrows=0).columns
        except (
            OSError,
            pd.errors.EmptyDataError,
            pd.errors.ParserError,
            UnicodeDecodeError,
        ):
            continue
        if TARGET_COLUMN in columns:
            return path
        unlabeled_paths.append(path)

    if unlabeled_paths:
        source = unlabeled_paths[0].relative_to(base_dir).as_posix()
        raise EvaluationDataError(
            f"The available test CSV ({source}) has no '{TARGET_COLUMN}' ground-truth "
            "column. Evaluation requires a labeled holdout test set."
        )
    raise EvaluationDataError(
        "No labeled holdout test CSV was found in the training artifacts. "
        "Training data and unlabeled prediction CSVs cannot be used for evaluation."
    )


def _normalize_test_labels(labels):
    series = pd.Series(labels)
    if series.isna().any():
        raise EvaluationDataError(f"The '{TARGET_COLUMN}' test labels contain missing values.")
    values = set(series.unique().tolist())
    if not values:
        raise EvaluationDataError("The test dataset has no target labels.")
    # The source Result uses -1 for phishing and 1 for legitimate; training maps -1 to 0.
    if values.issubset({-1, 1}):
        normalized = series.replace({-1: 0, 1: 1})
    elif values.issubset({0, 1}):
        normalized = series
    else:
        raise EvaluationDataError(
            f"Unsupported '{TARGET_COLUMN}' labels: {sorted(values)}. "
            "Expected -1/1 from the source dataset or 0/1 after the pipeline mapping."
        )
    return normalized.astype(int).to_numpy()


def evaluate_saved_model(base_dir, preprocessor, model, model_path):
    test_path = _find_labeled_test_dataset(base_dir, model_path)
    test_df = pd.read_csv(test_path)
    if test_df.empty:
        raise EvaluationDataError("The labeled holdout test dataset is empty.")
    if TARGET_COLUMN not in test_df.columns:
        raise EvaluationDataError(
            f"The selected test dataset does not contain '{TARGET_COLUMN}'."
        )

    y_true = _normalize_test_labels(test_df[TARGET_COLUMN])
    if set(np.unique(y_true)) != {0, 1}:
        raise EvaluationDataError(
            "ROC-AUC requires both Phishing and Legitimate examples in the test set."
        )

    features = test_df.drop(columns=[TARGET_COLUMN])
    try:
        transformed_features = preprocessor.transform(features)
        raw_predictions = np.asarray(model.predict(transformed_features))
    except (ValueError, TypeError, AttributeError) as error:
        raise EvaluationDataError(
            f"The saved model could not evaluate the labeled test CSV: {error}"
        ) from error

    if not set(np.unique(raw_predictions)).issubset({0, 1}):
        raise EvaluationDataError(
            "The saved model returned labels outside the expected binary classes."
        )
    y_pred = raw_predictions.astype(int)

    classes = list(getattr(model, "classes_", []))
    if set(classes) != {0, 1}:
        raise EvaluationDataError(
            "The saved model does not expose the expected binary classes 0 and 1."
        )

    if hasattr(model, "predict_proba"):
        probabilities = np.asarray(model.predict_proba(transformed_features))
        phishing_scores = probabilities[:, classes.index(0)]
    elif hasattr(model, "decision_function"):
        decision_scores = np.asarray(model.decision_function(transformed_features))
        if decision_scores.ndim != 1:
            raise EvaluationDataError(
                "ROC-AUC calculation requires binary decision scores."
            )
        phishing_scores = (
            decision_scores if classes[1] == 0 else -decision_scores
        )
    else:
        raise EvaluationDataError(
            "The saved model does not support probability or decision scores for ROC-AUC."
        )

    report = classification_report(
        y_true,
        y_pred,
        labels=[PHISHING_CLASS, LEGITIMATE_CLASS],
        target_names=[CLASS_NAMES[PHISHING_CLASS], CLASS_NAMES[LEGITIMATE_CLASS]],
        output_dict=True,
        zero_division=0,
    )
    false_positive_rate, true_positive_rate, _ = roc_curve(
        y_true == PHISHING_CLASS,
        phishing_scores,
        pos_label=True,
    )

    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true == PHISHING_CLASS, phishing_scores)),
        "confusion_matrix": confusion_matrix(
            y_true,
            y_pred,
            labels=[PHISHING_CLASS, LEGITIMATE_CLASS],
        ).tolist(),
        "classification_report": [
            {
                "class_name": display_name,
                "precision": float(report[name]["precision"]),
                "recall": float(report[name]["recall"]),
                "f1_score": float(report[name]["f1-score"]),
                "support": int(report[name]["support"]),
            }
            for name, display_name in [
                (CLASS_NAMES[PHISHING_CLASS], CLASS_NAMES[PHISHING_CLASS]),
                (CLASS_NAMES[LEGITIMATE_CLASS], CLASS_NAMES[LEGITIMATE_CLASS]),
                ("macro avg", "Macro average"),
                ("weighted avg", "Weighted average"),
            ]
        ],
        "roc_curve": {
            "false_positive_rate": false_positive_rate.tolist(),
            "true_positive_rate": true_positive_rate.tolist(),
        },
        "test_records": int(len(test_df)),
        "test_source": test_path.relative_to(base_dir).as_posix(),
    }
