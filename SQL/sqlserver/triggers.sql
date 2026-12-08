USE ExamSystemDB;
GO

-- ---------------------------------------------------------------------
-- 1. Roles triggers keyed by RoleID
-- ---------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_Roles_ChangeLog
ON Roles
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    -- Check session context to prevent recursive synchronization.
    IF CAST(SESSION_CONTEXT(N'SyncContext') AS NVARCHAR(MAX)) = N'SyncService' RETURN;

    DECLARE @LogIDs TABLE (LogID BIGINT);

    WITH ChangeDataCTE AS (
        SELECT i.RoleID AS RecordID,
            CASE WHEN d.RoleID IS NULL THEN 'INSERT' ELSE 'UPDATE' END AS OperationType,
            (SELECT i_inner.* FROM inserted i_inner WHERE i_inner.RoleID = i.RoleID FOR JSON AUTO, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM inserted i LEFT JOIN deleted d ON i.RoleID = d.RoleID
        UNION ALL
        SELECT d.RoleID AS RecordID, 'DELETE' AS OperationType,
            (SELECT d.RoleID FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM deleted d LEFT JOIN inserted i ON d.RoleID = i.RoleID WHERE i.RoleID IS NULL
    )
    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    OUTPUT inserted.LogID INTO @LogIDs(LogID)
    SELECT 'Roles', t.RecordID, t.OperationType, t.ChangeDataJson, GETDATE(), 'SQLServer'
    FROM ChangeDataCTE t;

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced)
    SELECT l.LogID, t.Target, 0 FROM @LogIDs l CROSS JOIN (SELECT 'mysql' AS Target UNION ALL SELECT 'postgres') t;
END
GO

-- ---------------------------------------------------------------------
-- 2. Users triggers with Version support
-- ---------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_Users_ChangeLog
ON Users
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    IF CAST(SESSION_CONTEXT(N'SyncContext') AS NVARCHAR(MAX)) = N'SyncService' RETURN;

    DECLARE @LogIDs TABLE (LogID BIGINT);

    WITH ChangeDataCTE AS (
        SELECT i.UserID AS RecordID,
            CASE WHEN d.UserID IS NULL THEN 'INSERT' ELSE 'UPDATE' END AS OperationType,
            (SELECT i_inner.* FROM inserted i_inner WHERE i_inner.UserID = i.UserID FOR JSON AUTO, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM inserted i LEFT JOIN deleted d ON i.UserID = d.UserID
        WHERE d.UserID IS NULL OR EXISTS (
            SELECT i.Username, i.RealName, i.Email, i.RoleID, i.IsActive, i.[Version] -- Include the version in the comparison.
            EXCEPT
            SELECT d.Username, d.RealName, d.Email, d.RoleID, d.IsActive, d.[Version]
            FROM deleted d_comp WHERE d_comp.UserID = i.UserID
        )
        UNION ALL
        SELECT d.UserID AS RecordID, 'DELETE' AS OperationType,
            (SELECT d.UserID FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM deleted d LEFT JOIN inserted i ON d.UserID = i.UserID WHERE i.UserID IS NULL
    )
    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    OUTPUT inserted.LogID INTO @LogIDs(LogID)
    SELECT 'Users', t.RecordID, t.OperationType, t.ChangeDataJson, GETDATE(), 'SQLServer' FROM ChangeDataCTE t;

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced)
    SELECT l.LogID, t.Target, 0 FROM @LogIDs l CROSS JOIN (SELECT 'mysql' AS Target UNION ALL SELECT 'postgres') t;
END
GO

-- ---------------------------------------------------------------------
-- 3. Questions triggers with Version support
-- ---------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_Questions_ChangeLog
ON Questions
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    IF CAST(SESSION_CONTEXT(N'SyncContext') AS NVARCHAR(MAX)) = N'SyncService' RETURN;

    DECLARE @LogIDs TABLE (LogID BIGINT);

    WITH ChangeDataCTE AS (
        SELECT i.QuestionID AS RecordID,
            CASE WHEN d.QuestionID IS NULL THEN 'INSERT' ELSE 'UPDATE' END AS OperationType,
            (SELECT i_inner.* FROM inserted i_inner WHERE i_inner.QuestionID = i.QuestionID FOR JSON AUTO, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM inserted i LEFT JOIN deleted d ON i.QuestionID = d.QuestionID
        WHERE d.QuestionID IS NULL OR EXISTS (
            SELECT i.QuestionText, i.CorrectAnswer, i.QuestionType, i.[Version]
            EXCEPT
            SELECT d.QuestionText, d.CorrectAnswer, d.QuestionType, d.[Version]
            FROM deleted d_comp WHERE d_comp.QuestionID = i.QuestionID
        )
        UNION ALL
        SELECT d.QuestionID AS RecordID, 'DELETE' AS OperationType,
            (SELECT d.QuestionID FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM deleted d LEFT JOIN inserted i ON d.QuestionID = i.QuestionID WHERE i.QuestionID IS NULL
    )
    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    OUTPUT inserted.LogID INTO @LogIDs(LogID)
    SELECT 'Questions', t.RecordID, t.OperationType, t.ChangeDataJson, GETDATE(), 'SQLServer' FROM ChangeDataCTE t;

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced)
    SELECT l.LogID, t.Target, 0 FROM @LogIDs l CROSS JOIN (SELECT 'mysql' AS Target UNION ALL SELECT 'postgres') t;
END
GO

-- ---------------------------------------------------------------------
-- 4. ExamPapers triggers with Version support
-- ---------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_ExamPapers_ChangeLog
ON ExamPapers
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    IF CAST(SESSION_CONTEXT(N'SyncContext') AS NVARCHAR(MAX)) = N'SyncService' RETURN;

    DECLARE @LogIDs TABLE (LogID BIGINT);

    WITH ChangeDataCTE AS (
        SELECT i.PaperID AS RecordID,
            CASE WHEN d.PaperID IS NULL THEN 'INSERT' ELSE 'UPDATE' END AS OperationType,
            (SELECT i_inner.* FROM inserted i_inner WHERE i_inner.PaperID = i.PaperID FOR JSON AUTO, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM inserted i LEFT JOIN deleted d ON i.PaperID = d.PaperID
        WHERE d.PaperID IS NULL OR EXISTS (
            SELECT i.PaperName, i.TotalScore, i.IsPublished, i.[Version]
            EXCEPT
            SELECT d.PaperName, d.TotalScore, d.IsPublished, d.[Version]
            FROM deleted d_comp WHERE d_comp.PaperID = i.PaperID
        )
        UNION ALL
        SELECT d.PaperID AS RecordID, 'DELETE' AS OperationType,
            (SELECT d.PaperID FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM deleted d LEFT JOIN inserted i ON d.PaperID = i.PaperID WHERE i.PaperID IS NULL
    )
    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    OUTPUT inserted.LogID INTO @LogIDs(LogID)
    SELECT 'ExamPapers', t.RecordID, t.OperationType, t.ChangeDataJson, GETDATE(), 'SQLServer' FROM ChangeDataCTE t;

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced)
    SELECT l.LogID, t.Target, 0 FROM @LogIDs l CROSS JOIN (SELECT 'mysql' AS Target UNION ALL SELECT 'postgres') t;
END
GO

-- ---------------------------------------------------------------------
-- 5. PaperQuestions triggers for batch exam paper assembly
-- ---------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_PaperQuestions_ChangeLog
ON PaperQuestions
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    IF CAST(SESSION_CONTEXT(N'SyncContext') AS NVARCHAR(MAX)) = N'SyncService' RETURN;

    DECLARE @LogIDs TABLE (LogID BIGINT);

    -- Log each changed PaperQuestions row.
    -- Python issues REPLACE_ALL for ExamPapers changes or designated batch API calls.
    -- These triggers record individual inserts and deletes.
    WITH ChangeDataCTE AS (
        SELECT i.ID AS RecordID,
            CASE WHEN d.ID IS NULL THEN 'INSERT' ELSE 'UPDATE' END AS OperationType,
            (SELECT i_inner.* FROM inserted i_inner WHERE i_inner.ID = i.ID FOR JSON AUTO, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM inserted i LEFT JOIN deleted d ON i.ID = d.ID
        UNION ALL
        SELECT d.ID AS RecordID, 'DELETE' AS OperationType,
            (SELECT d.ID FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM deleted d LEFT JOIN inserted i ON d.ID = i.ID WHERE i.ID IS NULL
    )
    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    OUTPUT inserted.LogID INTO @LogIDs(LogID)
    SELECT 'PaperQuestions', t.RecordID, t.OperationType, t.ChangeDataJson, GETDATE(), 'SQLServer' FROM ChangeDataCTE t;

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced)
    SELECT l.LogID, t.Target, 0 FROM @LogIDs l CROSS JOIN (SELECT 'mysql' AS Target UNION ALL SELECT 'postgres') t;
END
GO

-- ---------------------------------------------------------------------
-- 6. ExamRecords triggers keyed by RecordID
-- ---------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_ExamRecords_ChangeLog
ON ExamRecords
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    IF CAST(SESSION_CONTEXT(N'SyncContext') AS NVARCHAR(MAX)) = N'SyncService' RETURN;

    DECLARE @LogIDs TABLE (LogID BIGINT);

    WITH ChangeDataCTE AS (
        SELECT i.RecordID AS RecordID,
            CASE WHEN d.RecordID IS NULL THEN 'INSERT' ELSE 'UPDATE' END AS OperationType,
            (SELECT i_inner.* FROM inserted i_inner WHERE i_inner.RecordID = i.RecordID FOR JSON AUTO, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM inserted i LEFT JOIN deleted d ON i.RecordID = d.RecordID
        WHERE d.RecordID IS NULL OR EXISTS (
            SELECT i.Score, i.IsSubmitted, i.SubmittedAt
            EXCEPT
            SELECT d.Score, d.IsSubmitted, d.SubmittedAt
            FROM deleted d_comp WHERE d_comp.RecordID = i.RecordID
        )
        UNION ALL
        SELECT d.RecordID AS RecordID, 'DELETE' AS OperationType,
            (SELECT d.RecordID FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS ChangeDataJson
        FROM deleted d LEFT JOIN inserted i ON d.RecordID = i.RecordID WHERE i.RecordID IS NULL
    )
    INSERT INTO DataChangeLog (TableName, RecordID, OperationType, ChangeData, ChangeTime, SourceDB)
    OUTPUT inserted.LogID INTO @LogIDs(LogID)
    SELECT 'ExamRecords', t.RecordID, t.OperationType, t.ChangeDataJson, GETDATE(), 'SQLServer' FROM ChangeDataCTE t;

    INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced)
    SELECT l.LogID, t.Target, 0 FROM @LogIDs l CROSS JOIN (SELECT 'mysql' AS Target UNION ALL SELECT 'postgres') t;
END
GO