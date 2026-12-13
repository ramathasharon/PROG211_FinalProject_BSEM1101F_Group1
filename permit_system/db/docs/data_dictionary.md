# Data dictionary

Generated from the live database with `queries/12_data_dictionary.sql`. Every primary key column has a name that no other table uses; the columns that point to a key use a different name (for example `permits.applicant_ref` points to `applicants.applicant_id`).

## districts

The 16 districts of Sierra Leone and their region.

| Column | Type | Null? | Default | Key |
|---|---|---|---|---|
| `district_name` | text | NOT NULL |  | PRIMARY KEY |
| `region` | text | NOT NULL |  |  |

Constraints:

| Name | Type | Rule |
|---|---|---|
| `ck_districts_region` | CHECK | `CHECK ((region = ANY (ARRAY['Northern'::text, 'North West'::text, 'Southern'::text, 'Eastern'::text, 'Western Area'::text])))` |
| `pk_districts` | PRIMARY KEY | `PRIMARY KEY (district_name)` |

## permit_types

The kinds of permit (general, business, building) with fee and validity.

| Column | Type | Null? | Default | Key |
|---|---|---|---|---|
| `permit_kind` | text | NOT NULL |  | PRIMARY KEY |
| `type_name` | text | NOT NULL |  |  |
| `details_label` | text | NOT NULL |  |  |
| `base_fee` | numeric(10,2) | NOT NULL |  |  |
| `validity_years` | smallint | NOT NULL |  |  |

Constraints:

| Name | Type | Rule |
|---|---|---|
| `ck_permit_types_base_fee` | CHECK | `CHECK ((base_fee >= (0)::numeric))` |
| `ck_permit_types_kind_format` | CHECK | `CHECK ((permit_kind ~ '^[a-z]+$'::text))` |
| `ck_permit_types_validity_years` | CHECK | `CHECK (((validity_years >= 1) AND (validity_years <= 10)))` |
| `pk_permit_types` | PRIMARY KEY | `PRIMARY KEY (permit_kind)` |
| `uq_permit_types_type_name` | UNIQUE | `UNIQUE (type_name)` |

## offices

Licensing offices that decide on permits.

| Column | Type | Null? | Default | Key |
|---|---|---|---|---|
| `office_name` | text | NOT NULL |  | PRIMARY KEY |

Constraints:

| Name | Type | Rule |
|---|---|---|
| `pk_offices` | PRIMARY KEY | `PRIMARY KEY (office_name)` |

## office_permit_types

Junction table: which office handles which permit kind (many-to-many).

| Column | Type | Null? | Default | Key |
|---|---|---|---|---|
| `handled_by_office` | text | NOT NULL |  | PRIMARY KEY, FOREIGN KEY -> offices(office_name) |
| `handled_kind` | text | NOT NULL |  | PRIMARY KEY, FOREIGN KEY -> permit_types(permit_kind) |

Constraints:

| Name | Type | Rule |
|---|---|---|
| `fk_office_permit_types_kind` | FOREIGN KEY | `FOREIGN KEY (handled_kind) REFERENCES permit_types(permit_kind) ON UPDATE CASCADE ON DELETE CASCADE` |
| `fk_office_permit_types_office` | FOREIGN KEY | `FOREIGN KEY (handled_by_office) REFERENCES offices(office_name) ON UPDATE CASCADE ON DELETE CASCADE` |
| `pk_office_permit_types` | PRIMARY KEY | `PRIMARY KEY (handled_by_office, handled_kind)` |

## applicants

People who apply. Only name, phone and district are stored (data minimisation).

| Column | Type | Null? | Default | Key |
|---|---|---|---|---|
| `applicant_id` | text | NOT NULL |  | PRIMARY KEY |
| `full_name` | text | NOT NULL |  |  |
| `phone` | text | NOT NULL |  |  |
| `district` | text | NOT NULL |  | FOREIGN KEY -> districts(district_name) |
| `date_registered` | date | NOT NULL | `CURRENT_DATE` |  |

Constraints:

