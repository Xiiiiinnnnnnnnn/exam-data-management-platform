USE ExamSystemDB;
GO

CREATE TABLE DataChangeLog (
    LogID BIGINT IDENTITY(1,1) PRIMARY KEY,
    TableName NVARCHAR(100) NOT NULL,
    RecordID INT NOT NULL,
    OperationType NVARCHAR(10) NOT NULL, -- INSERT, UPDATE, or DELETE
    ChangeData NVARCHAR(MAX),           -- Change payload serialized as JSON.
    ChangeTime DATETIME2 DEFAULT GETDATE(),
    SourceDB NVARCHAR(50) NOT NULL
);

CREATE TABLE ChangeLogSyncStatus (
    LogID BIGINT NOT NULL,
    TargetDB VARCHAR(50) NOT NULL,       -- Target identifier, such as mysql, postgres, or SQLServer.
    IsSynced INT NOT NULL DEFAULT 0,     -- 0: pending, 1: synchronized, 2: conflict resolved.
    SyncTime DATETIME NULL,
    ErrorMessage NVARCHAR(MAX) NULL,
    -- Store one status row per change log entry and target database.
    CONSTRAINT PK_ChangeLogSyncStatus PRIMARY KEY (LogID, TargetDB),
    -- Require a corresponding change log entry.
    CONSTRAINT FK_ChangeLogSyncStatus_DataChangeLog
        FOREIGN KEY (LogID) REFERENCES DataChangeLog (LogID)
);
