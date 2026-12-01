SELECT DISTINCT ON (sf.security_id)
    s.security_id,
    s.ticker,
    h.quantity,
    sf.forecast_date,
    sf.horizon,
    sf.horizon_days,
    sf.current_adjusted_close,
    sf.predicted_return_pct,
    sf.forecast_adjusted_price,
    sf.generated_at
FROM stock_forecasts sf
JOIN securities s
    ON sf.security_id = s.security_id
JOIN portfolio_holdings h
    ON h.security_id = sf.security_id
WHERE h.portfolio_id = $1
AND sf.horizon = $2
ORDER BY
    sf.security_id,
    sf.generated_at DESC;
    