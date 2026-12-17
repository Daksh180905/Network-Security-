
import sys
import os
from pathlib import Path
from uuid import UUID, uuid4

import certifi
import pymongo
import pandas as pd
from pymongo.errors import PyMongoError

from dotenv import load_dotenv

from fastapi import (
    FastAPI,
    File,
    UploadFile,
    Request,
    HTTPException
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from fastapi.responses import Response, FileResponse
from uvicorn import run as app_run

from networksecurity.exception.exception import NetworkSecurityException
from networksecurity.logging.logger import logging
from networksecurity.pipeline.training_pipeline import TrainingPipeline

from networksecurity.utils.main_utils.utils import load_object
from networksecurity.utils.ml_utils.model.estimator import NetworkModel
from networksecurity.utils.analytics import (
    CLASS_NAMES,
    EvaluationDataError,
    LEGITIMATE_CLASS,
    PHISHING_CLASS,
    evaluate_saved_model,
    get_prediction_dashboard,
    store_prediction_summary,
)

from networksecurity.constant.training_pipeline import (
    DATA_INGESTION_COLLECTION_NAME,
    DATA_INGESTION_DATABASE_NAME,
    TARGET_COLUMN,
)


# --------------------------------------------------
# BASE DIRECTORY
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent


# --------------------------------------------------
# ENVIRONMENT VARIABLES
# --------------------------------------------------

load_dotenv(BASE_DIR / ".env")

mongo_db_url = os.getenv("MONGO_DB_URL")

if not mongo_db_url:
    raise ValueError("MONGO_DB_URL is missing from the .env file")


# --------------------------------------------------
# MONGODB CONNECTION
# --------------------------------------------------

ca = certifi.where()

client = pymongo.MongoClient(
    mongo_db_url,
    tlsCAFile=ca,
    serverSelectionTimeoutMS=5000
)

database = client[DATA_INGESTION_DATABASE_NAME]

collection = database[DATA_INGESTION_COLLECTION_NAME]
prediction_history = database["PredictionHistory"]


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="NetworkSecurity",
    description="Phishing Website Detection System",
    version="1.0.0"
)


# --------------------------------------------------
# STATIC FILES
# --------------------------------------------------

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)


# --------------------------------------------------
# CORS
# --------------------------------------------------

origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# JINJA2 TEMPLATES
# --------------------------------------------------

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.get("/", tags=["authentication"])
async def index(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={}
    )


@app.get("/dashboard")
def dashboard(request: Request):
    try:
        analytics = get_prediction_dashboard(prediction_history)
    except PyMongoError as error:
        logging.exception("Could not load prediction analytics")
        raise HTTPException(
            status_code=503,
            detail="Prediction analytics are temporarily unavailable.",
        ) from error

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"analytics": analytics},
    )


@app.get("/evaluation")
def evaluation(request: Request):
    preprocessor_path = BASE_DIR / "final_model" / "preprocessing.pkl"
    model_path = BASE_DIR / "final_model" / "model.pkl"
    try:
        if not preprocessor_path.is_file() or not model_path.is_file():
            raise EvaluationDataError(
                "The saved model and preprocessing artifacts are required before evaluation."
            )
        preprocessor = load_object(str(preprocessor_path))
        model = load_object(str(model_path))
        metrics = evaluate_saved_model(
            BASE_DIR,
            preprocessor,
            model,
            model_path,
        )
    except EvaluationDataError as error:
        logging.warning("Model evaluation unavailable: %s", error)
        return templates.TemplateResponse(
            request=request,
            name="evaluation.html",
            context={"evaluation": None, "evaluation_error": str(error)},
            status_code=503,
        )
    except Exception as error:
        logging.exception("Model evaluation failed")
        raise HTTPException(
            status_code=500,
            detail="Model evaluation failed. Check the application logs.",
        ) from error

    return templates.TemplateResponse(
        request=request,
        name="evaluation.html",
        context={"evaluation": metrics, "evaluation_error": None},
    )


# --------------------------------------------------
# TRAINING ROUTE
# --------------------------------------------------

@app.get("/train")
def train_route():
    preprocessor_path = BASE_DIR / "final_model" / "preprocessing.pkl"
    model_path = BASE_DIR / "final_model" / "model.pkl"
    if preprocessor_path.is_file() and model_path.is_file():
        return Response("Model is already trained")

    try:
        train_pipeline = TrainingPipeline()
        train_pipeline.run_pipeline()
        if not preprocessor_path.is_file() or not model_path.is_file():
            raise RuntimeError("Training finished without creating both model artifacts")
        return Response("Training is successful")
    except Exception as e:
        logging.exception("Training pipeline failed")
        raise NetworkSecurityException(e, sys)


# --------------------------------------------------
# TEST DATASET DOWNLOAD
# --------------------------------------------------

