\getenv password APP_PASSWORD
BEGIN;
DO $$
BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='desk') THEN
    CREATE ROLE desk LOGIN;
 END IF;
END $$;
ALTER ROLE desk PASSWORD :'password';
CREATE TABLE IF NOT EXISTS apex_ledger(id integer PRIMARY KEY, body text NOT NULL);
GRANT SELECT, INSERT, UPDATE ON apex_ledger TO desk;
COMMIT;
