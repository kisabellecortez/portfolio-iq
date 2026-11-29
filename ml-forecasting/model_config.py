HORIZONS = {
    "1m": 21,
    "6m": 126,
    "1y": 252
}

RANDOM_FOREST_CONFIG = {
    "n_estimators": 30,
    "max_depth": 5,
    "min_samples_split": 10,
    "min_samples_leaf": 5,
    "max_features": 0.7,
    "bootstrap_sample_size": None,
    "random_state": 42
}

TEST_SIZE = 0.20

FEATURE_COLUMNS = [
    "return_1d",
    "return_5d",
    "return_21d",
    "return_63d",
    "return_126d",
    "return_252d",
    "volatility_21d",
    "volatility_63d",
    "volatility_252d",
    "sharpe_21d",
    "sharpe_63d",
    "price_to_sma_20",
    "price_to_sma_50",
    "price_to_sma_200",
    "rsi_14",
    "macd",
    "macd_signal",
    "bollinger_band_width",
    "volume_ratio_20",
    "daily_range"
]

SAVED_MODELS_DIR = "ml-forecasting/saved_models"