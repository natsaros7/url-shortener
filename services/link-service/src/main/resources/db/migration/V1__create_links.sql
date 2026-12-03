CREATE SEQUENCE link_id_seq START WITH 238328;   -- 62^3: the first generated code is "1000" (4 chars)
CREATE TABLE links (
  short_code  varchar(32)   PRIMARY KEY,
  target_url  varchar(2048) NOT NULL,
  origin      varchar(16)   NOT NULL,
  created_at  timestamptz   NOT NULL,
  expires_at  timestamptz
);
