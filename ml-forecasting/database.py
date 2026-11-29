import os
import pandas as pd
import os

from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL
from datetime import date

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

_engine = None

def get_engine() -> Engine:
    global _engine

    if _engine is None:
        required_vars = [
            "PGHOST",
            "PGPORT",
            "PGDATABASE",
            "PGUSER",
            "PGPASSWORD"   
        ]

        missing_vars = [
            var
            for var in required_vars
            if not os.getenv(var)
        ]

        if missing_vars:
            raise ValueError(f"Missing database environment variables: {missing_vars}")

        database_url = URL.create(
            drivername="postgresql+psycopg2",
            username=os.getenv("PGUSER"),
            password=os.getenv("PGPASSWORD"),
            host=os.getenv("PGHOST"),
            port=int(os.getenv("PGPORT")),
            database=os.getenv("PGDATABASE")
        )

        _engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10
        )

    return _engine


def get_portfolio_ids():
    query = """
        SELECT portfolio_id FROM portfolios ORDER BY portfolio_id;
    """

    with get_engine().connect() as connection:
        df = pd.read_sql(query, connection)

    return df["portfolio_id"].tolist()


def get_all_historical_prices() -> pd.DataFrame:
    query = """
        SELECT
            s.security_id,
            s.ticker,
            s.security_type,
            s.company_name,
            s.exchange,
            s.currency,
            s.sector,
            hp.price_date,
            hp.open,
            hp.high,
            hp.low,
            hp.close,
            hp.adjusted_close,
            hp.volume
        FROM securities s
        JOIN historical_prices hp
            ON s.security_id = hp.security_id
        ORDER BY s.ticker, hp.price_date;
    """
    with get_engine().connect() as connection:
        df = pd.read_sql_query(
            text(query),
            connection
        )

    if df.empty:
        return df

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

    return df


def get_portfolio_historical_prices(portfolio_id: int) -> pd.DataFrame:
    query = """
        SELECT
            s.security_id,
            s.ticker,
            hp.price_date,
            hp.open,
            hp.high,
            hp.low,
            hp.close,
            hp.adjusted_close,
            hp.volume
        FROM portfolio_holdings h
        JOIN securities s
            ON h.security_id = s.security_id
        JOIN historical_prices hp
            ON s.security_id = hp.security_id
        WHERE h.portfolio_id = :portfolio_id
        ORDER BY s.ticker, hp.price_date;
    """

    with get_engine().connect() as connection:
        df = pd.read_sql_query(
            text(query),
            connection,
            params={"portfolio_id": portfolio_id}
        )

    if df.empty:
        return df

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

    return df


def insert_stock_forecasts(forecasts):
    if forecasts.empty:
        print("No forecasts to insert.")
        return

    security_query = """
        SELECT 
            security_id,
            ticker
        FROM securities;
    """

    with get_engine().connect() as connection:
        securities = pd.read_sql_query(
            text(security_query),
            connection
        )

    forecasts = forecasts.merge(
        securities,
        on="ticker",
        how="left"
    )

    if forecasts["security_id"].isna().any():
        missing_tickers = forecasts.loc[
            forecasts["security_id"].isna(),
            "ticker"
        ].unique().tolist()

        raise ValueError(f"Could not find security IDs for tickers: {missing_tickers}")

    forecast_date = date.today()

    insert_df = pd.DataFrame({
        "security_id": forecasts["security_id"].astype(int),
        "forecast_date": forecast_date,
        "horizon": forecasts["horizon"],
        "horizon_days": forecasts["horizon_days"],
        "current_adjusted_close": forecasts["adjusted_close"],
        "predicted_log_return": forecasts["predicted_log_return"],
        "predicted_return_pct": forecasts["predicted_return_pct"],
        "forecast_adjusted_price": forecasts["forecasted_adjusted_price"]
    })

    records = insert_df.astype(object).where(
        pd.notna(insert_df),
        None
    ).to_dict(orient="records")

    insert_query = text("""
        INSERT INTO stock_forecasts (
            security_id,
            forecast_date,
            horizon,
            horizon_days,
            current_adjusted_close,
            predicted_log_return,
            predicted_return_pct,
            forecast_adjusted_price
        )
        VALUES (
            :security_id,
            :forecast_date,
            :horizon,
            :horizon_days,
            :current_adjusted_close,
            :predicted_log_return,
            :predicted_return_pct,
            :forecast_adjusted_price
        )
        ON CONFLICT (
            security_id,
            forecast_date,
            horizon
        )
        DO UPDATE SET
            horizon_days = EXCLUDED.horizon_days,
            current_adjusted_close = EXCLUDED.current_adjusted_close,
            predicted_log_return = EXCLUDED.predicted_log_return,
            predicted_return_pct = EXCLUDED.predicted_return_pct,
            forecast_adjusted_price = EXCLUDED.forecast_adjusted_price,
            generated_at = CURRENT_TIMESTAMP;
    """)

    with get_engine().begin() as connection:
        connection.execute(insert_query, records)

    print(f"Successfully inserted/updated {len(records)} stock forecasts.")