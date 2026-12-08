USE ExamSystemDB;

CREATE TABLE DataChangeLog (
    LogID BIGINT AUTO_INCREMENT PRIMARY KEY,
    TableName VARCHAR(100) NOT NULL,
    RecordID INT NOT NULL,
    OperationType VARCHAR(10) NOT NULL,
    ChangeData JSON,
    ChangeTime DATETIME DEFAULT CURRENT_TIMESTAMP,
    SourceDB VARCHAR(50) NOT NULL,
    INDEX IX_TableRecord (TableName, RecordID)
);

CREATE TABLE ChangeLogSyncStatus (
    LogID BIGINT NOT NULL,
    TargetDB VARCHAR(50) NOT NULL,       -- Target identifier, such as mysql, postgres, or SQLServer.
    IsSynced INT NOT NULL DEFAULT 0,    -- 0: pending, 1: synchronized, 2: conflict resolved.
    SyncTime DATETIME NULL,
    ErrorMessage TEXT NULL,
    -- Store one row per change log entry and target database.
    PRIMARY KEY (LogID, TargetDB),
    -- Require a corresponding change log entry.
    FOREIGN KEY (LogID) REFERENCES DataChangeLog(LogID)
);
