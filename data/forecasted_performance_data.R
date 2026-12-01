get_forecasts <- function(portfolio_id, horizon) {
  con <- connect_db()
  
  query <- readLines(
    "sql/queries/forecasts.sql",
    warn = FALSE
  )
  
  forecasts <- dbGetQuery(
    con,
    paste(query, collapse = "\n"),
    params = list(portfolio_id, horizon)
  )
  
  dbDisconnect(con)
  
  return(forecasts)
}

get_historical_prices <- function(ticker) {
  con <- connect_db()
  
  query <- readLines(
    "sql/queries/historical_prices.sql",
    warn = FALSE
  )
  
  historical_prices <- dbGetQuery(
    con,
    paste(query, collapse = "\n"),
    params = list(ticker)
  )
}

calculate_portfolio_forecast <- function(forecasts) {
  
  if (nrow(forecasts) == 0) {
    return(NULL)
  }
  
  forecasts <- forecasts %>%
    mutate(
      current_value = quantity * current_adjusted_close,
      
      forecasted_value = quantity * forecast_adjusted_price,
      
      gain_loss = forecasted_value - current_value
    )
  
  data <- list(
    portfolio_value = sum(forecasts$current_value, na.rm = TRUE),
    
    forecasted_value = sum(forecasts$forecasted_value, na.rm = TRUE),
    
    gain_loss = sum(forecasts$gain_loss, na.rm = TRUE),
    
    predicted_return_pct = (
      sum(forecasts$gain_loss, na.rm = TRUE) /
        sum(forecasts$current_value, na.rm = TRUE)
    ) * 100,
    
    total_holdings = nrow(forecasts)
  )
  
  return(list(
    summary = data,
    forecasts = forecasts
  ))
}