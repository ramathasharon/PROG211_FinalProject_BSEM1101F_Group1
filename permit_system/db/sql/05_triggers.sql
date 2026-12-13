-- 05_triggers.sql : rules the database enforces by itself, whichever program
-- (Python, psql, another tool) changes the data. Safe to repeat.
--
-- Firing order for BEFORE triggers on one table is alphabetical by name,
-- so the names start with a number to make the order explicit.

-- ===========================================================================
-- 1. Only allowed status changes (the workflow state machine)
-- ===========================================================================
CREATE OR REPLACE FUNCTION tf_validate_status_transition() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT (
        (OLD.status = 'Submitted'    AND NEW.status IN ('Under Review','Rejected'))
     OR (OLD.status = 'Under Review' AND NEW.status IN ('Approved','Rejected'))
     OR (OLD.status = 'Approved'     AND NEW.status = 'Expired')
     OR (OLD.status = 'Expired'      AND NEW.status = 'Approved'
                                     AND NEW.expiry_date > OLD.expiry_date)  -- renewal
    ) THEN
        RAISE EXCEPTION 'A % permit cannot become % (permit %)',
                        OLD.status, NEW.status, OLD.permit_id
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_1_validate_transition ON permits;
CREATE TRIGGER trg_1_validate_transition
    BEFORE UPDATE OF status ON permits
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION tf_validate_status_transition();

-- ===========================================================================
-- 2. Set issue and expiry dates automatically when a permit is approved
-- ===========================================================================
CREATE OR REPLACE FUNCTION tf_set_approval_dates() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    NEW.issue_date  := COALESCE(NEW.issue_date, CURRENT_DATE);
    NEW.expiry_date := COALESCE(
        NEW.expiry_date,
        NEW.issue_date + 365 * (SELECT validity_years FROM permit_types
                                 WHERE permit_kind = NEW.kind_ref));
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_2_set_approval_dates ON permits;
CREATE TRIGGER trg_2_set_approval_dates
    BEFORE UPDATE OF status ON permits
    FOR EACH ROW
    WHEN (OLD.status = 'Under Review' AND NEW.status = 'Approved')
    EXECUTE FUNCTION tf_set_approval_dates();

-- ===========================================================================
-- 3. An office may only be attached to permit kinds it is responsible for
-- ===========================================================================
CREATE OR REPLACE FUNCTION tf_check_office_responsibility() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT fn_office_handles(NEW.office_ref, NEW.kind_ref) THEN
        RAISE EXCEPTION '% does not handle % permits', NEW.office_ref, NEW.kind_ref
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_3_check_office ON permits;
CREATE TRIGGER trg_3_check_office
    BEFORE INSERT OR UPDATE OF office_ref ON permits
    FOR EACH ROW WHEN (NEW.office_ref IS NOT NULL)
    EXECUTE FUNCTION tf_check_office_responsibility();

-- ===========================================================================
-- 4. No duplicate live applications (same applicant, same type, same details)
-- ===========================================================================
CREATE OR REPLACE FUNCTION tf_prevent_duplicate_application() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM permits
                WHERE applicant_ref = NEW.applicant_ref
                  AND kind_ref = NEW.kind_ref
                  AND lower(details) = lower(NEW.details)
                  AND status IN ('Submitted','Under Review','Approved')) THEN
        RAISE EXCEPTION 'Applicant % already has a live % application for "%"',
                        NEW.applicant_ref, NEW.kind_ref, NEW.details
              USING ERRCODE = 'unique_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_4_prevent_duplicate ON permits;
CREATE TRIGGER trg_4_prevent_duplicate
    BEFORE INSERT ON permits
    FOR EACH ROW EXECUTE FUNCTION tf_prevent_duplicate_application();

-- Who is making the change? The application runs
--   SELECT set_config('app.current_user', '<username>', false)
-- after sign-in. Changes made directly in psql fall back to the database login.
CREATE OR REPLACE FUNCTION fn_current_actor() RETURNS TEXT
LANGUAGE sql STABLE AS $$
    SELECT COALESCE(NULLIF(current_setting('app.current_user', true), ''), session_user::text)
$$;

-- ===========================================================================
-- 5. Audit trail: every creation and change is written to permit_history
-- ===========================================================================
-- SECURITY DEFINER: the log is written with the owner's rights, so a clerk who
-- may update permits still cannot insert, edit or delete history rows directly.
CREATE OR REPLACE FUNCTION tf_log_permit_history() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO permit_history (permit_ref, old_status, new_status, office_at_change, note, changed_by)
        VALUES (NEW.permit_id, NULL, NEW.status, NEW.office_ref,
                CASE WHEN NEW.status = 'Submitted' THEN 'Application submitted'
                     ELSE 'Record created with status ' || NEW.status END,
                fn_current_actor());
    ELSIF OLD.status = 'Expired' AND NEW.status = 'Approved' THEN
        INSERT INTO permit_history (permit_ref, old_status, new_status, office_at_change, note, changed_by)
        VALUES (NEW.permit_id, OLD.status, NEW.status, NEW.office_ref,
                'Renewed until ' || NEW.expiry_date, fn_current_actor());
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO permit_history (permit_ref, old_status, new_status, office_at_change, note, changed_by)
        VALUES (NEW.permit_id, OLD.status, NEW.status, NEW.office_ref,
                'Status ' || OLD.status || ' -> ' || NEW.status, fn_current_actor());
    ELSIF NEW.expiry_date IS DISTINCT FROM OLD.expiry_date THEN
        INSERT INTO permit_history (permit_ref, old_status, new_status, office_at_change, note, changed_by)
        VALUES (NEW.permit_id, OLD.status, NEW.status, NEW.office_ref,
                'Renewed until ' || NEW.expiry_date, fn_current_actor());
    ELSIF NEW.details IS DISTINCT FROM OLD.details THEN
        INSERT INTO permit_history (permit_ref, old_status, new_status, office_at_change, note, changed_by)
        VALUES (NEW.permit_id, OLD.status, NEW.status, NEW.office_ref,
                'Details updated', fn_current_actor());
    END IF;
    RETURN NULL;                       -- AFTER trigger: return value is ignored
END $$;

DROP TRIGGER IF EXISTS trg_5_log_history ON permits;
CREATE TRIGGER trg_5_log_history
    AFTER INSERT OR UPDATE ON permits
    FOR EACH ROW EXECUTE FUNCTION tf_log_permit_history();
