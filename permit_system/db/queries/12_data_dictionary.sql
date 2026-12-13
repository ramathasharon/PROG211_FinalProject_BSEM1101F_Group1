-- queries/12_data_dictionary.sql : the data dictionary, read live from the database
-- One row per column: table, column, type, NULL or NOT NULL, default and key role.
SELECT c.table_name,
       c.column_name,
       CASE WHEN c.data_type = 'numeric' THEN 'numeric(' || c.numeric_precision || ',' || c.numeric_scale || ')'
            ELSE c.data_type END                                    AS data_type,
       CASE c.is_nullable WHEN 'NO' THEN 'NOT NULL' ELSE 'NULL' END AS nullable,
       c.column_default,
       concat_ws(', ',
         (SELECT 'PRIMARY KEY' FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage k USING (constraint_schema, constraint_name)
           WHERE tc.constraint_type = 'PRIMARY KEY' AND k.table_name = c.table_name
             AND k.column_name = c.column_name),
         (SELECT 'FOREIGN KEY -> ' || ccu.table_name || '(' || ccu.column_name || ')'
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage k USING (constraint_schema, constraint_name)
            JOIN information_schema.constraint_column_usage ccu USING (constraint_schema, constraint_name)
           WHERE tc.constraint_type = 'FOREIGN KEY' AND k.table_name = c.table_name
             AND k.column_name = c.column_name LIMIT 1)) AS key_role
FROM information_schema.columns c
JOIN information_schema.tables t USING (table_schema, table_name)
WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE'
ORDER BY c.table_name, c.ordinal_position;
