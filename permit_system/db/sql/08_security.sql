-- 08_security.sql : roles and least-privilege permissions (run as a superuser)
-- Safe to run many times. Run it AFTER 01-07 and 09. The Python app does not run this
-- file at start-up, because creating roles needs administrator rights.
--
-- Idea ("least privilege"): every user gets only the rights the job needs.
--   permit_clerk   front-desk staff: register applicants, file and decide permits.
--                  Cannot touch the audit trail and cannot change reference data.
--   permit_auditor read-only: may read the views and the audit trail, nothing else.
-- The roles cannot log in (NOLOGIN). Give them to a real user with, for example:
--   CREATE ROLE amina LOGIN PASSWORD '...' IN ROLE permit_clerk;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'permit_clerk') THEN
        CREATE ROLE permit_clerk NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'permit_auditor') THEN
        CREATE ROLE permit_auditor NOLOGIN;
    END IF;
END $$;

-- start clean, then grant exactly what is needed
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM permit_clerk, permit_auditor;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM permit_clerk, permit_auditor;
GRANT USAGE ON SCHEMA public TO permit_clerk, permit_auditor;

-- clerk: read everything, write applicants and permits (never reference data or history)
GRANT SELECT ON ALL TABLES IN SCHEMA public TO permit_clerk;
GRANT INSERT, UPDATE, DELETE ON applicants, permits TO permit_clerk;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO permit_clerk;
GRANT EXECUTE ON ALL PROCEDURES IN SCHEMA public TO permit_clerk;
-- ...except the application accounts: password hashes stay private (09_users.sql)
REVOKE ALL ON app_users FROM permit_clerk, permit_auditor;

-- auditor: only the reporting views and the audit trail
GRANT SELECT ON v_permit_details, v_status_summary, v_expiring_soon, v_office_workload,
                v_revenue_by_type, v_district_report, v_applicant_summary,
                v_monthly_applications, permit_history
      TO permit_auditor;
