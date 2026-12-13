-- 01_tables.sql : tables, keys, relationships and constraints
-- Digital Permit & License Management System (PostgreSQL 14 or newer)
-- Safe to run many times: every statement uses IF NOT EXISTS.
--
-- Normalisation (see docs/normalization.md): every table is in 3NF.
--   * no repeating groups or arrays (1NF): offices and permit types are linked
--     through the junction table office_permit_types
--   * no partial dependencies (2NF): every non-key column depends on the whole key
--   * no transitive dependencies (3NF): district -> region, permit kind -> fee
--     and validity live in their own tables
-- Naming rule: every key and rule has its own unique, readable name
--   pk_<table>   primary key        fk_<table>_<what>  foreign key
--   uq_<table>_<column>  unique     ck_<table>_<rule>  check rule
-- so an error message (and pgAdmin) tells you exactly which rule was broken.
--
-- Privacy (DPG): NO column stores a national ID number, address or photo.

-- ---------------------------------------------------------------- districts
CREATE TABLE IF NOT EXISTS districts (
    district_name  TEXT NOT NULL,
    region         TEXT NOT NULL,
    CONSTRAINT pk_districts PRIMARY KEY (district_name),
    CONSTRAINT ck_districts_region
        CHECK (region IN ('Northern','North West','Southern','Eastern','Western Area'))
);

-- ------------------------------------------------------------- permit_types
CREATE TABLE IF NOT EXISTS permit_types (
    permit_kind            TEXT NOT NULL,                      -- general / business / building
    type_name       TEXT NOT NULL,
    details_label   TEXT NOT NULL,                      -- text shown in the GUI form
    base_fee        NUMERIC(10,2) NOT NULL,             -- Leones (Le)
    validity_years  SMALLINT NOT NULL,
    CONSTRAINT pk_permit_types PRIMARY KEY (permit_kind),
    CONSTRAINT uq_permit_types_type_name UNIQUE (type_name),
    CONSTRAINT ck_permit_types_kind_format CHECK (permit_kind ~ '^[a-z]+$'),
    CONSTRAINT ck_permit_types_base_fee CHECK (base_fee >= 0),
    CONSTRAINT ck_permit_types_validity_years CHECK (validity_years BETWEEN 1 AND 10)
);

-- ------------------------------------------------------------------ offices
CREATE TABLE IF NOT EXISTS offices (
    office_name  TEXT NOT NULL,
    CONSTRAINT pk_offices PRIMARY KEY (office_name)
);

-- Many-to-many: which office decides on which permit kind
CREATE TABLE IF NOT EXISTS office_permit_types (
    handled_by_office  TEXT NOT NULL,
    handled_kind       TEXT NOT NULL,
    CONSTRAINT pk_office_permit_types PRIMARY KEY (handled_by_office, handled_kind),
    CONSTRAINT fk_office_permit_types_office FOREIGN KEY (handled_by_office)
        REFERENCES offices(office_name) ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_office_permit_types_kind FOREIGN KEY (handled_kind)
        REFERENCES permit_types(permit_kind) ON UPDATE CASCADE ON DELETE CASCADE
);

-- --------------------------------------------------------------- applicants
CREATE TABLE IF NOT EXISTS applicants (
    applicant_id     TEXT NOT NULL,                     -- APP-001
    full_name        TEXT NOT NULL,
    phone            TEXT NOT NULL,
    district         TEXT NOT NULL,
    date_registered  DATE NOT NULL DEFAULT CURRENT_DATE,
    CONSTRAINT pk_applicants PRIMARY KEY (applicant_id),
    CONSTRAINT ck_applicants_id_format CHECK (applicant_id ~ '^APP-[0-9]{3,}$'),
    CONSTRAINT ck_applicants_full_name_length CHECK (char_length(full_name) BETWEEN 3 AND 60),
    CONSTRAINT ck_applicants_phone_format CHECK (phone ~ '^\+?[0-9][0-9 -]{6,18}$'),
    CONSTRAINT fk_applicants_district FOREIGN KEY (district)
        REFERENCES districts(district_name) ON UPDATE CASCADE
);

-- ------------------------------------------------------------------ permits
CREATE TABLE IF NOT EXISTS permits (
    permit_id     TEXT NOT NULL,                        -- PRM-001
    applicant_ref TEXT NOT NULL,                        -- who applied
    kind_ref      TEXT NOT NULL,                        -- which permit type
    details       TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'Submitted',
    office_ref    TEXT,                                 -- office that decides
    date_applied  DATE NOT NULL DEFAULT CURRENT_DATE,
    issue_date    DATE,
    expiry_date   DATE,
    CONSTRAINT pk_permits PRIMARY KEY (permit_id),
    CONSTRAINT ck_permits_id_format CHECK (permit_id ~ '^PRM-[0-9]{3,}$'),
    CONSTRAINT fk_permits_applicant FOREIGN KEY (applicant_ref)
        REFERENCES applicants(applicant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_permits_kind FOREIGN KEY (kind_ref)
        REFERENCES permit_types(permit_kind) ON UPDATE CASCADE,
    CONSTRAINT fk_permits_office FOREIGN KEY (office_ref)
        REFERENCES offices(office_name) ON UPDATE CASCADE,
    CONSTRAINT ck_permits_details_length CHECK (char_length(details) BETWEEN 3 AND 120),
    CONSTRAINT ck_permits_status_values
        CHECK (status IN ('Submitted','Under Review','Approved','Rejected','Expired')),
    CONSTRAINT ck_permits_expiry_after_issue
        CHECK (expiry_date IS NULL OR issue_date IS NULL OR expiry_date >= issue_date),
    CONSTRAINT ck_permits_approved_has_expiry
        CHECK (status NOT IN ('Approved','Expired') OR expiry_date IS NOT NULL)
);

-- audit trail: one row per change, filled automatically by a trigger
CREATE TABLE IF NOT EXISTS permit_history (
    history_id   BIGSERIAL,
    permit_ref   TEXT NOT NULL,
    old_status   TEXT,
    new_status   TEXT NOT NULL,
    office_at_change  TEXT,
    note         TEXT NOT NULL,
    changed_at   TIMESTAMP NOT NULL DEFAULT now(),
    changed_by   TEXT,                       -- application user who made the change
    CONSTRAINT pk_permit_history PRIMARY KEY (history_id),
    CONSTRAINT fk_permit_history_permit FOREIGN KEY (permit_ref)
        REFERENCES permits(permit_id) ON DELETE CASCADE
);

-- upgrade for databases created before the login feature existed
ALTER TABLE permit_history ADD COLUMN IF NOT EXISTS changed_by TEXT;