@app.get("/test-dataset")
async def test_dataset():

    sample_path = BASE_DIR / "valid_data" / "test.csv"

    if not sample_path.is_file():

        raise HTTPException(
            status_code=404,
            detail="Test dataset not found"
        )

    return FileResponse(
        path=str(sample_path),
        media_type="text/csv",
        filename="phishing-test.csv"
    )


# --------------------------------------------------
# FAVICON
# --------------------------------------------------

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():

    return Response(status_code=204)


# --------------------------------------------------
# PREDICTION ROUTE
# --------------------------------------------------

@app.post("/predict")
async def predict_route(
    request: Request,
    file: UploadFile = File(...)
):

    try:

        print("\nSTEP 1: Prediction started")

        # Check uploaded file

        if not file.filename.lower().endswith(".csv"):

            raise HTTPException(
                status_code=400,
                detail="Please upload a CSV file"
            )

        # Model paths

        preprocessor_path = (
            BASE_DIR / "final_model" / "preprocessing.pkl"
        )

        model_path = (
            BASE_DIR / "final_model" / "model.pkl"
        )

        print(
            "Preprocessor exists:",
            preprocessor_path.is_file()
        )

        print(
            "Model exists:",
            model_path.is_file()
        )

        # Check model artifacts

        if not preprocessor_path.is_file() or not model_path.is_file():

            raise HTTPException(
                status_code=503,
                detail="Model artifacts are not ready. Run /train first."
            )

        print("STEP 2: Loading CSV")

        df = pd.read_csv(file.file)
        if df.empty:
            raise HTTPException(
                status_code=400,
                detail="The uploaded CSV contains no records.",
            )
        if "predicted_column" in df.columns:
            raise HTTPException(
                status_code=400,
                detail="The CSV already contains a predicted_column.",
            )

        print("CSV shape:", df.shape)

        # Load preprocessing object

        print("STEP 3: Loading preprocessor")

        preprocessor = load_object(
            str(preprocessor_path)
        )

        # Load trained model

        print("STEP 4: Loading model")

        final_model = load_object(
            str(model_path)
        )

        # Create network model

        feature_df = df.drop(columns=[TARGET_COLUMN]) if TARGET_COLUMN in df.columns else df
        network_model = NetworkModel(
            preprocessor=preprocessor,
            model=final_model
        )

        # Prediction

        print("STEP 5: Making predictions")

        y_pred = network_model.predict(feature_df)

        print("Predictions:", y_pred)

        prediction_values = [int(value) for value in y_pred]
        if not set(prediction_values).issubset({0, 1}):
            raise HTTPException(
                status_code=500,
                detail="The model returned labels outside the expected binary classes.",
            )
        phishing_count = prediction_values.count(PHISHING_CLASS)
        legitimate_count = prediction_values.count(LEGITIMATE_CLASS)
        df["predicted_column"] = [
            CLASS_NAMES[value]
            for value in prediction_values
        ]

        # Save prediction output

        output_dir = BASE_DIR / "prediction_output"

        output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        report_id = str(uuid4())
        report_path = output_dir / f"{report_id}.csv"
        try:
            df.to_csv(report_path, index=False)
            df.to_csv(output_dir / "output.csv", index=False)
        except OSError as error:
            logging.exception("Could not save prediction report")
            raise HTTPException(
                status_code=500,
                detail="Could not save the prediction report.",
            ) from error

        try:
            store_prediction_summary(
                prediction_history,
                total=len(df),
                phishing=phishing_count,
                legitimate=legitimate_count,
            )
        except PyMongoError as error:
            report_path.unlink(missing_ok=True)
            logging.exception("Could not save prediction history")
            raise HTTPException(
                status_code=503,
                detail="Prediction completed, but analytics storage is unavailable. Please retry.",
            ) from error

        print("STEP 6: Prediction completed")

        # Convert dataframe to HTML

        table_html = df.to_html(
            classes="table table-striped",
            index=False
        )

        # Render result page

        return templates.TemplateResponse(
            request=request,
            name="table.html",
            context={
                "table": table_html,
                "report_id": report_id,
                "total_records": len(df),
                "phishing_count": phishing_count,
                "legitimate_count": legitimate_count,
                "phishing_percentage": phishing_count / len(df) * 100,
            }
        )

    except HTTPException:

        raise

    except Exception as e:

        print("PREDICTION ERROR:", repr(e))

        logging.exception("Prediction failed")

        raise NetworkSecurityException(e, sys)


@app.get("/download-report")
async def download_report(report_id: str):
    try:
        normalized_id = str(UUID(report_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Prediction report not found.") from error

    report_path = BASE_DIR / "prediction_output" / f"{normalized_id}.csv"
    if not report_path.is_file():
        raise HTTPException(status_code=404, detail="Prediction report not found.")

    return FileResponse(
        path=str(report_path),
        media_type="text/csv",
        filename=f"networksecurity-report-{normalized_id}.csv",
    )


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":

    app_run(
        app,
        host="localhost",
        port=8000
    )

