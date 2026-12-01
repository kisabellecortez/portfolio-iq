library(shiny)
library(ggplot2)
library(dplyr)
library(DT)
library(lubridate)

portfolio_forecasted_performance_page_ui <- function() {
  tagList(
    
    h2("Forecasted Performance"),
    
    radioButtons(
      "forecasted_performance_period",
      NULL,
      choices = c(
        "1M" = "1m",
        "6M" = "6m",
        "1Y" = "1y"
      ),
      selected = "1m",
      inline = TRUE
    ),
    
    layout_columns(
      
      value_box(
        title = "Current Portfolio Value",
        value = textOutput("forecast_current_value"),
        primary = "primary"
      ),
      
      value_box(
        title = "Forecasted Portfolio Value",
        value = textOutput("forecast_portfolio_value"),
        primary = "secondary"
      ),
      
      value_box(
        title = "Forecasted Return",
        value = uiOutput("forecast_gain_loss"),
        primary = "secondary"
      ),
      
      value_box(
        title = "Forecast Horizon",
        value = textOutput("forecast_horizon"),
        primary = "secondary"
      ),
      
      col_widths = c(3, 3, 3, 3)
    ),
    
    hr(),
    
    h3("Stock Price Forecast"),
    
    selectInput(
      "forecasted_performance_ticker",
      "Select Security",
      choices = NULL
    ),
    
    plotOutput(
      outputId = "forecasted_performance_plot",
      width = "100%",
      height = "400px"
    ),
    
    hr(),
    
    h3("Holdings Forecast"),
    
    DTOutput("forecasted_performance_table")
    
  )
}

portfolio_forecasted_performance_server <- function(input, output, session, portfolio_id) {
  forecast_data <- reactive({
    
    req(portfolio_id())
    req(input$forecasted_performance_period)
    
    forecasts <- get_forecasts(
      portfolio_id(),
      input$forecasted_performance_period
    )
    
    calculate_portfolio_forecast(forecasts)
    
  })
  
  observeEvent(forecast_data(), {
    data <- forecast_data()
    
    req(!is.null(data))
    req(nrow(data$forecasts) > 0)
    
    tickers <- unique(data$forecasts$ticker)
    
    current_ticker <- isolate(
      input$forecasted_performance_ticker
    )
    
    selected_ticker <- if (
      !is.null(current_ticker) &&
      current_ticker %in% tickers
    ) {
      current_ticker
    } else {
      tickers[1]
    }
    
    updateSelectInput(
      session,
      "forecasted_performance_ticker",
      choices = tickers,
      selected = selected_ticker
    )
    
  })
  
  output$forecast_current_value <- renderText({
    data <- forecast_data()
    
    validate(
      need(!is.null(data), "No forecast data available")
    )
    
    scales::dollar(
      data$summary$portfolio_value,
      accuracy = 0.01
    )
    
  })
  
  output$forecast_portfolio_value <- renderText({
    data <- forecast_data()
    
    validate(
      need(!is.null(data), "No forecast data available")
    )
    
    scales::dollar(
      data$summary$forecasted_value,
      accuracy = 0.01
    )
    
  })
  
  output$forecast_gain_loss <- renderUI({
    
    data <- forecast_data()
    
    validate(
      need(!is.null(data), "No forecast data available")
    )
    
    gain_loss <- data$summary$gain_loss
    
    tags$span(
      paste0(
        if (gain_loss >= 0) "+" else "-",
        scales::dollar(
          abs(gain_loss),
          accuracy = 0.01
        )
      ),
      style = paste0(
        "color: ",
        if (gain_loss >= 0) "#198754" else "#dc3545",
        "; font-weight: bold;"
      )
    )
    
  })
  
  
  output$forecast_horizon <- renderText({
    req(input$forecasted_performance_period)
    
    switch(
      input$forecasted_performance_period,
      "1m" = "1 Month",
      "6m" = "6 Months",
      "1y" = "1 Year"
    )
    
  })
  
  
  output$forecasted_performance_plot <- renderPlot({
      data <- forecast_data()
      
      validate(
        need(!is.null(data), "No forecast data available")
      )
      
      req(input$forecasted_performance_ticker)
      
      stock_forecast <- data$forecasts %>%
        filter(
          ticker == input$forecasted_performance_ticker
        )
      
      validate(
        need(
          nrow(stock_forecast) > 0,
          "No forecast available for this security"
        )
      )
      
      historical_data <- get_historical_prices(
        input$forecasted_performance_ticker
      )
      
      validate(
        need(
          !is.null(historical_data) &&
            nrow(historical_data) > 0,
          "No historical price data available"
        )
      )

      historical_data <- historical_data %>%
        mutate(
          price_date = as.Date(price_date)
        )
      
      stock_forecast <- stock_forecast %>%
        mutate(
          forecast_date = as.Date(forecast_date),
          
          target_date = case_when(
            horizon == "1m" ~
              forecast_date %m+% months(1),
            
            horizon == "6m" ~
              forecast_date %m+% months(6),
            
            horizon == "1y" ~
              forecast_date %m+% years(1),
            
            TRUE ~ as.Date(NA)
          )
        )
      validate(
        need(
          !any(is.na(stock_forecast$target_date)),
          "Invalid forecast horizon"
        )
      )
      plot_stock_forecast(
        historical_data,
        stock_forecast
      )
      
    },
    
    width = 800,
    height = 400,
    res = 96
  )
  
  output$forecasted_performance_table <- DT::renderDT({
    data <- forecast_data()
    
    validate(
      need(!is.null(data), "No forecast data available")
    )
    
    forecasts <- data$forecasts %>%
      
      select(
        ticker,
        quantity,
        current_adjusted_close,
        predicted_return_pct,
        forecast_adjusted_price,
        current_value,
        forecasted_value,
        gain_loss
      ) %>%
      
      mutate(
        predicted_return_pct = round(
          predicted_return_pct,
          2
        ),
        
        across(
          c(
            current_adjusted_close,
            forecast_adjusted_price,
            current_value,
            forecasted_value,
            gain_loss
          ),
          ~ round(.x, 2)
        )
      )
    
    DT::datatable(
      forecasts,
      rownames = FALSE,
      options = list(
        pageLength = 10,
        scrollX = TRUE,
        autoWidth = TRUE
      ),
      colnames = c(
        "Ticker",
        "Shares",
        "Current Price",
        "Predicted Return (%)",
        "Forecasted Price",
        "Current Value",
        "Forecasted Value",
        "Gain/Loss"
      )
    )
    
  })
  
}

plot_stock_forecast <- function(
    historical_data,
    forecast_data
) {
  ggplot() +
    geom_line(
      data = historical_data,
      aes(
        x = price_date,
        y = adjusted_close
      ),
      color = "steelblue",
      linewidth = 0.8
    ) +
    geom_segment(
      data = forecast_data,
      aes(
        x = forecast_date,
        xend = target_date,
        y = current_adjusted_close,
        yend = forecast_adjusted_price
      ),
      color = "darkorange",
      linewidth = 1,
      linetype = "dashed"
    ) +
    geom_point(
      data = forecast_data,
      aes(
        x = target_date,
        y = forecast_adjusted_price
      ),
      color = "darkorange",
      size = 3
    ) +
    labs(
      title = "Historical Price and Forecast",
      x = "Date",
      y = "Adjusted Closing Price"
    ) +
    
    theme_minimal()
}
