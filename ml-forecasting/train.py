import os
import joblib
import numpy as np
import pandas as pd

from datetime import datetime, timezone
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)

from database import get_all_historical_prices
from models.random_forest_regressor import RandomForestRegressor
from model_config import HORIZONS, RANDOM_FOREST_CONFIG, TEST_SIZE, FEATURE_COLUMNS, SAVED_MODELS_DIR

TRADING_DAYS_PER_YEAR = 252
RISK_FREE_RATE = 0.0

def calculate_features(stock_df):
    df = stock_df.copy()

    df = df.sort_values("price_date").reset_index(drop=True)

    price = df["adjusted_close"]
    close = df["close"]

    daily_returns = price.pct_change(fill_method=None)

    df["return_1d"] = daily_returns

    df["return_5d"] = price.pct_change(5, fill_method=None)
    df["return_21d"] = price.pct_change(21, fill_method=None)
    df["return_63d"] = price.pct_change(63, fill_method=None)
    df["return_126d"] = price.pct_change(126, fill_method=None)
    df["return_252d"] = price.pct_change(252, fill_method=None)

    df["volatility_21d"] = (daily_returns.rolling(21).std() * np.sqrt(TRADING_DAYS_PER_YEAR))
    df["volatility_63d"] = (daily_returns.rolling(63).std() * np.sqrt(TRADING_DAYS_PER_YEAR))
    df["volatility_252d"] = (daily_returns.rolling(252).std() * np.sqrt(TRADING_DAYS_PER_YEAR))

    daily_risk_free_rate = ((1 + RISK_FREE_RATE) ** (1 / TRADING_DAYS_PER_YEAR) - 1)

    excess_returns = daily_returns - daily_risk_free_rate

    rolling_mean_21 = excess_returns.rolling(21).mean()
    rolling_std_21 = daily_returns.rolling(21).std()

    rolling_mean_63 = excess_returns.rolling(63).mean()
    rolling_std_63 = daily_returns.rolling(63).std()

    df["sharpe_21d"] = (rolling_mean_21 / rolling_std_21) * np.sqrt(TRADING_DAYS_PER_YEAR)
    df["sharpe_63d"] = (rolling_mean_63 / rolling_std_63) * np.sqrt(TRADING_DAYS_PER_YEAR)

    sma_20 = price.rolling(20).mean()
    sma_50 = price.rolling(50).mean()
    sma_200 = price.rolling(200).mean()

    df["price_to_sma_20"] = price / sma_20
    df["price_to_sma_50"] = price / sma_50
    df["price_to_sma_200"] = price / sma_200

    price_change = price.diff()

    gains = price_change.clip(lower=0)
    losses = -price_change.clip(upper=0)

    average_gain = gains.ewm(
        alpha=1/14,
        min_periods=14,
        adjust=False
    ).mean()

    average_loss = losses.ewm(
        alpha=1/14,
        min_periods=14,
        adjust=False
    ).mean()

    relative_strength = average_gain / average_loss.replace(0, np.nan)

    rsi = 100 - (100 / (1 + relative_strength))

    rsi = rsi.mask(
        (average_loss == 0) & (average_gain > 0),
        100
    )
    rsi = rsi.mask(
        (average_loss == 0) & (average_gain == 0),
        50
    )

    df["rsi_14"] = rsi

    ema_12 = price.ewm(span=12, adjust=False).mean()
    ema_26 = price.ewm(span=26, adjust=False).mean()

    macd = ema_12 - ema_26

    macd_signal = macd.ewm(
        span=9,
        adjust=False
    ).mean()

    df["macd"] = macd / price
    df["macd_signal"] = macd_signal / price

    rolling_std_20 = price.rolling(20).std()

    upper_band = sma_20 + (2 * rolling_std_20)
    lower_band = sma_20 - (2 * rolling_std_20)

    df["bollinger_band_width"] = ((upper_band - lower_band) / sma_20)

    volume_sma_20 = df["volume"].rolling(20).mean()

    df["volume_ratio_20"] = (df["volume"] / volume_sma_20)

    df["daily_range"] = ((df["high"] - df["low"]) / close)

    return df


