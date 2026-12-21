CREATE TABLE merchant_policy (
  merchant VARCHAR(80) PRIMARY KEY,
  retries INT NOT NULL DEFAULT 0,
  secondary_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  daily_usd DECIMAL(18,2) NULL
);
INSERT INTO merchant_policy VALUES
 ('regular',0,FALSE,NULL),('flex',1,TRUE,NULL),('limited',1,TRUE,20.00);

CREATE TABLE merchant_dispatch (
  tx CHAR(36) PRIMARY KEY,
  account_id CHAR(36) NOT NULL,
  payment CHAR(36) NOT NULL,
  kind VARCHAR(12) NOT NULL,
  amount DECIMAL(18,4) NOT NULL,
  currency CHAR(3) NOT NULL,
  provider CHAR(1) NOT NULL,
  business_day DATE NOT NULL,
  outcome VARCHAR(12) NOT NULL,
  INDEX by_payment(account_id,payment),
  INDEX by_day(account_id,business_day,currency)
);
