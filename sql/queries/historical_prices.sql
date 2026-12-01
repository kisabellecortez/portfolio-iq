SELECT
  p.price_date,
  p.adjusted_close
FROM historical_prices p
JOIN securities s
  ON p.security_id = s.security_id
WHERE s.ticker = $1
ORDER BY p.price_date ASC;