| Name | Type | Rule |
|---|---|---|
| `ck_applicants_full_name_length` | CHECK | `CHECK (((char_length(full_name) >= 3) AND (char_length(full_name) <= 60)))` |
| `ck_applicants_id_format` | CHECK | `CHECK ((applicant_id ~ '^APP-[0-9]{3,}$'::text))` |
| `ck_applicants_phone_format` | CHECK | `CHECK ((phone ~ '^\+?[0-9][0-9 -]{6,18}$'::text))` |
| `fk_applicants_district` | FOREIGN KEY | `FOREIGN KEY (district) REFERENCES districts(district_name) ON UPDATE CASCADE` |
| `pk_applicants` | PRIMARY KEY | `PRIMARY KEY (applicant_id)` |

## permits

Every permit application and where it stands in the workflow.

| Column | Type | Null? | Default | Key |
|---|---|---|---|---|
| `permit_id` | text | NOT NULL |  | PRIMARY KEY |
| `applicant_ref` | text | NOT NULL |  | FOREIGN KEY -> applicants(applicant_id) |
| `kind_ref` | text | NOT NULL |  | FOREIGN KEY -> permit_types(permit_kind) |
| `details` | text | NOT NULL |  |  |
| `status` | text | NOT NULL | `'Submitted'::text` |  |
| `office_ref` | text | NULL |  | FOREIGN KEY -> offices(office_name) |
| `date_applied` | date | NOT NULL | `CURRENT_DATE` |  |
| `issue_date` | date | NULL |  |  |
| `expiry_date` | date | NULL |  |  |

Constraints:

| Name | Type | Rule |
|---|---|---|
| `ck_permits_approved_has_expiry` | CHECK | `CHECK (((status <> ALL (ARRAY['Approved'::text, 'Expired'::text])) OR (expiry_date IS NOT NULL)))` |
| `ck_permits_details_length` | CHECK | `CHECK (((char_length(details) >= 3) AND (char_length(details) <= 120)))` |
| `ck_permits_expiry_after_issue` | CHECK | `CHECK (((expiry_date IS NULL) OR (issue_date IS NULL) OR (expiry_date >= issue_date)))` |
| `ck_permits_id_format` | CHECK | `CHECK ((permit_id ~ '^PRM-[0-9]{3,}$'::text))` |
| `ck_permits_status_values` | CHECK | `CHECK ((status = ANY (ARRAY['Submitted'::text, 'Under Review'::text, 'Approved'::text, 'Rejected'::text, 'Expired'::text])))` |
| `fk_permits_applicant` | FOREIGN KEY | `FOREIGN KEY (applicant_ref) REFERENCES applicants(applicant_id) ON DELETE RESTRICT` |
| `fk_permits_kind` | FOREIGN KEY | `FOREIGN KEY (kind_ref) REFERENCES permit_types(permit_kind) ON UPDATE CASCADE` |
| `fk_permits_office` | FOREIGN KEY | `FOREIGN KEY (office_ref) REFERENCES offices(office_name) ON UPDATE CASCADE` |
| `pk_permits` | PRIMARY KEY | `PRIMARY KEY (permit_id)` |

## permit_history

Audit trail, one row per change, written by a trigger.

| Column | Type | Null? | Default | Key |
|---|---|---|---|---|
| `history_id` | bigint | NOT NULL | `nextval('permit_history_history_id_seq'::regclass)` | PRIMARY KEY |
| `permit_ref` | text | NOT NULL |  | FOREIGN KEY -> permits(permit_id) |
| `old_status` | text | NULL |  |  |
| `new_status` | text | NOT NULL |  |  |
| `office_at_change` | text | NULL |  |  |
| `note` | text | NOT NULL |  |  |
| `changed_at` | timestamp without time zone | NOT NULL | `now()` |  |

Constraints:

| Name | Type | Rule |
|---|---|---|
| `fk_permit_history_permit` | FOREIGN KEY | `FOREIGN KEY (permit_ref) REFERENCES permits(permit_id) ON DELETE CASCADE` |
| `pk_permit_history` | PRIMARY KEY | `PRIMARY KEY (history_id)` |
