SELECT
  s.ticker,
  sf.forecast_date,
  sf.horizon,
  sf.current_adjusted_close,
  sf.predicted_return_pct,
  sf.forecast_adjusted_price
FROM stock_forecasts sf
JOIN securities s
  ON sf.security_id = s.security_id
WHERE s.ticker = $1
AND sf.horizon = $2
ORDER BY sf.generated_at DESC 
LIMIT 1;