def engineer_features(df):
    df = df.copy()

    df["price_date"] = pd.to_datetime(df["price_date"])

    df = df.sort_values(
        ["ticker", "price_date"]
    ).reset_index(drop=True)

    processed_stocks = []

    for ticker, stock_df in df.groupby("ticker", sort=False):
        stock_features = calculate_features(stock_df)

        processed_stocks.append(stock_features)

    result = pd.concat(
        processed_stocks,
        ignore_index=True
    )

    return result.sort_values(
        ["ticker", "price_date"]
    ).reset_index(drop=True)


def generate_targets(df, horizon):
    df = df.copy()

    grouped_prices = df.groupby("ticker")["adjusted_close"]
    grouped_dates = df.groupby("ticker")["price_date"]

    df["future_adjusted_close"] = grouped_prices.shift(-horizon)
    df["target_date"] = grouped_dates.shift(-horizon)

    df["target"] = np.log(
        df["future_adjusted_close"] / df["adjusted_close"]
    )

    return df


def prepare_dataset(df, horizon):
    dataset = generate_targets(df, horizon)

    required_columns = [
        "ticker",
        "price_date",
        "target_date",
        "adjusted_close",
        "future_adjusted_close",
        "target"
    ] + FEATURE_COLUMNS

    dataset = dataset[required_columns].copy()

    dataset = dataset.replace(
        [np.inf, -np.inf],
        np.nan
    )

    dataset = dataset.dropna(subset=required_columns)

    return dataset.reset_index(drop=True)


def chronological_split(dataset):
    unique_dates = np.sort(
        dataset["price_date"].unique()
    )

    if len(unique_dates) < 2:
        raise ValueError("Not enough unique dates to perform a train/test split.")

    split_index = int(len(unique_dates) * (1 - TEST_SIZE))

    split_index = max(1, split_index)

    if split_index >= len(unique_dates):
        raise ValueError("Not enough dates remaining for the test dataset.")

    test_start_date = unique_dates[split_index]

    train_df = dataset[
        (dataset["price_date"] < test_start_date) & (dataset["target_date"] < test_start_date)
    ].copy()

    test_df = dataset[
        dataset["price_date"] >= test_start_date
    ].copy()

    if train_df.empty or test_df.empty:
        raise ValueError("Training or testing dataset is empty. Check your historical data and forecast horizon.")

    return train_df, test_df, test_start_date


def train_model(x_train, y_train):
    model = RandomForestRegressor(**RANDOM_FOREST_CONFIG)

    model.fit(x_train, y_train)

    return model


def evaluate_model(model, x_test, y_test, test_df):
    predictions = np.asarray(
        model.predict(x_test)
    ).reshape(-1)

    actual_returns = np.asarray(y_test).reshape(-1)

    mae = mean_absolute_error(actual_returns, predictions)

    rmse = np.sqrt(mean_squared_error(actual_returns, predictions))

    r2 = r2_score(actual_returns, predictions)

    directional_accuracy = np.mean(np.sign(predictions) == np.sign(actual_returns))

    positive_pct = np.mean(actual_returns > 0) * 100
    negative_pct = np.mean(actual_returns < 0) * 100

    majority_direction_accuracy = max(
        positive_pct,
        negative_pct
    )

    print(f"Positive actual returns: {positive_pct:.2f}%")
    print(f"Negative actual returns: {negative_pct:.2f}%")
    print(
        f"Majority-direction baseline: "
        f"{majority_direction_accuracy:.2f}%"
    )

    baseline_predictions = np.zeros_like(actual_returns)

    baseline_mae = mean_absolute_error(actual_returns, baseline_predictions)

    baseline_rmse = np.sqrt(mean_squared_error(actual_returns, baseline_predictions))

    current_prices = test_df["adjusted_close"].to_numpy()

    actual_future_prices = test_df["future_adjusted_close"].to_numpy()

    predicted_future_prices = (current_prices * np.exp(predictions))

    price_mae = mean_absolute_error(actual_future_prices, predicted_future_prices)

    price_rmse = np.sqrt(mean_squared_error(actual_future_prices, predicted_future_prices))

    metrics = {
        "mae": float(mae),
        "rmse": float(rmse),
        "r2": float(r2),
        "directional_accuracy": float(directional_accuracy),
        "baseline_mae": float(baseline_mae),
        "baseline_rmse": float(baseline_rmse),
        "adjusted_price_mae": float(price_mae),
        "adjusted_price_rmse": float(price_rmse)
    }

    return metrics


