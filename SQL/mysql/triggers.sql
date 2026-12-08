DELIMITER //

-- =================================================================
-- Roles table triggers
-- =================================================================
DROP TRIGGER IF EXISTS trg_Roles_InsertLog //
DROP TRIGGER IF EXISTS trg_Roles_UpdateLog //
DROP TRIGGER IF EXISTS trg_Roles_DeleteLog //

-- INSERT TRIGGER
CREATE TRIGGER trg_Roles_InsertLog
AFTER INSERT ON roles
FOR EACH ROW
my_roles_insert: BEGIN
    -- Skip logging if the current user is the synchronization service user.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_roles_insert;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('Roles', NEW.RoleID, 'INSERT',
            JSON_OBJECT('RoleID', NEW.RoleID, 'RoleName', NEW.RoleName, 'Description', NEW.Description),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //

-- UPDATE TRIGGER
CREATE TRIGGER trg_Roles_UpdateLog
AFTER UPDATE ON roles
FOR EACH ROW
my_roles_update: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_roles_update;
    END IF;

    -- Check whether any values changed.
    IF NOT (NEW.RoleName <=> OLD.RoleName AND NEW.Description <=> OLD.Description) THEN
        INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
        VALUES ('Roles', NEW.RoleID, 'UPDATE',
                JSON_OBJECT('RoleID', NEW.RoleID, 'RoleName', NEW.RoleName, 'Description', NEW.Description),
                NOW(), 'mysql');
        SET @last_log_id = LAST_INSERT_ID();
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
    END IF;
END //

-- DELETE TRIGGER
CREATE TRIGGER trg_Roles_DeleteLog
AFTER DELETE ON roles
FOR EACH ROW
my_roles_delete: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_roles_delete;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('Roles', OLD.RoleID, 'DELETE',
            JSON_OBJECT('RoleID', OLD.RoleID),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //


-- =================================================================
-- Users table triggers
-- =================================================================
DROP TRIGGER IF EXISTS trg_Users_InsertLog //
DROP TRIGGER IF EXISTS trg_Users_UpdateLog //
DROP TRIGGER IF EXISTS trg_Users_DeleteLog //

-- INSERT TRIGGER
CREATE TRIGGER trg_Users_InsertLog
AFTER INSERT ON users
FOR EACH ROW
my_users_insert: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_users_insert;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('Users', NEW.UserID, 'INSERT',
            JSON_OBJECT('UserID', NEW.UserID, 'Username', NEW.Username, 'RealName', NEW.RealName,
                         'Email', NEW.Email, 'RoleID', NEW.RoleID, 'IsActive', NEW.IsActive),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //

-- UPDATE TRIGGER
CREATE TRIGGER trg_Users_UpdateLog
AFTER UPDATE ON users
FOR EACH ROW
my_users_update: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_users_update;
    END IF;

    IF NOT (NEW.Username <=> OLD.Username AND NEW.Password <=> OLD.Password AND NEW.RealName <=> OLD.RealName AND NEW.Email <=> OLD.Email AND NEW.RoleID <=> OLD.RoleID AND NEW.IsActive <=> OLD.IsActive) THEN
        INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
        VALUES ('Users', NEW.UserID, 'UPDATE',
                JSON_OBJECT('UserID', NEW.UserID, 'Username', NEW.Username, 'RealName', NEW.RealName,
                             'Email', NEW.Email, 'RoleID', NEW.RoleID, 'IsActive', NEW.IsActive),
                NOW(), 'mysql');
        SET @last_log_id = LAST_INSERT_ID();
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
    END IF;
END //

-- DELETE TRIGGER
CREATE TRIGGER trg_Users_DeleteLog
AFTER DELETE ON users
FOR EACH ROW
my_users_delete: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_users_delete;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('Users', OLD.UserID, 'DELETE',
            JSON_OBJECT('UserID', OLD.UserID),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //


-- =================================================================
-- Questions table triggers
-- =================================================================
DROP TRIGGER IF EXISTS trg_Questions_InsertLog //
DROP TRIGGER IF EXISTS trg_Questions_UpdateLog //
DROP TRIGGER IF EXISTS trg_Questions_DeleteLog //

-- INSERT TRIGGER
CREATE TRIGGER trg_Questions_InsertLog
AFTER INSERT ON questions
FOR EACH ROW
my_questions_insert: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_questions_insert;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('Questions', NEW.QuestionID, 'INSERT',
            JSON_OBJECT('QuestionID', NEW.QuestionID, 'QuestionText', NEW.QuestionText, 'QuestionType', NEW.QuestionType,
                         'OptionA', NEW.OptionA, 'OptionB', NEW.OptionB, 'OptionC', NEW.OptionC, 'OptionD', NEW.OptionD,
                         'CorrectAnswer', NEW.CorrectAnswer, 'Subject', NEW.Subject, 'Difficulty', NEW.Difficulty,
                         'CreatedBy', NEW.CreatedBy),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //

-- UPDATE TRIGGER
CREATE TRIGGER trg_Questions_UpdateLog
AFTER UPDATE ON questions
FOR EACH ROW
my_questions_update: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_questions_update;
    END IF;

    IF NOT (NEW.QuestionText <=> OLD.QuestionText AND
            NEW.CorrectAnswer <=> OLD.CorrectAnswer AND
            NEW.QuestionType <=> OLD.QuestionType AND
            NEW.OptionA <=> OLD.OptionA AND
            NEW.OptionB <=> OLD.OptionB AND
            NEW.OptionC <=> OLD.OptionC AND
            NEW.OptionD <=> OLD.OptionD AND
            NEW.Subject <=> OLD.Subject AND
            NEW.Difficulty <=> OLD.Difficulty) THEN
        INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
        VALUES ('Questions', NEW.QuestionID, 'UPDATE',
                JSON_OBJECT('QuestionID', NEW.QuestionID, 'QuestionText', NEW.QuestionText, 'QuestionType', NEW.QuestionType,
                             'OptionA', NEW.OptionA, 'OptionB', NEW.OptionB, 'OptionC', NEW.OptionC, 'OptionD', NEW.OptionD,
                             'CorrectAnswer', NEW.CorrectAnswer, 'Subject', NEW.Subject, 'Difficulty', NEW.Difficulty,
                             'CreatedBy', NEW.CreatedBy),
                NOW(), 'mysql');
        SET @last_log_id = LAST_INSERT_ID();
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
    END IF;
END //

-- DELETE TRIGGER
CREATE TRIGGER trg_Questions_DeleteLog
AFTER DELETE ON questions
FOR EACH ROW
my_questions_delete: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_questions_delete;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('Questions', OLD.QuestionID, 'DELETE',
            JSON_OBJECT('QuestionID', OLD.QuestionID),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //


-- =================================================================
-- ExamPapers table triggers
-- =================================================================
DROP TRIGGER IF EXISTS trg_ExamPapers_InsertLog //
DROP TRIGGER IF EXISTS trg_ExamPapers_UpdateLog //
DROP TRIGGER IF EXISTS trg_ExamPapers_DeleteLog //

-- INSERT TRIGGER
CREATE TRIGGER trg_ExamPapers_InsertLog
AFTER INSERT ON exampapers
FOR EACH ROW
my_exampapers_insert: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_exampapers_insert;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('ExamPapers', NEW.PaperID, 'INSERT',
            JSON_OBJECT('PaperID', NEW.PaperID, 'PaperName', NEW.PaperName, 'Subject', NEW.Subject,
                         'TotalScore', NEW.TotalScore, 'Duration', NEW.Duration, 'IsActive', NEW.IsActive,
                         'IsPublished', NEW.IsPublished, 'CreatedBy', NEW.CreatedBy),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //

-- UPDATE TRIGGER
CREATE TRIGGER trg_ExamPapers_UpdateLog
AFTER UPDATE ON exampapers
FOR EACH ROW
my_exampapers_update: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_exampapers_update;
    END IF;

    IF NOT (NEW.PaperName <=> OLD.PaperName AND
            NEW.TotalScore <=> OLD.TotalScore AND
            NEW.IsPublished <=> OLD.IsPublished AND
            NEW.Subject <=> OLD.Subject AND
            NEW.Duration <=> OLD.Duration AND
            NEW.IsActive <=> OLD.IsActive) THEN
        INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
        VALUES ('ExamPapers', NEW.PaperID, 'UPDATE',
                JSON_OBJECT('PaperID', NEW.PaperID, 'PaperName', NEW.PaperName, 'Subject', NEW.Subject,
                             'TotalScore', NEW.TotalScore, 'Duration', NEW.Duration, 'IsActive', NEW.IsActive,
                             'IsPublished', NEW.IsPublished, 'CreatedBy', NEW.CreatedBy),
                NOW(), 'mysql');
        SET @last_log_id = LAST_INSERT_ID();
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
    END IF;
END //

-- DELETE TRIGGER
CREATE TRIGGER trg_ExamPapers_DeleteLog
AFTER DELETE ON exampapers
FOR EACH ROW
my_exampapers_delete: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_exampapers_delete;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('ExamPapers', OLD.PaperID, 'DELETE',
            JSON_OBJECT('PaperID', OLD.PaperID),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //


-- =================================================================
-- Questions table triggers
-- =================================================================
DROP TRIGGER IF EXISTS trg_PaperQuestions_InsertLog //

DROP TRIGGER IF EXISTS trg_PaperQuestions_UpdateLog //

DROP TRIGGER IF EXISTS trg_PaperQuestions_DeleteLog //



-- INSERT TRIGGER

CREATE TRIGGER trg_PaperQuestions_InsertLog

AFTER INSERT ON paperquestions

FOR EACH ROW

my_paperquestions_insert: BEGIN

    -- Prevent recursive synchronization.

    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN

        LEAVE my_paperquestions_insert;

    END IF;



    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)

    VALUES ('PaperQuestions', NEW.ID, 'INSERT',

            JSON_OBJECT('ID', NEW.ID, 'PaperID', NEW.PaperID, 'QuestionID', NEW.QuestionID,

                         'QuestionOrder', NEW.QuestionOrder, 'AssignedScore', NEW.AssignedScore),

            NOW(), 'mysql');

    SET @last_log_id = LAST_INSERT_ID();

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);

END //



-- UPDATE TRIGGER

CREATE TRIGGER trg_PaperQuestions_UpdateLog

AFTER UPDATE ON paperquestions

FOR EACH ROW

my_paperquestions_update: BEGIN

    -- Prevent recursive synchronization.

    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN

        LEAVE my_paperquestions_update;

    END IF;



    IF NOT (NEW.PaperID <=> OLD.PaperID AND NEW.QuestionID <=> OLD.QuestionID AND NEW.QuestionOrder <=> OLD.QuestionOrder AND NEW.AssignedScore <=> OLD.AssignedScore) THEN

        INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)

        VALUES ('PaperQuestions', NEW.ID, 'UPDATE',

                JSON_OBJECT('ID', NEW.ID, 'PaperID', NEW.PaperID, 'QuestionID', NEW.QuestionID,

                             'QuestionOrder', NEW.QuestionOrder, 'AssignedScore', NEW.AssignedScore),

                NOW(), 'mysql');

        SET @last_log_id = LAST_INSERT_ID();

        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);

        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);

    END IF;

END //



-- DELETE TRIGGER

CREATE TRIGGER trg_PaperQuestions_DeleteLog

AFTER DELETE ON paperquestions

FOR EACH ROW

my_paperquestions_delete: BEGIN

    -- Prevent recursive synchronization.

    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN

        LEAVE my_paperquestions_delete;

    END IF;



    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)

    VALUES ('PaperQuestions', OLD.ID, 'DELETE',

            JSON_OBJECT('ID', OLD.ID),

            NOW(), 'mysql');

    SET @last_log_id = LAST_INSERT_ID();

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);

END //


-- =================================================================
-- ExamRecords table triggers
-- =================================================================
DROP TRIGGER IF EXISTS trg_ExamRecords_InsertLog //
DROP TRIGGER IF EXISTS trg_ExamRecords_UpdateLog //
DROP TRIGGER IF EXISTS trg_ExamRecords_DeleteLog //

-- INSERT TRIGGER
CREATE TRIGGER trg_ExamRecords_InsertLog
AFTER INSERT ON examrecords
FOR EACH ROW
my_examrecords_insert: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_examrecords_insert;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('ExamRecords', NEW.RecordID, 'INSERT',
            JSON_OBJECT('RecordID', NEW.RecordID, 'PaperID', NEW.PaperID, 'UserID', NEW.UserID,
                         'EndTime', NEW.EndTime, 'Score', NEW.Score, 'IsSubmitted', NEW.IsSubmitted),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //

-- UPDATE TRIGGER
CREATE TRIGGER trg_ExamRecords_UpdateLog
AFTER UPDATE ON examrecords
FOR EACH ROW
my_examrecords_update: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_examrecords_update;
    END IF;

    IF NOT (NEW.EndTime <=> OLD.EndTime AND NEW.Score <=> OLD.Score AND NEW.IsSubmitted <=> OLD.IsSubmitted AND NEW.PaperID <=> OLD.PaperID AND NEW.UserID <=> OLD.UserID) THEN
        INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
        VALUES ('ExamRecords', NEW.RecordID, 'UPDATE',
                JSON_OBJECT('RecordID', NEW.RecordID, 'PaperID', NEW.PaperID, 'UserID', NEW.UserID,
                             'EndTime', NEW.EndTime, 'Score', NEW.Score, 'IsSubmitted', NEW.IsSubmitted),
                NOW(), 'mysql');
        SET @last_log_id = LAST_INSERT_ID();
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
        INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
    END IF;
END //

-- DELETE TRIGGER
CREATE TRIGGER trg_ExamRecords_DeleteLog
AFTER DELETE ON examrecords
FOR EACH ROW
my_examrecords_delete: BEGIN
    -- Prevent recursive synchronization.
    IF SUBSTRING_INDEX(USER(), '@', 1) = 'sync_service_user' THEN
        LEAVE my_examrecords_delete;
    END IF;

    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    VALUES ('ExamRecords', OLD.RecordID, 'DELETE',
            JSON_OBJECT('RecordID', OLD.RecordID),
            NOW(), 'mysql');
    SET @last_log_id = LAST_INSERT_ID();
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'postgres', 0);
    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) VALUES (@last_log_id, 'SQLServer', 0);
END //

DELIMITER ;