-- 1. Roles
CREATE TABLE "Roles" (
    "RoleID" SERIAL PRIMARY KEY,
    "RoleName" VARCHAR(50) NOT NULL UNIQUE,
    "Description" TEXT
);

-- 2. Users
CREATE TABLE "Users" (
    "UserID" SERIAL PRIMARY KEY,
    "Username" VARCHAR(50) UNIQUE NOT NULL,
    "Password" VARCHAR(255) NOT NULL,
    "RealName" VARCHAR(50) NOT NULL,
    "Email" VARCHAR(100),
    "RoleID" INT NOT NULL REFERENCES "Roles"("RoleID"),
    "IsActive" SMALLINT NOT NULL DEFAULT 1,
    "CreatedAt" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. Questions
CREATE TABLE "Questions" (
    "QuestionID" SERIAL PRIMARY KEY,
    "QuestionText" TEXT NOT NULL,
    "QuestionType" INT NOT NULL, 
    "OptionA" TEXT,
    "OptionB" TEXT,
    "OptionC" TEXT,
    "OptionD" TEXT,
    "CorrectAnswer" TEXT NOT NULL,
    "Subject" VARCHAR(100),
    "Difficulty" INT,
    "CreatedBy" INT NOT NULL REFERENCES "Users"("UserID"),
    "CreatedAt" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "UpdatedAt" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 4. Exam papers
CREATE TABLE "ExamPapers" (
    "PaperID" SERIAL PRIMARY KEY,
    "PaperName" VARCHAR(200) NOT NULL,
    "Subject" VARCHAR(100) NOT NULL,
    "TotalScore" NUMERIC(5, 2) NOT NULL, 
    "Duration" INT, 
    "CreatedBy" INT NOT NULL REFERENCES "Users"("UserID"),
    "IsActive" SMALLINT NOT NULL DEFAULT 1,
    "IsPublished" SMALLINT NOT NULL DEFAULT 0,
    "CreatedAt" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 5. Exam paper question assignments
CREATE TABLE "PaperQuestions" (
    "ID" SERIAL PRIMARY KEY,
    "PaperID" INT NOT NULL REFERENCES "ExamPapers"("PaperID") ON DELETE CASCADE,
    "QuestionID" INT NOT NULL REFERENCES "Questions"("QuestionID") ON DELETE CASCADE,
    "QuestionOrder" INT NOT NULL,
    "AssignedScore" NUMERIC(5, 2) NOT NULL, 
    UNIQUE ("PaperID", "QuestionOrder"),
    UNIQUE ("PaperID", "QuestionID")
);

-- 6. Exam records and scores
CREATE TABLE "ExamRecords" (
    "RecordID" SERIAL PRIMARY KEY,
    "PaperID" INT NOT NULL REFERENCES "ExamPapers"("PaperID"),
    "UserID" INT NOT NULL REFERENCES "Users"("UserID"),
    "StartTime" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "EndTime" TIMESTAMP,
    "Score" NUMERIC(5, 2), 
    "IsSubmitted" SMALLINT NOT NULL DEFAULT 0,
    "SubmittedAt" TIMESTAMP,
    UNIQUE ("PaperID", "UserID")
);


CREATE TABLE SyncConflicts (
    ConflictID SERIAL PRIMARY KEY,
    LogID INT NOT NULL,
    TableName VARCHAR(100) NOT NULL,
    RecordID VARCHAR(100) NOT NULL,
    SourceDB VARCHAR(50),
    TargetDB VARCHAR(50),
    SourceData JSONB,                   -- Use PostgreSQL JSONB for the source snapshot.
    TargetData JSONB,
    ConflictType VARCHAR(255),
    Status INT DEFAULT 0,               -- Status 0 is pending and 1 is resolved.
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);