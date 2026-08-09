CREATE TABLE IF NOT EXISTS qd_cnstock_instruments (
    ts_code VARCHAR(16) PRIMARY KEY,
    symbol VARCHAR(12) NOT NULL,
    name VARCHAR(120) NOT NULL DEFAULT '',
    area VARCHAR(80) NOT NULL DEFAULT '',
    industry VARCHAR(120) NOT NULL DEFAULT '',
    market VARCHAR(40) NOT NULL DEFAULT '',
    exchange VARCHAR(12) NOT NULL DEFAULT '',
    currency VARCHAR(12) NOT NULL DEFAULT 'CNY',
    list_status VARCHAR(4) NOT NULL DEFAULT 'L',
    list_date DATE,
    delist_date DATE,
    is_hs VARCHAR(4) NOT NULL DEFAULT '',
    source VARCHAR(40) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS qd_cnstock_trade_calendar (
    exchange VARCHAR(12) NOT NULL,
    cal_date DATE NOT NULL,
    is_open INTEGER NOT NULL,
    pretrade_date DATE,
    source VARCHAR(40) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (exchange, cal_date)
);

CREATE INDEX IF NOT EXISTS idx_cnstock_trade_calendar_open
  ON qd_cnstock_trade_calendar(exchange, is_open, cal_date);

CREATE TABLE IF NOT EXISTS qd_cnstock_daily_basic (
    ts_code VARCHAR(16) NOT NULL,
    trade_date DATE NOT NULL,
    close DOUBLE PRECISION,
    turnover_rate DOUBLE PRECISION,
    turnover_rate_f DOUBLE PRECISION,
    volume_ratio DOUBLE PRECISION,
    pe DOUBLE PRECISION,
    pe_ttm DOUBLE PRECISION,
    pb DOUBLE PRECISION,
    ps DOUBLE PRECISION,
    ps_ttm DOUBLE PRECISION,
    dv_ratio DOUBLE PRECISION,
    dv_ttm DOUBLE PRECISION,
    total_share DOUBLE PRECISION,
    float_share DOUBLE PRECISION,
    free_share DOUBLE PRECISION,
    total_mv DOUBLE PRECISION,
    circ_mv DOUBLE PRECISION,
    source VARCHAR(40) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ts_code, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_cnstock_daily_basic_date
  ON qd_cnstock_daily_basic(trade_date, ts_code);

CREATE TABLE IF NOT EXISTS qd_cnstock_bars (
    ts_code VARCHAR(16) NOT NULL,
    timeframe VARCHAR(8) NOT NULL,
    adjustment VARCHAR(8) NOT NULL DEFAULT 'qfq',
    bar_time TIMESTAMPTZ NOT NULL,
    open DOUBLE PRECISION NOT NULL,
    high DOUBLE PRECISION NOT NULL,
    low DOUBLE PRECISION NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    volume DOUBLE PRECISION NOT NULL DEFAULT 0,
    source VARCHAR(40) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ts_code, timeframe, adjustment, bar_time)
);

CREATE INDEX IF NOT EXISTS idx_cnstock_bars_lookup
  ON qd_cnstock_bars(ts_code, timeframe, adjustment, bar_time);

CREATE TABLE IF NOT EXISTS qd_cnstock_cache_ranges (
    ts_code VARCHAR(16) NOT NULL,
    timeframe VARCHAR(8) NOT NULL,
    adjustment VARCHAR(8) NOT NULL DEFAULT 'qfq',
    range_start TIMESTAMPTZ NOT NULL,
    range_end TIMESTAMPTZ NOT NULL,
    source VARCHAR(40) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ts_code, timeframe, adjustment, range_start, range_end)
);

CREATE INDEX IF NOT EXISTS idx_cnstock_cache_ranges_lookup
  ON qd_cnstock_cache_ranges(ts_code, timeframe, adjustment, range_start, range_end);
