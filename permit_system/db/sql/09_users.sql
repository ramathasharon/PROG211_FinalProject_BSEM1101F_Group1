-- 09_users.sql : accounts for the application login (Administrator, Permit Clerk, Auditor)
-- Safe to run many times. Same naming rule as 01_tables.sql: every rule has a unique name.
--
-- Security: only a salted PBKDF2 hash is stored, never the password itself.
-- The permit_clerk and permit_auditor database roles get NO access to this table
-- (see 08_security.sql), so a read-only login cannot copy the hashes.

CREATE TABLE IF NOT EXISTS app_users (
    user_id               TEXT NOT NULL,                  -- USR-001
    username              TEXT NOT NULL,                  -- lower case, used to sign in
    full_name             TEXT NOT NULL,
    role                  TEXT NOT NULL,
    password_hash         TEXT NOT NULL,                  -- pbkdf2_sha256$iterations$salt$hash
    is_active             BOOLEAN NOT NULL DEFAULT TRUE,
    must_change_password  BOOLEAN NOT NULL DEFAULT FALSE, -- set after an administrator reset
    failed_attempts       SMALLINT NOT NULL DEFAULT 0,
    locked_until          TIMESTAMP,
    last_login            TIMESTAMP,
    created_at            TIMESTAMP NOT NULL DEFAULT now(),
    CONSTRAINT pk_app_users PRIMARY KEY (user_id),
    CONSTRAINT uq_app_users_username UNIQUE (username),
    CONSTRAINT ck_app_users_id_format CHECK (user_id ~ '^USR-[0-9]{3,}$'),
    CONSTRAINT ck_app_users_username_format
        CHECK (username ~ '^[a-z0-9][a-z0-9._-]{2,29}$'),
    CONSTRAINT ck_app_users_full_name_length CHECK (char_length(full_name) BETWEEN 3 AND 60),
    CONSTRAINT ck_app_users_role_values
        CHECK (role IN ('Administrator','Permit Clerk','Auditor'))
);

-- Only the application's own database login may read or write accounts.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'permit_clerk') THEN
        REVOKE ALL ON app_users FROM permit_clerk;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'permit_auditor') THEN
        REVOKE ALL ON app_users FROM permit_auditor;
    END IF;
END $$;
