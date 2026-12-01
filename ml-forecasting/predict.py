import os
import joblib
import numpy as np
import pandas as pd

from train import engineer_features
from database import get_portfolio_historical_prices, get_portfolio_ids, insert_stock_forecasts
from model_config import (
    HORIZONS,
    FEATURE_COLUMNS,
    SAVED_MODELS_DIR
)

def load_model(horizon_name):
    filepath = os.path.join(
        SAVED_MODELS_DIR,
        f"random_forest_{horizon_name}.joblib"
    )

    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Trained model not found: {filepath}. Run train.py first.")

    artifact = joblib.load(filepath)

    return artifact


def get_portfolio_data(portfolio_id):
    df = get_portfolio_historical_prices(portfolio_id)

    if df.empty:
        raise ValueError(f"No historical price data fround for portfolio {portfolio_id}.")

    required_columns = [
        "ticker",
        "price_date",
        "open",
        "high",
        "low",
        "close",
        "adjusted_close",
        "volume"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in required_columns
    ]

    if missing_columns:
        raise ValueError(f"Missing required columns: {missing_columns}")

    df["price_date"] = pd.to_datetime(df["price_date"])

    numeric_columns = [
        "open",
        "high",
        "low",
        "close",
        "adjusted_close",
        "volume"
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    df = df.dropna(subset=required_columns)

    df = df[
        (df["adjusted_close"] > 0)
        & (df["close"] > 0)
    ]

    return df.sort_values(
        ["ticker", "price_date"]
    ).reset_index(drop=True)


def prepare_prediction_data(df):
    featured_df = engineer_features(df)

    latest_features = (
        featured_df
        .sort_values(["ticker", "price_date"])
        .groupby("ticker", as_index=False)
        .tail(1)
    )

    latest_features = latest_features.replace(
        [np.inf, -np.inf],
        np.nan
    )

    if latest_features.empty:
        raise ValueError("Unable to generate prediction features. Check whether securities have enough historical data.")

    return latest_features.reset_index(drop=True)


def predict_portfolio(portfolio_id):
    print(f"\nGenerating forecasts for portfolio {portfolio_id}...")

    df = get_portfolio_data(portfolio_id)

    print(
        f"Retrieved {len(df):,} historical price records "
        f"for {df['ticker'].nunique()} securities"
    )

    latest_features = prepare_prediction_data(df)

    print(f"Generated features for {len(latest_features)} securities.")

    all_forecasts = []

    for horizon_name, horizon_days in HORIZONS.items():
        print(f"\nGenerating {horizon_name} forecasts...")

        artifact = load_model(horizon_name)

        model = artifact["model"]
        model_features = artifact["features"]

        if model_features != FEATURE_COLUMNS:
            raise ValueError(
                f"Feature mismatch for {horizon_name} model. "
                "Check model_config.py and training artifacts."
            )

        prediction_data = latest_features.dropna(
            subset=model_features
        ).copy()

        if prediction_data.empty:
            raise ValueError(
                f"No valid prediction data available for {horizon_name}."
            )

        x = prediction_data[model_features].to_numpy(dtype=float)

        predicted_log_returns = np.asarray(
            model.predict(x)
        ).reshape(-1)

        forecasts = prediction_data[
            ["ticker", "price_date", "adjusted_close"]
        ].copy()

        forecasts["horizon"] = horizon_name
        forecasts["horizon_days"] = horizon_days

        forecasts["predicted_log_return"] = predicted_log_returns

        forecasts["predicted_return_pct"] = (
            np.exp(predicted_log_returns) - 1
        ) * 100

        forecasts["forecasted_adjusted_price"] = (
            forecasts["adjusted_close"]
            * np.exp(predicted_log_returns)
        )

        all_forecasts.append(forecasts)

    result = pd.concat(all_forecasts, ignore_index=True)

    print("\nForecasts generated successfully!")

    return result


if __name__ == "__main__":
    portfolio_ids = get_portfolio_ids()

    for id in portfolio_ids:
        print(f"Processing portfolio {id}...")

        forecasts = predict_portfolio(id)

        insert_stock_forecasts(forecasts)

    print(f"Finished forecasting stock prices.")