import os
import pandas as pd

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

load_dotenv()

_engine = None

def get_engine() -> Engine:
    global _engine

    if _engine is None:
        database_url = os.getenv("DATABASE_URL")

        if not database_url:
            raise ValueError("DATABASE_URL is not configured.")

        _engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10
        )

    return _engine


def get_portfolio_historical_prices(
    portfolio_id: int,
    start_date: str = None,
    end_date: str = None
) -> pd.DataFrame:
    query = """
        SELECT
            p.portfolio_id,
            p.portfolio_name,
            ph.holding_id,
            ph.quantity,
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
        FROM portfoli_holdings ph
        JOIN portfolios p
            ON ph.portfolio_id = p.portfolio_id
        JOIN securities s
            ON ph.security_id = s.security_id
        JOIN historical_prices ph
            ON s.security_id = hp.security_id
        WHERE p.portfolio_id = :portfolio_id
    """

    params = {
        "portfolio_id": portfolio_id
    }

    if start_date:
        query += "AND hp.price_date >= :start_date"
        params["start_date"] = start_date

    if end_date:
        query += "AND hp.price_date <= :end_date"
        params["end_date"] = end_date

    query += "ORDER BY s.ticker, hp.price_date"

    with get_engine().connect() as connection:
        df = pd.read_sql_query(
            text(query),
            connection,
            params=params
        )

    if df.empty:
        return df

    df["price_date"] = pd.to_datetime(df["price_date"])

    numeric_columns = [
        "quantity",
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