def save_model(model, horizon_name, metrics, test_start_date):
    os.makedirs(
        SAVED_MODELS_DIR,
        exist_ok=True
    )

    model = {
        "model": model,
        "features": FEATURE_COLUMNS,
        "horizon": HORIZONS[horizon_name],
        "horizon_name": horizon_name,
        "metrics": metrics,
        "test_start_date": str(test_start_date),
        "trained_at": datetime.now(timezone.utc).isoformat()
    }

    filepath = os.path.join(
        SAVED_MODELS_DIR,
        f"random_forest_{horizon_name}.joblib"
    )

    joblib.dump(model, filepath)

    print(f"Saved model: {filepath}")


def main():
    print("\nLoading historical stock prices...")

    df = get_all_historical_prices()

    if df.empty:
        raise ValueError("No historical price data was returned from the database.")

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
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(f"Missing required database columns: {missing_columns}")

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

    df = df.sort_values(
        ["ticker", "price_date"]
    ).reset_index(drop=True)

    print(f"Loaded {len(df):,} historical price records.")
    print(f"Found {df['ticker'].nunique()} securities.")

    print("\nCalculating features...")

    featured_df = engineer_features(df)

    print(f"Generated features for {len(featured_df):,} records.")

    for horizon_name, horizon in HORIZONS.items():
        print("\n" + "=" * 60)
        print(f"Training {horizon_name} Random Forest model")
        print("=" * 60)

        dataset = prepare_dataset(featured_df, horizon)

        print(
            f"Dataset contains {len(dataset):,} observations."
        )

        train_df, test_df, test_start_date = chronological_split(dataset)

        print(f"Training observations: {len(train_df):,}")
        print(f"Testing observations: {len(test_df):,}")
        print(f"Test period begins: {test_start_date}")

        x_train = train_df[FEATURE_COLUMNS].to_numpy(dtype=float)
        y_train = train_df["target"].to_numpy(dtype=float)

        x_test = test_df[FEATURE_COLUMNS].to_numpy(dtype=float)
        y_test = test_df["target"].to_numpy(dtype=float)

        print("\nFitting Rnadom Forest...")

        model = train_model(x_train, y_train)

        print("\nEvaluating model...")

        metrics = evaluate_model(model, x_test, y_test, test_df)

        print("\nModel Performance")
        print("-" * 40)

        print(f"MAE:                  {metrics['mae']:.6f}")
        print(f"RMSE:                 {metrics['rmse']:.6f}")
        print(f"R²:                   {metrics['r2']:.6f}")

        print(
            f"Directional Accuracy: "
            f"{metrics['directional_accuracy']:.2%}"
        )

        print("\nZero-Return Baseline")
        print("-" * 40)

        print(
            f"Baseline MAE:         {metrics['baseline_mae']:.6f}"
        )

        print(
            f"Baseline RMSE:        {metrics['baseline_rmse']:.6f}"
        )

        print("\nAdjusted Price Forecast Errors")
        print("-" * 40)

        print(
            f"Price MAE:            ${metrics['adjusted_price_mae']:.4f}"
        )

        print(
            f"Price RMSE:           ${metrics['adjusted_price_rmse']:.4f}"
        )

        save_model(
            model, 
            horizon_name,
            metrics,
            test_start_date
        )

    print("\nAll models trained successfully.")


if __name__ == "__main__":
    main()