-- Roles insert trigger function
CREATE OR REPLACE FUNCTION trg_roles_insert() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Roles', NEW."RoleID"::int, 'INSERT', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Roles update trigger function
CREATE OR REPLACE FUNCTION trg_roles_update() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    IF NEW."RoleName" IS NOT DISTINCT FROM OLD."RoleName" AND NEW."Description" IS NOT DISTINCT FROM OLD."Description" THEN
        RETURN NULL;
    END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Roles', NEW."RoleID"::int, 'UPDATE', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Roles delete trigger function
CREATE OR REPLACE FUNCTION trg_roles_delete() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Roles', OLD."RoleID"::int, 'DELETE', json_build_object('RoleID', OLD."RoleID")::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Trigger definitions
DROP TRIGGER IF EXISTS trg_roles_insert ON "Roles";
DROP TRIGGER IF EXISTS trg_roles_update ON "Roles";
DROP TRIGGER IF EXISTS trg_roles_delete ON "Roles";
CREATE TRIGGER trg_roles_insert AFTER INSERT ON "Roles" FOR EACH ROW EXECUTE FUNCTION trg_roles_insert();
CREATE TRIGGER trg_roles_update AFTER UPDATE ON "Roles" FOR EACH ROW EXECUTE FUNCTION trg_roles_update();
CREATE TRIGGER trg_roles_delete AFTER DELETE ON "Roles" FOR EACH ROW EXECUTE FUNCTION trg_roles_delete();

-- Users insert trigger function
CREATE OR REPLACE FUNCTION trg_users_insert() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Users', NEW."UserID"::int, 'INSERT', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Users update trigger function
CREATE OR REPLACE FUNCTION trg_users_update() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    IF NEW."Username" IS NOT DISTINCT FROM OLD."Username" AND
       NEW."RealName" IS NOT DISTINCT FROM OLD."RealName" AND
       NEW."Email" IS NOT DISTINCT FROM OLD."Email" AND
       NEW."RoleID" IS NOT DISTINCT FROM OLD."RoleID" AND
       NEW."IsActive" IS NOT DISTINCT FROM OLD."IsActive" THEN
        RETURN NULL;
    END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Users', NEW."UserID"::int, 'UPDATE', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Users delete trigger function
CREATE OR REPLACE FUNCTION trg_users_delete() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Users', OLD."UserID"::int, 'DELETE', json_build_object('UserID', OLD."UserID")::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Trigger definitions
DROP TRIGGER IF EXISTS trg_users_insert ON "Users";
DROP TRIGGER IF EXISTS trg_users_update ON "Users";
DROP TRIGGER IF EXISTS trg_users_delete ON "Users";
CREATE TRIGGER trg_users_insert AFTER INSERT ON "Users" FOR EACH ROW EXECUTE FUNCTION trg_users_insert();
CREATE TRIGGER trg_users_update AFTER UPDATE ON "Users" FOR EACH ROW EXECUTE FUNCTION trg_users_update();
CREATE TRIGGER trg_users_delete AFTER DELETE ON "Users" FOR EACH ROW EXECUTE FUNCTION trg_users_delete();

-- Questions insert trigger function
CREATE OR REPLACE FUNCTION trg_questions_insert() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Questions', NEW."QuestionID"::int, 'INSERT', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Questions update trigger function
CREATE OR REPLACE FUNCTION trg_questions_update() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    IF NEW."QuestionText" IS NOT DISTINCT FROM OLD."QuestionText" AND
       NEW."CorrectAnswer" IS NOT DISTINCT FROM OLD."CorrectAnswer" AND
       NEW."QuestionType" IS NOT DISTINCT FROM OLD."QuestionType" THEN
        RETURN NULL;
    END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Questions', NEW."QuestionID"::int, 'UPDATE', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Questions delete trigger function
