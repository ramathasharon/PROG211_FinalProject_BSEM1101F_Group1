-- queries/11_constraint_names.sql : every key and rule has its own unique name
-- Naming rule:  pk_  primary key | fk_  foreign key | uq_  unique | ck_  check rule
-- Show this to the lecturer to prove each primary key is named and unique.

-- 1. All primary keys (one per table, each with its own name)
SELECT conrelid::regclass AS table_name, conname AS primary_key_name,
       pg_get_constraintdef(oid) AS definition
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace AND contype = 'p'
ORDER BY 1::text;

-- 2. Every constraint in the database: type, table and name
SELECT conrelid::regclass AS table_name,
       CASE contype WHEN 'p' THEN 'PRIMARY KEY' WHEN 'f' THEN 'FOREIGN KEY'
                    WHEN 'u' THEN 'UNIQUE'      WHEN 'c' THEN 'CHECK' END AS constraint_type,
       conname AS constraint_name
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace
ORDER BY 1::text, 2, 3;

-- 3. Proof the names are unique: both numbers must be equal (27 and 27)
SELECT count(*) AS constraints, count(DISTINCT conname) AS distinct_names
FROM pg_constraint WHERE connamespace = 'public'::regnamespace;

-- 4. A broken rule now says exactly which one it was (error names ck_applicants_phone_format)
-- INSERT INTO applicants VALUES ('APP-100','Test Person','abc12345','Bo');

-- 5. Every primary key COLUMN has a name that no other table uses
--    (a foreign key to it uses a different name, for example permits.applicant_ref -> applicants.applicant_id)
SELECT c.conrelid::regclass AS table_name, a.attname AS primary_key_column,
       (SELECT count(*) FROM information_schema.columns ic
          JOIN information_schema.tables it USING (table_schema, table_name)
         WHERE ic.table_schema = 'public' AND it.table_type = 'BASE TABLE'
           AND ic.column_name = a.attname) AS tables_using_this_name
FROM pg_constraint c
JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)
WHERE c.contype = 'p' AND c.connamespace = 'public'::regnamespace
ORDER BY 1::text;
