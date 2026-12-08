CREATE TABLE "DataChangeLog" (
    "LogID" BIGSERIAL PRIMARY KEY,
    "TableName" VARCHAR(100) NOT NULL,
    "RecordID" INT NOT NULL,
    "OperationType" VARCHAR(10) NOT NULL,
    "ChangeData" TEXT,
    "ChangeTime" TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    "SourceDB" VARCHAR(50) NOT NULL
);

CREATE TABLE "ChangeLogSyncStatus" (
    "LogID" BIGINT NOT NULL,
    "TargetDB" VARCHAR(50) NOT NULL,    -- Target identifier, such as mysql, postgres, or SQLServer.
    "IsSynced" INTEGER NOT NULL DEFAULT 0, -- 0: pending, 1: synchronized, 2: conflict resolved.
    "SyncTime" TIMESTAMP NULL,
    "ErrorMessage" TEXT NULL,
    -- Store one status row per change log entry and target database.
    PRIMARY KEY ("LogID", "TargetDB"),
    -- Require a corresponding change log entry.
    FOREIGN KEY ("LogID") REFERENCES "DataChangeLog" ("LogID")
);