CREATE OR REPLACE FUNCTION trg_questions_delete() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('Questions', OLD."QuestionID"::int, 'DELETE', json_build_object('QuestionID', OLD."QuestionID")::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Trigger definitions
DROP TRIGGER IF EXISTS trg_questions_insert ON "Questions";
DROP TRIGGER IF EXISTS trg_questions_update ON "Questions";
DROP TRIGGER IF EXISTS trg_questions_delete ON "Questions";
CREATE TRIGGER trg_questions_insert AFTER INSERT ON "Questions" FOR EACH ROW EXECUTE FUNCTION trg_questions_insert();
CREATE TRIGGER trg_questions_update AFTER UPDATE ON "Questions" FOR EACH ROW EXECUTE FUNCTION trg_questions_update();
CREATE TRIGGER trg_questions_delete AFTER DELETE ON "Questions" FOR EACH ROW EXECUTE FUNCTION trg_questions_delete();

-- ExamPapers insert trigger function
CREATE OR REPLACE FUNCTION trg_exampapers_insert() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('ExamPapers', NEW."PaperID"::int, 'INSERT', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- ExamPapers update trigger function
CREATE OR REPLACE FUNCTION trg_exampapers_update() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    IF NEW."PaperName" IS NOT DISTINCT FROM OLD."PaperName" AND
       NEW."TotalScore" IS NOT DISTINCT FROM OLD."TotalScore" AND
       NEW."IsPublished" IS NOT DISTINCT FROM OLD."IsPublished" THEN
        RETURN NULL;
    END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('ExamPapers', NEW."PaperID"::int, 'UPDATE', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- ExamPapers delete trigger function
CREATE OR REPLACE FUNCTION trg_exampapers_delete() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('ExamPapers', OLD."PaperID"::int, 'DELETE', json_build_object('PaperID', OLD."PaperID")::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Trigger definitions
DROP TRIGGER IF EXISTS trg_exampapers_insert ON "ExamPapers";
DROP TRIGGER IF EXISTS trg_exampapers_update ON "ExamPapers";
DROP TRIGGER IF EXISTS trg_exampapers_delete ON "ExamPapers";
CREATE TRIGGER trg_exampapers_insert AFTER INSERT ON "ExamPapers" FOR EACH ROW EXECUTE FUNCTION trg_exampapers_insert();
CREATE TRIGGER trg_exampapers_update AFTER UPDATE ON "ExamPapers" FOR EACH ROW EXECUTE FUNCTION trg_exampapers_update();
CREATE TRIGGER trg_exampapers_delete AFTER DELETE ON "ExamPapers" FOR EACH ROW EXECUTE FUNCTION trg_exampapers_delete();

-- PaperQuestions insert trigger function
CREATE OR REPLACE FUNCTION trg_paperquestions_insert() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('PaperQuestions', NEW."ID"::int, 'INSERT', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- PaperQuestions update trigger function
CREATE OR REPLACE FUNCTION trg_paperquestions_update() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    IF NEW."QuestionOrder" IS NOT DISTINCT FROM OLD."QuestionOrder" AND
       NEW."AssignedScore" IS NOT DISTINCT FROM OLD."AssignedScore" THEN
        RETURN NULL;
    END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('PaperQuestions', NEW."ID"::int, 'UPDATE', to_json(NEW)::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- PaperQuestions delete trigger function
CREATE OR REPLACE FUNCTION trg_paperquestions_delete() RETURNS TRIGGER AS $$
DECLARE v_log_id BIGINT;
BEGIN
    -- Align the IF statement with the enclosing block.
    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;

    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")
    VALUES ('PaperQuestions', OLD."ID"::int, 'DELETE', json_build_object('ID', OLD."ID")::text, NOW(), 'postgres')
    RETURNING "LogID" INTO v_log_id;

    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")
    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Trigger definitions
DROP TRIGGER IF EXISTS trg_paperquestions_insert ON "PaperQuestions";
DROP TRIGGER IF EXISTS trg_paperquestions_update ON "PaperQuestions";
DROP TRIGGER IF EXISTS trg_paperquestions_delete ON "PaperQuestions";
CREATE TRIGGER trg_paperquestions_insert AFTER INSERT ON "PaperQuestions" FOR EACH ROW EXECUTE FUNCTION trg_paperquestions_insert();
CREATE TRIGGER trg_paperquestions_update AFTER UPDATE ON "PaperQuestions" FOR EACH ROW EXECUTE FUNCTION trg_paperquestions_update();
CREATE TRIGGER trg_paperquestions_delete AFTER DELETE ON "PaperQuestions" FOR EACH ROW EXECUTE FUNCTION trg_paperquestions_delete();

DROP TRIGGER IF EXISTS trg_paperquestions_insert ON "PaperQuestions";

DROP TRIGGER IF EXISTS trg_paperquestions_update ON "PaperQuestions";

DROP TRIGGER IF EXISTS trg_paperquestions_delete ON "PaperQuestions";

CREATE TRIGGER trg_paperquestions_insert AFTER INSERT ON "PaperQuestions" FOR EACH ROW EXECUTE FUNCTION trg_paperquestions_insert();

CREATE TRIGGER trg_paperquestions_update AFTER UPDATE ON "PaperQuestions" FOR EACH ROW EXECUTE FUNCTION trg_paperquestions_update();

CREATE TRIGGER trg_paperquestions_delete AFTER DELETE ON "PaperQuestions" FOR EACH ROW EXECUTE FUNCTION trg_paperquestions_delete();


-- ExamRecords insert trigger function

CREATE OR REPLACE FUNCTION trg_examrecords_insert() RETURNS TRIGGER AS $$

DECLARE v_log_id BIGINT;

BEGIN

    -- Align the IF statement with the enclosing block.

    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;



    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")

    VALUES ('ExamRecords', NEW."RecordID"::int, 'INSERT', to_json(NEW)::text, NOW(), 'postgres')

    RETURNING "LogID" INTO v_log_id;



    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")

    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);

    RETURN NULL;

END;

$$ LANGUAGE plpgsql;



-- ExamRecords update trigger function

CREATE OR REPLACE FUNCTION trg_examrecords_update() RETURNS TRIGGER AS $$

DECLARE v_log_id BIGINT;

BEGIN

    -- Align the IF statement with the enclosing block.

    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;



    IF NEW."Score" IS NOT DISTINCT FROM OLD."Score" AND

       NEW."IsSubmitted" IS NOT DISTINCT FROM OLD."IsSubmitted" THEN

        RETURN NULL;

    END IF;



    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")

    VALUES ('ExamRecords', NEW."RecordID"::int, 'UPDATE', to_json(NEW)::text, NOW(), 'postgres')

    RETURNING "LogID" INTO v_log_id;



    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")

    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);

    RETURN NULL;

END;

$$ LANGUAGE plpgsql;



-- ExamRecords delete trigger function

CREATE OR REPLACE FUNCTION trg_examrecords_delete() RETURNS TRIGGER AS $$

DECLARE v_log_id BIGINT;

BEGIN

    -- Align the IF statement with the enclosing block.

    IF current_setting('sync.is_synchronizing', TRUE) = 'true' THEN RETURN NULL; END IF;



    INSERT INTO "DataChangeLog" ("TableName", "RecordID", "OperationType", "ChangeData", "ChangeTime", "SourceDB")

    VALUES ('ExamRecords', OLD."RecordID"::int, 'DELETE', json_build_object('RecordID', OLD."RecordID")::text, NOW(), 'postgres')

    RETURNING "LogID" INTO v_log_id;



    INSERT INTO "ChangeLogSyncStatus" ("LogID", "TargetDB", "IsSynced")

    VALUES (v_log_id, 'mysql', 0), (v_log_id, 'SQLServer', 0);

    RETURN NULL;

END;

$$ LANGUAGE plpgsql;
-- Trigger definitions
DROP TRIGGER IF EXISTS trg_examrecords_insert ON "ExamRecords";
DROP TRIGGER IF EXISTS trg_examrecords_update ON "ExamRecords";
DROP TRIGGER IF EXISTS trg_examrecords_delete ON "ExamRecords";
CREATE TRIGGER trg_examrecords_insert AFTER INSERT ON "ExamRecords" FOR EACH ROW EXECUTE FUNCTION trg_examrecords_insert();
CREATE TRIGGER trg_examrecords_update AFTER UPDATE ON "ExamRecords" FOR EACH ROW EXECUTE FUNCTION trg_examrecords_update();
CREATE TRIGGER trg_examrecords_delete AFTER DELETE ON "ExamRecords" FOR EACH ROW EXECUTE FUNCTION trg_examrecords_delete();